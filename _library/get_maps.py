"""Downloads offline maps for one area: a street map (anywhere in the world) and printable topographic maps (United States only).

  get_maps.py --name "Boulder" --bbox=-105.7,39.7,-104.8,40.3
  get_maps.py --name "Boulder" --bbox=-105.7,39.7,-104.8,40.3 --topo-bbox=-105.4,39.9,-105.1,40.1
  add --list to see the sizes without downloading any maps

--bbox is west,south,east,north in degrees. Longitudes in the Americas are negative. Write it with the = sign.
--topo-bbox is a smaller area for the topographic sheets (about 40 MB each); without it they cover the whole --bbox.
Safe to run again: finished files are kept, and a run with a new area replaces the street map and adds sheets.
"""
import argparse
import datetime
import io
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAPS = HERE.parent / "10 Maps"
STREET = MAPS / "Street map"
VIEWER = STREET / "viewer"
TOPO = MAPS / "Topographic maps (USGS, printable)"
TOOL = VIEWER / "pmtiles.exe"
BUILDS = "https://build.protomaps.com"
RELEASE = "https://api.github.com/repos/protomaps/go-pmtiles/releases/latest"
PRODUCTS = "https://tnmaccess.nationalmap.gov/api/v1/products"


def fetch(url: str, method: str = "GET", timeout: int = 120):
    request = urllib.request.Request(url, method=method, headers={"User-Agent": "offline-library-setup"})
    return urllib.request.urlopen(request, timeout=timeout)


def box(text: str) -> tuple:
    w, s, e, n = (float(x) for x in text.split(","))
    if not (-180 <= w < e <= 180 and -85 <= s < n <= 85):
        raise argparse.ArgumentTypeError("give west,south,east,north, with west less than east and south less than north")
    return w, s, e, n


def get_tool() -> None:
    if TOOL.exists():
        return
    with fetch(RELEASE) as r:
        assets = json.load(r)["assets"]
    asset = next(a for a in assets if a["name"].endswith("Windows_x86_64.zip"))
    print(f"Getting the map tool ({asset['name']}) from github.com/protomaps...", flush=True)
    with fetch(asset["browser_download_url"], timeout=600) as r:
        TOOL.write_bytes(zipfile.ZipFile(io.BytesIO(r.read())).read("pmtiles.exe"))


def newest_build() -> tuple:
    """The street map of the whole world is rebuilt daily, and only some recent days are kept."""
    day = datetime.date.today()
    for _ in range(14):
        url = f"{BUILDS}/{day:%Y%m%d}.pmtiles"
        try:
            with fetch(url, "HEAD"):
                return url, day
        except urllib.error.URLError:
            day -= datetime.timedelta(days=1)
    raise SystemExit(f"No recent map was found at {BUILDS}. Try again later.")


def street(name: str, area: tuple, dry: bool) -> None:
    get_tool()
    url, day = newest_build()
    new, final = STREET / "street-map.new.pmtiles", STREET / "street-map.pmtiles"
    command = [str(TOOL), "extract", url, str(new), "--bbox=" + ",".join(map(str, area))]
    if subprocess.run(command + (["--dry-run"] if dry else [])).returncode:
        raise SystemExit("The street map did not download. Run this again.")
    if dry:
        return
    new.replace(final)
    w, s, e, n = area
    config = {"title": f"{name} map", "center": [(w + e) / 2, (s + n) / 2], "zoom": 10,
              "bounds": [[w - .3, s - .3], [e + .3, n + .3]], "file": final.name, "date": f"{day:%B} {day.day}, {day.year}"}
    (VIEWER / "map-config.json").write_text(json.dumps(config, indent=1, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, "-X", "utf8", str(VIEWER / "make_names.py"), str(final)], check=True)


def sheets(area: tuple) -> list:
    """The newest edition of each 7.5-minute sheet that touches the area."""
    newest, offset = {}, 0
    while True:
        query = urllib.parse.urlencode({"datasets": "US Topo", "bbox": ",".join(map(str, area)), "max": 200, "offset": offset})
        with fetch(f"{PRODUCTS}?{query}") as r:
            found = json.load(r)
        for item in found["items"]:
            b, link = item["boundingBox"], item.get("downloadURL") or ""
            place = (round(b["minX"], 3), round(b["minY"], 3))
            overlaps = b["minX"] < area[2] and b["maxX"] > area[0] and b["minY"] < area[3] and b["maxY"] > area[1]
            if link.endswith("_TM_geo.pdf") and overlaps:
                if place not in newest or item["publicationDate"] > newest[place]["publicationDate"]:
                    newest[place] = item
        offset += len(found["items"])
        if not found["items"] or offset >= found["total"]:
            return sorted(newest.values(), key=lambda i: i["downloadURL"])


def topo(area: tuple, dry: bool) -> None:
    try:
        wanted = sheets(area)
    except (urllib.error.URLError, json.JSONDecodeError, KeyError, TimeoutError) as e:
        raise SystemExit(f"The USGS map service did not answer properly ({e!r}). The street map is not affected. Run this again later.")
    if not wanted:
        print("No USGS topographic sheets for this area. They exist only for the United States.")
        return
    print(f"{len(wanted)} topographic sheets, about {len(wanted) * 40:,} MB.", flush=True)
    if dry:
        return
    TOPO.mkdir(parents=True, exist_ok=True)
    listing = VIEWER / "topo-sheets.json"
    known = {s["file"]: s for s in json.loads(listing.read_text(encoding="utf-8"))} if listing.exists() else {}
    failed = []
    for i, item in enumerate(wanted, 1):
        file = item["downloadURL"].rsplit("/", 1)[-1]
        done = TOPO / file
        if not done.exists():
            print(f"[{i}/{len(wanted)}] {file}", flush=True)
            part = done.with_suffix(".tmp")
            try:
                with fetch(item["downloadURL"], timeout=600) as r:
                    part.write_bytes(r.read())
                if part.read_bytes()[:4] != b"%PDF":
                    raise ValueError("not a PDF")
                part.replace(done)
            except (OSError, ValueError) as e:
                part.unlink(missing_ok=True)
                failed.append(f"{file}: {e}")
                continue
        b = item["boundingBox"]
        known[file] = {"name": " ".join(file.split("_")[1:-3]), "file": file, "folder": urllib.parse.quote(TOPO.name, safe=",()"),
                       "w": b["minX"], "e": b["maxX"], "s": b["minY"], "n": b["maxY"]}
    listing.write_text(json.dumps(sorted(known.values(), key=lambda s: s["name"]), ensure_ascii=False), encoding="utf-8")
    if failed:
        raise SystemExit("These sheets did not download. Run this again:\n  " + "\n  ".join(failed))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="what to call the map, such as the name of your county")
    ap.add_argument("--bbox", type=box, required=True)
    ap.add_argument("--topo-bbox", type=box)
    ap.add_argument("--no-topo", action="store_true", help="street map only")
    ap.add_argument("--list", action="store_true", help="show the sizes and download no maps")
    a = ap.parse_args()
    street(a.name, a.bbox, a.list)
    if not a.no_topo:
        topo(a.topo_bbox or a.bbox, a.list)
    if not a.list:
        print('Done. Open "10 Maps\\Open the Street Map.cmd" to see it.')


if __name__ == "__main__":
    main()
