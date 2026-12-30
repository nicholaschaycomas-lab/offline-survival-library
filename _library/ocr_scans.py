"""Reads the scanned PDFs inside the library files, so that they can be searched too. Slow; needed once for each new scan.

Optional. Needs the offline text reader first:  _ai\\.venv\\Scripts\\python.exe -m pip install -r _ai\\requirements-ocr.txt
Then, after the index has been built once:       _ai\\.venv\\Scripts\\python.exe _library\\ocr_scans.py [--max-pages 800]
Results go to the ocr folder; update_index.py uses them the next time it runs.
"""
import argparse
import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "ocr"
_reader = None


def page_text(job):
    global _reader
    data, number = job
    import numpy as np
    import pymupdf
    if _reader is None:
        from rapidocr import RapidOCR
        _reader = RapidOCR(params={"EngineConfig.onnxruntime.intra_op_num_threads": 2, "Global.log_level": "error"})
    with pymupdf.open(stream=Path(data).read_bytes(), filetype="pdf") as d:
        page = d[number]
        zoom = min(3.0, 1700 / max(page.rect.width, page.rect.height))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csRGB, alpha=False)
    image = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 3)[:, :, ::-1]
    r = _reader(image)
    if r.boxes is None or not len(r.boxes):
        return number, ""
    lines = [(float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 0].max()), float(b[:, 1].max()), t)
             for b, t, s in zip(r.boxes, r.txts, r.scores) if s > 0.6]
    # two-column pages: read the left column before the right one
    mid = pix.w / 2
    crossing = sum(x0 < mid - 0.05 * pix.w and x1 > mid + 0.05 * pix.w for x0, _, x1, _, _ in lines)
    if len(lines) > 12 and crossing < 0.2 * len(lines):
        lines.sort(key=lambda l: ((l[0] + l[2]) / 2 > mid, l[1]))
    else:
        lines.sort(key=lambda l: (round(l[1] / 12), l[0]))
    return number, "\n".join(l[4] for l in lines)


def empty_pages(path: str):
    """Pages that are only a picture, and the number of pages."""
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(path) as d:
        empty = []
        for n, page in enumerate(d):
            try:
                if len(page.get_text().strip()) < 40 and page.get_images():
                    empty.append(n)
            except Exception:
                empty.append(n)
        return empty, d.page_count


def main():
    sys.path.insert(0, str(HERE))
    from library_search import books, library_files
    from update_index import ARMY_MANUAL, english, pages_in_order, unfinished
    from zimread import Zim
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-pages", type=int, default=800)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    seen = set()
    scans = {k for b in books() for k in b.info.get("unread", [])}  # found by the index, which reads PDFs in a separate process: one PDF crashes the reader
    with ProcessPoolExecutor(a.workers) as pool:
        for p in sorted(library_files().values(), key=lambda p: (not p.name.startswith("zimgit"), p.stat().st_size)):
            if unfinished(p) or "stackexchange" in p.name or "libretexts" in p.name or "gutenberg" in p.name:
                continue
            z = Zim(p)
            for where, path, _ in pages_in_order(z, lambda m, q: m == "application/pdf"):
                if p.name.startswith("armypubs") and not ARMY_MANUAL.search(path.rsplit("/", 1)[-1]):
                    continue  # forms and orders are not indexed
                data = z.blob(where)
                key = hashlib.md5(data).hexdigest()
                done = OUT / f"{key}.json"
                if key in seen or done.exists() or key not in scans:
                    continue
                seen.add(key)
                temp = OUT / f"{key}.pdf"
                temp.write_bytes(data)
                try:
                    with ProcessPoolExecutor(1) as alone:  # a damaged PDF can crash the reader, so look at it in a process of its own
                        empty, pages = alone.submit(empty_pages, str(temp)).result()
                except Exception as e:
                    print(f"{p.name} {path}: cannot be read ({type(e).__name__}), left out", flush=True)
                    temp.unlink()
                    done.write_text("{}", encoding="utf-8")
                    continue
                if len(empty) <= pages / 2 or len(empty) > a.max_pages:
                    temp.unlink()
                    continue
                print(f"{p.name} {path}: {len(empty)} pages", flush=True)
                if a.list:
                    temp.unlink()
                    continue
                began = time.time()
                try:
                    first = dict(pool.map(page_text, [(str(temp), n) for n in empty[:6]]))
                    if len(empty) > 6 and not english(" ".join(first.values())):
                        print("   not English or nothing readable, left out", flush=True)
                        done.write_text("{}", encoding="utf-8")
                        continue
                    first.update(pool.map(page_text, [(str(temp), n) for n in empty[6:]]))
                finally:
                    temp.unlink()
                part = done.with_suffix(".tmp")
                part.write_text(json.dumps({str(n + 1): t for n, t in first.items()}, ensure_ascii=False), encoding="utf-8")
                part.replace(done)
                print(f"   done in {time.time() - began:.0f} s, {sum(map(len, first.values())):,} characters", flush=True)
            z.close()


if __name__ == "__main__":
    main()
