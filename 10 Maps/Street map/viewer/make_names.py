"""Builds names.json, the list of place, street and water names the map's Find box searches.

Reads the .pmtiles map file with Python's own parts only. Run it again after replacing the map file:
    python make_names.py ..\\street-map.pmtiles
"""
import gzip, json, math, struct, sys
from pathlib import Path

ZOOM = 15
LAYERS = {"places": "place", "pois": "point", "roads": "road", "water": "water", "natural": "nature", "landuse": "area", "transit": "transit"}


def varint(b, i):
    n = shift = 0
    while True:
        c = b[i]; i += 1
        n |= (c & 0x7F) << shift; shift += 7
        if c < 0x80: return n, i


def zxy_to_id(z, x, y):
    acc = sum(4 ** k for k in range(z))
    n, rx, ry, d, s = 2 ** z, 0, 0, 0, 2 ** z // 2
    while s > 0:
        rx = 1 if (x & s) > 0 else 0
        ry = 1 if (y & s) > 0 else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1: x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        s //= 2
    return acc + d


class PMTiles:
    def __init__(self, path):
        self.f = open(path, "rb")
        h = self.f.read(127)
        assert h[:7] == b"PMTiles" and h[7] == 3, "not a PMTiles v3 file"
        (self.root_off, self.root_len, self.meta_off, self.meta_len, self.leaf_off, self.leaf_len,
         self.data_off, self.data_len) = struct.unpack("<8Q", h[8:72])
        self.icomp, self.tcomp = h[97], h[98]
        self.cache = {}

    def read(self, off, n):
        self.f.seek(off); return self.f.read(n)

    def unzip(self, b, comp):
        return gzip.decompress(b) if comp == 2 else b

    def directory(self, off, n):
        key = (off, n)
        if key not in self.cache:
            b = self.unzip(self.read(off, n), self.icomp); i = 0
            count, i = varint(b, i)
            ids, last = [], 0
            for _ in range(count):
                v, i = varint(b, i); last += v; ids.append(last)
            runs = []
            for _ in range(count):
                v, i = varint(b, i); runs.append(v)
            lens = []
            for _ in range(count):
                v, i = varint(b, i); lens.append(v)
            offs = []
            for k in range(count):
                v, i = varint(b, i)
                offs.append(offs[-1] + lens[k - 1] if v == 0 and k > 0 else v - 1)
            self.cache[key] = list(zip(ids, runs, lens, offs))
        return self.cache[key]

    def tile(self, z, x, y):
        tid = zxy_to_id(z, x, y)
        off, n = self.root_off, self.root_len
        for _ in range(4):
            entries = self.directory(off, n)
            lo, hi = 0, len(entries) - 1; found = None
            while lo <= hi:
                mid = (lo + hi) // 2
                if entries[mid][0] <= tid: found = entries[mid]; lo = mid + 1
                else: hi = mid - 1
            if not found: return None
            eid, run, ln, o = found
            if run == 0:
                off, n = self.leaf_off + o, ln; continue
            if tid < eid + run:
                return self.unzip(self.read(self.data_off + o, ln), self.tcomp)
            return None
        return None


def fields(b):
    """Yields (field number, wire type, value) from a protobuf message."""
    i = 0
    while i < len(b):
        key, i = varint(b, i); f, w = key >> 3, key & 7
        if w == 0: v, i = varint(b, i)
        elif w == 2:
            n, i = varint(b, i); v = b[i:i + n]; i += n
        elif w == 1: v = b[i:i + 8]; i += 8
        elif w == 5: v = b[i:i + 4]; i += 4
        else: raise ValueError("bad wire type")
        yield f, w, v


def value(b):
    for f, w, v in fields(b):
        if f == 1: return v.decode("utf-8", "replace")
        if f in (4, 5): return v
        if f == 6: return (v >> 1) ^ -(v & 1)
        if f == 7: return bool(v)
        if f == 2: return struct.unpack("<f", v)[0]
        if f == 3: return struct.unpack("<d", v)[0]


def features(tile):
    for f, w, layer in fields(tile):
        if f != 3: continue
        name, keys, vals, feats, extent = None, [], [], [], 4096
        for g, _, v in fields(layer):
            if g == 1: name = v.decode()
            elif g == 2: feats.append(v)
            elif g == 3: keys.append(v.decode())
            elif g == 4: vals.append(value(v))
            elif g == 5: extent = v
        if name not in LAYERS: continue
        for ft in feats:
            tags, geom = [], b""
            for g, _, v in fields(ft):
                if g == 2:
                    i = 0
                    while i < len(v):
                        t, i = varint(v, i); tags.append(t)
                elif g == 4: geom = v
            props = {keys[tags[k]]: vals[tags[k + 1]] for k in range(0, len(tags) - 1, 2)}
            yield name, props, first_point(geom), extent


def first_point(g):
    i = 0
    cmd, i = varint(g, i)
    if cmd & 7 != 1 or not cmd >> 3: return None
    x, i = varint(g, i); y, i = varint(g, i)
    return (x >> 1) ^ -(x & 1), (y >> 1) ^ -(y & 1)


def to_lnglat(z, tx, ty, px, py, extent):
    n = 2 ** z
    lng = (tx + px / extent) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (ty + py / extent) / n))))
    return round(lng, 5), round(lat, 5)


def main(path):
    pm = PMTiles(path)
    meta = json.loads(pm.unzip(pm.read(pm.meta_off, pm.meta_len), pm.icomp) or b"{}")
    h = open(path, "rb").read(127)
    w, s, e, n = (v / 1e7 for v in struct.unpack("<4i", h[102:118]))
    def tx(lng): return int((lng + 180) / 360 * 2 ** ZOOM)
    def ty(lat): return int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** ZOOM)
    seen, out, tiles = {}, [], 0
    for x in range(tx(w), tx(e) + 1):
        for y in range(ty(n), ty(s) + 1):
            t = pm.tile(ZOOM, x, y)
            if not t: continue
            tiles += 1
            for layer, props, pt, extent in features(t):
                name = props.get("name:en") or props.get("name")
                if not name or not pt: continue
                lng, lat = to_lnglat(ZOOM, x, y, pt[0], pt[1], extent)
                kind = LAYERS[layer]
                key = (name, kind)
                cell = (round(lng * 20), round(lat * 20))  # one entry per name per ~5 km
                if cell in seen.setdefault(key, set()): continue
                seen[key].add(cell)
                k = props.get("kind") or ""
                out.append([name, kind if not k or k == "other" else f"{kind}: {k}".replace("_", " "), lng, lat])
    out.sort(key=lambda r: (r[0].lower(), r[1]))
    Path(__file__).with_name("names.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Read {tiles:,} map pieces; saved {len(out):,} names.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent.parent / "street-map.pmtiles"))
