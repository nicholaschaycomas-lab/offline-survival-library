"""Puts finished library files into subject folders. Only moves files: never renames, changes or deletes one.

  organize.py            show what would move
  organize.py --go       move it, then correct the places in Kiwix's book list if Kiwix is closed
  organize.py --undo     put every file back where it was

Leaves out unfinished downloads and files another program has open; run it again later for those.
Every move is written to moves.json first. The search index does not need rebuilding after a move.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from library_search import library_files
from pdf_books import PDF_BOOKS, book_of

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parent
LOG = HERE / "moves.json"
KIWIX = Path(os.environ.get("APPDATA", "")) / "kiwix-desktop" / "library.xml"
KIWIX_BACKUP = HERE / "kiwix-library-backup.xml"  # Kiwix's own list from before the first move

# Folder -> how the names of its files begin. To change where something goes, edit this and run --go again.
FOLDERS = {
    "1 Medicine and Emergency": ["zimgit-medicine", "zimgit-post-disaster", "libretexts.org_en_med", "medlineplus.gov", "mdwiki", "ready.gov", "medcoe.army.mil"],
    "2 Water and Food": ["zimgit-water", "zimgit-food-preparation", "usda-2015", "cooking.", "homebrew."],
    "3 Farming and Animals": ["gardenology", "gardening.", "wikivet", "pets."],
    "4 Self-Reliance and Outdoors": ["cd3wdproject", "appropedia", "sustainability.", "outdoors.", "armypubs", "survivorlibrary"],
    "5 Building, Repair and Crafts": ["diy.", "woodworking.", "crafts.", "mechanics.", "zimgit-knots", "libretexts.org_en_workforce", "ifixit"],
    "6 Energy, Electronics and Radio": ["energypedia", "solar.lowtechmagazine", "electronics.", "ham."],
    "7 Science, Math and Engineering": ["libretexts.org_en_bio", "libretexts.org_en_chem", "libretexts.org_en_phys", "libretexts.org_en_geo",
                                        "libretexts.org_en_eng", "libretexts.org_en_math", "libretexts.org_en_stats", "biology.", "chemistry.",
                                        "physics.", "earthscience.", "engineering."],
    "8 Law, Government and Economics": ["law.", "politics.", "economics.", "libretexts.org_en_biz", "libretexts.org_en_socialsci"],
    "9 Reference and General Books": ["websters1913", "theworldfactbook", "libretexts.org_en_k12", "open-textbook-library", "gutenberg", "wikibooks", "wikipedia"],
}


def folder_for(name: str) -> str:
    if name.lower().endswith(".pdf"):
        return PDF_BOOKS[book_of(name)][5] if book_of(name) else ""
    return next((f for f, starts in FOLDERS.items() if name.startswith(tuple(starts))), "")


def duplicates() -> set[str]:
    """PDFs that are byte for byte the same as another one. The copy whose name belongs to a known book is the one to keep."""
    kept, copies = {}, set()
    pdfs = library_files((".pdf",))
    for name in sorted(pdfs, key=lambda n: (not book_of(n), n)):
        key = hashlib.sha256(pdfs[name].read_bytes()).hexdigest()
        if key in kept:
            copies.add(name)
        kept.setdefault(key, name)
    return copies


def moves() -> list[dict]:
    return json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else []


def save(log: list[dict]) -> None:
    temp = LOG.with_suffix(".tmp")
    temp.write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
    temp.replace(LOG)


def move(source: Path, target: Path) -> str:
    """Why it could not be moved, or nothing. Never replaces a file, and never copies: same drive only."""
    if target.exists():
        return "a file with that name is already there"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.rename(source, target)
    except PermissionError:
        return "open in another program (probably Kiwix)"
    except OSError as e:
        return str(e)
    return ""


def kiwix_running() -> bool:
    tasks = subprocess.run(["tasklist", "/fi", "imagename eq kiwix-desktop.exe"], capture_output=True, text=True, errors="replace")
    return "kiwix-desktop" in tasks.stdout.lower()


def fix_kiwix(files: dict[str, Path], list_file: Path = KIWIX) -> str:
    """Point Kiwix's list at the new places, and put back books it dropped when they moved."""
    if not list_file.exists():
        return "Kiwix's book list was not found, so there was nothing to correct."
    if kiwix_running():
        return "Kiwix is open, so its book list was not corrected. Close Kiwix when its downloads are done and run this again."
    entry = re.compile(r"[ \t]*<book\b(?:[^>\"]|\"[^\"]*\")*?(?:/>|>.*?</book>)[ \t]*\r?\n?", re.S)
    place = re.compile(r'(\bpath=")([^"]*)(")')
    before = list_file.read_bytes().decode("utf-8")

    def corrected(text: str) -> str:
        def one(m):
            now = files.get(re.split(r"[\\/]", html.unescape(m[2]))[-1])
            return m[1] + html.escape(str(now)) + m[3] if now else m[0]
        return place.sub(one, text, count=1)

    after = entry.sub(lambda m: corrected(m[0]), before)
    listed = set(re.findall(r'<book\b[^>]*?\bid="([^"]+)"', after))
    returned = []
    if KIWIX_BACKUP.exists():
        for m in entry.finditer(KIWIX_BACKUP.read_bytes().decode("utf-8")):
            known, where = re.search(r'\bid="([^"]+)"', m[0]), place.search(m[0])
            if known and where and known[1] not in listed and re.split(r"[\\/]", html.unescape(where[2]))[-1] in files:
                returned.append(corrected(m[0]).rstrip() + "\n")
    if returned:
        after = re.sub(r"</library>", lambda m: "".join(returned) + m[0], after, count=1)
    if after == before:
        return "Kiwix's book list is already right."
    import xml.etree.ElementTree as ET
    ET.fromstring(after.encode("utf-8"))  # stop here rather than save a broken list
    list_file.with_name(f"library before organizing {time.strftime('%Y-%m-%d %H%M%S')}.xml").write_bytes(before.encode("utf-8"))
    temp = list_file.with_suffix(".new")
    temp.write_bytes(after.encode("utf-8"))
    os.replace(temp, list_file)
    return f"Kiwix's book list now points at the new places ({len(returned)} put back). The old list is beside it."


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--undo", action="store_true")
    a = ap.parse_args()
    log, left = moves(), 0
    kiwix = (a.go or a.undo) and kiwix_running()  # moving ZIM files while it is open makes it crash, which stops its downloads
    if kiwix and a.undo:
        print("Kiwix is open, so nothing was moved. Close it once its downloads are done, then run this again.")
        return 1

    if a.undo:
        for m in reversed(list(log)):
            now, old = LIBRARY / m["to"], LIBRARY / m["from"]
            why = move(now, old) if now.exists() else "" if old.exists() else "not found"
            print(f"{'Left    ' if why else 'Put back'}  {m['to']}{': ' + why if why else ''}")
            if why:
                left += 1
            else:
                log.remove(m)
                save(log)
        for f in FOLDERS:
            try:
                (LIBRARY / f).rmdir()  # only works on an empty folder
            except OSError:
                pass
    else:
        from update_index import unfinished
        copies = duplicates()
        for name, p in library_files((".zim", ".pdf")).items():
            if p.relative_to(LIBRARY).parts[0].startswith("10 Maps"):
                continue  # map sheets already have their own folder
            folder = "_duplicates" if name in copies else folder_for(name)
            if not folder:
                print(f"No folder chosen for {name}: add it to FOLDERS in organize.py (or to pdf_books.py for a PDF)")
                continue
            target = LIBRARY / folder / name
            if p == target:
                continue
            why = unfinished(p) or ("Kiwix is open; close it once its downloads are done" if kiwix and p.suffix.lower() == ".zim" else "")
            if not why and a.go:
                record = {"from": str(p.relative_to(LIBRARY)), "to": str(target.relative_to(LIBRARY)), "when": time.strftime("%Y-%m-%d %H:%M:%S")}
                save(log + [record])
                why = move(p, target)
                if why:
                    save(log)
                else:
                    log.append(record)
            left += bool(why)
            print(f"{'Left' if why else 'Moved' if a.go else 'Would move'}  {name}{': ' + why if why else '  ->  ' + folder}")
    if a.go or a.undo:
        print(fix_kiwix(library_files()))
    print(f"{left} file(s) left where they were." if left else "Nothing was left out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
