"""Reads .zim library files directly (read-only). Needs only the zstandard package."""
from __future__ import annotations

import hashlib
import lzma
import mmap
import struct
from pathlib import Path

MAGIC, REDIRECT = 72173914, 0xFFFF


class Incomplete(Exception):
    """The file is still downloading, cut short or damaged."""


class Zim:
    def __init__(self, path):
        self.path = Path(path)
        self.size = self.path.stat().st_size
        self.file = open(self.path, "rb")
        head = self.file.read(80)
        if len(head) < 80 or struct.unpack("<I", head[:4])[0] != MAGIC:
            raise Incomplete("not a ZIM file")
        (self.count, self.clusters, self.url_pos, _, self.cluster_pos, self.mime_pos, _, _,
         self.checksum_pos) = struct.unpack("<IIQQQQIIQ", head[24:80])
        if self.checksum_pos + 16 != self.size:
            raise Incomplete(f"file is {self.size:,} bytes but should be {self.checksum_pos + 16:,}")
        self.map = mmap.mmap(self.file.fileno(), 0, access=mmap.ACCESS_READ)
        self.mimes = [m.decode() for m in self.map[self.mime_pos:self.mime_pos + 8192].split(b"\0\0")[0].split(b"\0")]
        self._cluster = (None, b"", 4)

    def close(self):
        self.map.close()
        self.file.close()

    def verify(self) -> bool:
        """Compare the file with the checksum stored inside it."""
        md5 = hashlib.md5()
        with open(self.path, "rb") as f:
            left = self.checksum_pos
            while left:
                block = f.read(min(left, 8 << 20))
                if not block:
                    return False
                md5.update(block)
                left -= len(block)
            return md5.digest() == f.read(16)

    def entry(self, i: int):
        """(mime or None for a redirect, 'C/path' key, title, (cluster, blob) or target index)"""
        at = struct.unpack_from("<Q", self.map, self.url_pos + 8 * i)[0]
        mime, _, ns = struct.unpack_from("<HBc", self.map, at)
        if mime == REDIRECT:
            where, start = struct.unpack_from("<I", self.map, at + 8)[0], at + 12
        else:
            where, start = struct.unpack_from("<II", self.map, at + 8), at + 16
        end = self.map.find(b"\0", start)
        stop = self.map.find(b"\0", end + 1)
        url = self.map[start:end].decode("utf-8", "replace")
        title = self.map[end + 1:stop].decode("utf-8", "replace")
        return (None if mime == REDIRECT or mime >= len(self.mimes) else self.mimes[mime]), ns.decode("latin1") + "/" + url, title or url, where

    def find(self, key: str):
        want = key[0].encode() + key[2:].encode()
        lo, hi = 0, self.count
        while lo < hi:
            mid = (lo + hi) // 2
            at = struct.unpack_from("<Q", self.map, self.url_pos + 8 * mid)[0]
            start = at + (12 if struct.unpack_from("<H", self.map, at)[0] == REDIRECT else 16)
            got = self.map[at + 3:at + 4] + self.map[start:self.map.find(b"\0", start)]
            if got < want:
                lo = mid + 1
            else:
                hi = mid
        if lo < self.count:
            e = self.entry(lo)
            if e[1] == key:
                return e
        return None

    def blob(self, where) -> bytes:
        number, index = where
        if self._cluster[0] != number:
            import zstandard
            at = struct.unpack_from("<Q", self.map, self.cluster_pos + 8 * number)[0]
            info = self.map[at]
            kind, width = info & 15, 8 if info & 16 else 4
            if kind in (0, 1):  # stored as is: slice it without copying the whole cluster
                fmt = "<Q" if width == 8 else "<I"
                a, b = (struct.unpack_from(fmt, self.map, at + 1 + width * (index + k))[0] for k in (0, 1))
                return self.map[at + 1 + a:at + 1 + b]
            # clusters are not always in file order, so let the decoder find the end
            data = memoryview(self.map)[at + 1:self.checksum_pos]
            try:
                out = []
                dec = zstandard.ZstdDecompressor().decompressobj() if kind == 5 else lzma.LZMADecompressor()
                pos = 0
                while pos < len(data) and not dec.eof:
                    out.append(dec.decompress(bytes(data[pos:pos + (1 << 20)])))
                    pos += 1 << 20
            finally:
                data.release()
            self._cluster = (number, b"".join(out), width)
        _, data, width = self._cluster
        fmt = "<Q" if width == 8 else "<I"
        a, b = (struct.unpack_from(fmt, data, width * (index + k))[0] for k in (0, 1))
        return data[a:b]

    def read(self, key: str) -> bytes | None:
        e = self.find(key)
        for _ in range(5):
            if e is None or e[0] is not None:
                break
            e = self.entry(e[3])
        return self.blob(e[3]) if e and e[0] is not None else None

    def meta(self, name: str) -> str:
        return (self.read("M/" + name) or b"").decode("utf-8", "replace").strip()
