"""Searches the Survival Library. Uses only Python itself: no internet, no AI model, no other programs.

  library_search.py purify water with bleach     show the best passages
  library_search.py --read guide-water:120       read around a passage
  library_search.py --books                      list what is searchable
  library_search.py                              keep asking until you type exit
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOOKS = HERE / "books"
READ = 6000        # characters per part when reading, as the Local Assistant's own read_file uses
PER_BOOK = 24      # candidates taken from each book before the final ranking

STOP = frozenset("""a about after all also am an and any are as at be because been before being best but by can could did do does doing
down during each every few for from get give go good had has have having help her here him his how i if in into is it its just know let like
make making many may me mean might more most much must my need needs no not now of off on one only or other our out over own please really
safe safely same she should show so some such take tell than that the their them then there these they thing things this those to too under
up us use used using very want was way ways we well were what whats when where which while who why will with without would you your
im ive dont cant isnt whats hows someone something anything somebody person people find explain steps instructions guide long
difference between happens happen work works badly bad severely properly simple easy quickly fast homemade diy""".split())

# Two-word subjects that the books file under another name
# "How long" and "how much" want a passage that gives the figure
TIME = re.compile(r"\b(?:\d[\d/.,–-]*|one|two|three|five|ten|few|half|full)\s*(?:full\s)?(?:seconds?|sec\b|minutes?|min\b|hours?|hrs?\b|days?|weeks?|months?|years?)", re.I)
SIZE = re.compile(r"\b(?:\d[\d/.,–-]*|one|two|half|quarter|1/\d)\s*(?:an?\s|of\s|level\s|heaping\s)*(?:drops?|teaspoon|tablespoon|tsp|tbsp|cups?|pints?|quarts?|lit|gallon|m[lg]\b|"
                  r"kg|g\b|grams?|ounces?|oz|pounds?|lbs?\b|psi|inch|feet|ft\b|cm|met|degrees?|°|watts?|amps?|volts?|%|percent)", re.I)

PHRASES = {"stop bleeding": "wound pressure tourniquet", "stop the bleeding": "wound pressure tourniquet", "jerky": "dried meat", "wood gas": "gasifier", "food cold": "evaporative cooler", "food cool": "evaporative cooler", "wont start": "starter battery", "won't start": "starter battery",
           "not start": "starter battery", "heart attack": "cardiac", "high blood": "hypertension", "off grid": "standalone", "water heater": "boiler",
           "root cellar": "storage", "ham radio": "amateur", "morse code": "telegraph", "birth control": "contraception"}

# Words people use -> words the books use. Counted for less than the word typed.
SYNONYMS = {
    "purify": "disinfect treat purification", "purifying": "disinfect treat purification", "sterilize": "disinfect boil", "clean": "wash disinfect",
    "bleach": "chlorine hypochlorite", "chlorine": "bleach hypochlorite", "poop": "feces excreta latrine", "toilet": "latrine sanitation",
    "bleeding": "hemorrhage tourniquet", "bleed": "hemorrhage tourniquet", "cut": "wound laceration", "gash": "wound laceration",
    "broken": "fracture splint", "break": "fracture", "bone": "fracture", "leg": "limb", "arm": "limb", "burn": "burns scald", "stitches": "suture",
    "stitch": "suture", "infected": "infection antibiotic", "fever": "temperature", "diarrhea": "dehydration rehydration", "dehydration": "rehydration",
    "dehydrated": "dehydration rehydration", "heatstroke": "heat stroke", "frostbite": "cold injury", "hypothermia": "cold rewarming",
    "childbirth": "labor delivery midwife", "birth": "labor delivery midwife", "baby": "infant newborn", "tooth": "dental dentist",
    "toothache": "tooth dental abscess", "snakebite": "snake bite venom", "cpr": "resuscitation", "choking": "airway heimlich",
    "poisonous": "toxic poison", "edible": "eat forage", "forage": "edible wild", "can": "canning", "canning": "preserve jar", "preserve": "canning drying smoking",
    "snap": "green", "jerky": "dried meat", "fridge": "refrigerator refrigeration", "refrigerator": "refrigeration cooler", "freezer": "frozen",
    "battery": "batteries", "generator": "alternator", "electricity": "power", "electric": "electrical", "solar": "photovoltaic", "car": "vehicle engine", "truck": "vehicle engine",
    "gas": "gasoline fuel", "petrol": "gasoline fuel", "fire": "campfire tinder", "stove": "cooker", "shelter": "lean-to hut",
    "garden": "soil plant", "fertilizer": "compost manure", "bugs": "pests insects", "seeds": "seed saving", "chicken": "poultry hen", "chickens": "poultry hen",
    "cow": "cattle", "goat": "goats", "pig": "swine", "slaughter": "butcher", "butcher": "slaughter", "well": "borehole", "radio": "antenna transmitter",
    "radiation": "fallout nuclear", "fallout": "radiation nuclear", "nuclear": "fallout radiation", "knot": "hitch bend", "trap": "snare", "trapping": "snare", "snare": "trap",
    "soap": "lye", "lye": "potash sodium hydroxide", "navigate": "compass navigation", "compass": "navigation", "washing": "laundry",
}
TOPICS = ("medicine", "water", "food", "emergency", "energy", "farming", "animals", "building", "vehicles", "electronics", "radio", "crafts", "trades",
          "engineering", "outdoors", "self-reliance", "science", "math", "education", "society", "reference", "dictionary", "books")


def _stem(w: str) -> str:
    """A rough stem for ranking; the index itself uses Porter stemming."""
    for end in ("ization", "ational", "ations", "ation", "ments", "ment", "ings", "ing", "ies", "ied", "ers", "ed", "es", "er", "ly", "s", "e", "y"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            w = w[:-len(end)]
            break
    return w[:-1] if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls" else w


def _like(w: str) -> str:
    """Pattern for a word and its other forms. Jerky and jerk are different words, so a final y stays."""
    return re.escape(w[:-1]) + "(?:y|i)" if re.search(r"[^aeiou]y$", w) and len(w) > 4 else re.escape(_stem(w))


class _Book:
    def __init__(self, path: Path):
        self.path, self.local, self.stamp = path, threading.local(), path.stat().st_mtime_ns
        self.info = {k: json.loads(v) for k, v in self.db().execute("SELECT key,value FROM meta")}
        self.name, self.topic, self.weight = self.info["book"], self.info["topic"], self.info["weight"]

    def db(self) -> sqlite3.Connection:
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(f"{self.path.as_uri()}?mode=ro", uri=True, check_same_thread=False)
            self.local.db.execute("PRAGMA mmap_size=1073741824")
        return self.local.db


_open: dict[str, _Book] = {}
_lock = threading.Lock()
_pool = ThreadPoolExecutor(max(4, min(12, os.cpu_count() or 4)))
problems: list[str] = []  # index files that could not be opened; a damaged one never stops the others


def put_ready_in_place(folder: Path) -> None:
    """Swap in indexes that were finished while an assistant still had the old ones open."""
    for new in folder.glob("*.ready"):
        try:
            os.replace(new, new.with_suffix(".db"))
        except OSError:
            pass  # still in use; next time


def books() -> list[_Book]:
    """All indexes on disk. Picks up new ones without a restart, and leaves out any that are damaged."""
    with _lock:
        if not _open:
            put_ready_in_place(BOOKS)
        problems.clear()
        seen = set()
        for p in sorted(BOOKS.glob("*.db")):
            seen.add(p.name)
            try:
                if p.name not in _open or _open[p.name].stamp != p.stat().st_mtime_ns:
                    _open[p.name] = _Book(p)
                    _frequency.cache_clear()
            except (sqlite3.Error, KeyError, ValueError, OSError) as e:
                _open.pop(p.name, None)
                problems.append(f"{p.name}: {e}")
        for gone in set(_open) - seen:
            del _open[gone]
        return list(_open.values())


def library_files(kinds: tuple = (".zim",)) -> dict[str, Path]:
    """Every library file by name, in the main folder or a subject folder. The index knows files by name, so they can be moved freely."""
    found: dict[str, Path] = {}
    for folder, inside, names in os.walk(HERE.parent):
        inside[:] = sorted(f for f in inside if not f.startswith(("_", ".")))
        for name in sorted(names):
            if name.lower().endswith(kinds) and not name.startswith("00 START HERE"):  # the guide is not a book
                found.setdefault(name, Path(folder) / name)
    return dict(sorted(found.items()))


def not_indexed() -> list[str]:
    """Finished library files that the index does not cover yet."""
    have = {name for b in books() for name in b.info.get("names") or [b.info["file"]]}
    return [name for name, p in library_files((".zim", ".pdf")).items() if name not in have and not Path(f"{p}.aria2").exists()]


def _quote(w: str) -> str:
    return '"' + w.replace('"', "") + '"'


@lru_cache(maxsize=4096)
def _frequency(word: str) -> int:
    def one(b):
        try:
            return b.db().execute("SELECT count(*) FROM fts WHERE fts MATCH ?", (_quote(word),)).fetchone()[0]
        except sqlite3.Error:
            return 0
    return sum(_pool.map(one, list(_open.values())))


def _ask(book: _Book, match: str, few: int):
    try:
        return [(book, *r) for r in book.db().execute(
            "SELECT p.id,p.doc,p.place,p.votes,p.text,d.title,d.section,d.first,d.last,h.s FROM "
            "(SELECT rowid AS r, bm25(fts,5.0,1.0) AS s FROM fts WHERE fts MATCH ? ORDER BY s LIMIT ?) h "
            "JOIN passages p ON p.id=h.r JOIN docs d ON d.id=p.doc ORDER BY h.s", (match, few))]
    except sqlite3.Error as e:
        problems.append(f"{book.name}: {e}")
        return []


def words_of(query: str) -> list[str]:
    found = list(dict.fromkeys(w for w in re.findall(r"[^\W_]+(?:'[a-z]+)?", query.lower().replace("’", "'"))))
    found = [w.split("'")[0] for w in found]
    useful = [w for w in found if w not in STOP and (len(w) > 1 or w.isdigit())]
    if re.search(r"\b(?:an?|the|my|our|your|water|hand|dug|dig|drill|deep|shallow|old|new)\s+well\b|\bwell (?:water|pump|casing|bucket)", query.lower()):
        useful.append("well")  # the kind with water in it
    plain = query.lower().replace("\u2019", "'")
    useful += [x for phrase, extra in PHRASES.items() if phrase in plain for x in extra.split() if x not in useful]
    return (useful or found)[:12]


# The largest general books. In battery-saving mode they are searched only when the rest has no good answer.
BIG = ("wikipedia", "survivorlibrary", "gutenberg")
LOW_POWER = os.environ.get("SURVIVAL_LOW_POWER") == "1"


def search(query: str, n: int = 5, topic: str = "", book: str = "", without: tuple = (), low_power: bool | None = None) -> list[dict]:
    """Best passages across every book, most useful first. `without` names books to leave out.
    With low_power, the largest general books are searched only when the others have no good answer: less work for the processor and the disk."""
    if (LOW_POWER if low_power is None else low_power) and not book:
        found = search(query, n, topic, book, tuple(without) + BIG, low_power=False)
        if len(found) >= n and max(r["share"] for r in found) > 0.6:
            return found
        return search(query, n, topic, book, without, low_power=False)
    shelf = [b for b in books() if b.name not in without]
    if book:
        shelf = [b for b in shelf if b.name == book.strip().lower()] or shelf
    query = re.sub(r"\bgreen beans?\b", "snap beans", query, flags=re.I)  # the name canning and garden books use
    words = words_of(query)
    if not words or not shelf:
        return []
    total = sum(b.info["passages"] for b in shelf)
    weight = {w: math.log(1 + total / (1 + _frequency(w))) for w in words}
    # "without matches", "no dentist": the thing that is missing says little about the answer
    missing = {w for m in re.findall(r"\b(?:without|no)\s+(?:an?\s+|any\s+|the\s+)?([^\W_]+)", query.lower()) for w in [m]}
    missing = {w for w in missing if w in weight} if len(set(weight) - missing) else set()
    for w in missing | {x for p, e in PHRASES.items() if p in query.lower() for x in e.split() if x in weight}:
        weight[w] *= 0.35 if w not in missing else 0.15
    also = {w: [s for s in SYNONYMS.get(w, "").split() if s not in words] for w in words}
    group = {w: "(" + " OR ".join(map(_quote, [w, *also[w]])) + ")" for w in words}
    dictionary = len(words) == 1 or re.search(r"\b(define|definition|meaning)\b", query.lower())
    shelf = [b for b in shelf if b.topic != "dictionary" or dictionary or book]

    rows: dict = {}

    def gather(match, few):
        for got in _pool.map(lambda b: _ask(b, match, few), shelf):
            for r in got:
                rows.setdefault((r[0].name, r[1]), r)

    gather(" AND ".join(group[w] for w in words), PER_BOOK)
    if missing and len(words) - len(missing) > 1:
        gather(" AND ".join(group[w] for w in words if w not in missing), PER_BOOK)
    if len(words) > 2 and len(rows) < 60:  # allow the least telling word to be missing
        for skip in sorted(words, key=weight.get)[:2 if len(words) < 6 else 3]:
            gather(" AND ".join(group[w] for w in words if w != skip), PER_BOOK // 2)
    if len(words) > 1 and len(rows) < 40:
        keep = sorted(words, key=weight.get, reverse=True)[:6]
        gather(" OR ".join(_quote(w) for w in keep), PER_BOOK // 2)

    stems = {w: re.compile(r"\b" + _like(w), re.I) for w in words}
    near = {w: re.compile(r"\b(?:" + "|".join(_like(s) for s in also[w]) + ")", re.I) if also[w] else None for w in words}
    wanted = (TIME if re.search(r"\bhow (?:long|soon|often)\b", query.lower()) else
              SIZE if re.search(r"\bhow (?:much|many|hot|deep|big|far)\b|\b(?:dose|dosage|ratio|temperature)\b", query.lower()) else None)
    everything = sum(weight.values())
    topic = topic.strip().lower()
    scored = []
    for r in rows.values():
        b, pid, doc, place, votes, text, title, section, first, last, _ = r
        heading, score, covered, spots = f"{title} {section}", 0.0, 0.0, []
        for w in words:
            hits = [m.start() for m in stems[w].finditer(text)]
            part = 1.0
            in_title = bool(stems[w].search(title))
            in_section = bool(stems[w].search(section))
            if not hits and not in_title and near[w]:
                hits, part = [m.start() for m in near[w].finditer(text)], 0.6
                in_title = bool(near[w].search(title))
            if hits or in_title or in_section:
                covered += weight[w] * part
                tf = len(hits) / (len(hits) + 1.5 * (0.4 + 0.6 * len(text) / 1000)) if hits else 0
                score += weight[w] * part * (tf + (0.55 if in_title else 0) + (0.2 if in_section else 0))
                if hits:
                    spots.append(hits)
        share = covered / everything
        if len(spots) > 1:  # words close together are more likely to be about the question
            gap = min(max(min(abs(h - s) for h in hs) for hs in spots[1:]) for s in spots[0][:20])
            score *= 1 + 0.35 * math.exp(-gap / 150)
        if wanted:
            figures = [m.start() for m in wanted.finditer(text)]
            closest = min((abs(f - h) for f in figures for hs in spots for h in hs[:20]), default=999)
            score *= 1.3 if closest < 100 else 1.1 if figures else 0.8
        score *= share ** 2 * b.weight / everything
        if votes:
            score *= 1 + 0.06 * math.log1p(max(0, votes))
        if place.startswith("question"):
            score *= 0.6  # the answers matter more than the question
        if len(text) < 200 and b.topic != "dictionary":
            score *= 0.75
        if text.count(". . .") + text.count("....") > 3 or re.match(r"(index|contents|table of contents|references|bibliography)\b", title.lower()):
            score *= 0.3  # contents lists and indexes
        if topic and topic == b.topic:
            score *= 1.3
        scored.append((score, share, r))
    # When the manuals cover a health, water or emergency question, they go ahead of forum posts
    top = max((x[0] for x in scored), default=0)
    manual = max((x[0] for x in scored if x[2][0].topic in ("medicine", "water", "emergency")), default=0)
    if manual > 0.4 * top:
        scored = [(x[0] * (0.55 if x[2][0].name.endswith("-qa") else 1), *x[1:]) for x in scored]
    scored.sort(key=lambda x: -x[0])

    out, docs, texts, per_book = [], {}, set(), {}
    for score, share, r in scored:
        b, pid, doc, place, votes, text, title, section, first, last, _ = r
        same = re.sub(r"\W+", "", text.lower())[:160]
        if docs.get((b.name, doc), 0) >= 1 + (last - first > 30) or same in texts or per_book.get(b.name, 0) >= max(2, (n + 1) // 2) and not book:
            continue
        docs[(b.name, doc)] = docs.get((b.name, doc), 0) + 1
        per_book[b.name] = per_book.get(b.name, 0) + 1
        texts.add(same)
        out.append({"ref": f"{b.name}:{pid}", "source": b.info["title"], "title": title, "section": section, "place": place, "text": text,
                    "score": round(score, 3), "share": round(share, 2), "topic": b.topic, "file": b.info["file"]})
        if len(out) >= n:
            break
    return out


def following(ref: str, text: str, more: int = 1) -> str:
    """The passage with the next ones of the same document (and same forum answer) added, if there are any."""
    name, _, pid = ref.partition(":")
    book = next((b for b in books() if b.name == name), None)
    if not book:
        return text
    rows = book.db().execute("SELECT n.text FROM passages p JOIN passages n ON n.id BETWEEN p.id+1 AND p.id+? AND n.doc=p.doc AND "
                             "(n.place=p.place OR p.place LIKE 'p. %') WHERE p.id=? ORDER BY n.id", (more, int(pid))).fetchall()
    return "\n".join([text, *(r[0] for r in rows)])

def read(ref: str, part: int = 1) -> dict:
    """The text around a passage. Part 1 starts just before it; later parts carry on from there."""
    m = re.search(r"([a-z0-9][a-z0-9-]*)\s*:\s*(\d+)", ref.lower())
    if not m:
        raise ValueError("Give a ref exactly as search shows it, for example guide-water:120.")
    book = next((b for b in books() if b.name == m[1]), None)
    if not book:
        raise ValueError(f"No book is called {m[1]!r}.")
    db, pid = book.db(), int(m[2])
    row = db.execute("SELECT d.title,d.section,d.first,d.last,d.path FROM passages p JOIN docs d ON d.id=p.doc WHERE p.id=?", (pid,)).fetchone()
    if not row:
        raise ValueError(f"There is no passage {ref}.")
    title, section, first, last, path = row
    start = first if last - first < 5 else max(first, pid - 1)
    end = db.execute("SELECT text FROM passages WHERE id=?", (last,)).fetchone()[0]
    if end.endswith("read from the library file.]") or book.name.startswith("wikipedia"):  # only the opening is in the index
        text = _whole_book(book, path)
    else:
        pieces, place = [], None
        for p, t in db.execute("SELECT place,text FROM passages WHERE id BETWEEN ? AND ? ORDER BY id", (start, last)):
            pieces.append((f"[{p}]\n" if p and p != place else "") + t)
            place = p
        text = "\n".join(pieces)
    total = max(1, -(-len(text) // READ))
    if not 1 <= part <= total:
        raise ValueError(f"{ref} has {total} part(s).")
    return {"ref": ref, "source": book.info["title"], "title": title, "section": section, "part": part, "parts": total,
            "text": text[(part - 1) * READ:part * READ]}


@lru_cache(maxsize=2)
def _whole(file: str, path: str) -> str:
    from update_index import parse, to_text, wikipedia_text
    from zimread import Zim
    where = library_files().get(file)
    if not where:
        raise ValueError(f"The library file {file} is missing, so only the passages search shows can be read.")
    z = Zim(where)
    try:
        page = z.read("C/" + path)
        return wikipedia_text(page) if file.startswith("wikipedia") else to_text(parse(page))
    finally:
        z.close()


def _whole_book(book: _Book, path: str) -> str:
    sys.path.insert(0, str(HERE)) if str(HERE) not in sys.path else None
    return _whole(book.info["file"], path)


def describe(r: dict) -> str:
    where = " > ".join(x for x in (r["source"], r["section"] if len(r["section"]) < 90 else "", r["title"]) if x)
    return where + (f" ({r['place']})" if r.get("place") else "")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", nargs="*")
    ap.add_argument("-n", type=int, default=5)
    ap.add_argument("--topic", default="")
    ap.add_argument("--read", metavar="REF")
    ap.add_argument("--part", type=int, default=1)
    ap.add_argument("--books", action="store_true")
    ap.add_argument("--low-power", action="store_true", help="battery-saving mode: search the largest general books only when needed")
    a = ap.parse_args()

    def show(q):
        began = time.time()
        found = search(q, a.n, a.topic, low_power=a.low_power or None)
        for i, r in enumerate(found, 1):
            print(f"\n{i}. {describe(r)}\n   ref {r['ref']}\n{r['text']}")
        print(f"\n{len(found)} result(s) in {time.time() - began:.1f} s. To read more, type: read REF")

    def more(ref, part=1):
        try:
            r = read(ref, part)
            print(f"\n{describe(r)}, part {r['part']} of {r['parts']}\n{r['text']}")
            if r["part"] < r["parts"]:
                print(f"\nTo go on, type: read {r['ref']} {part + 1}")
        except ValueError as e:
            print(e)

    if a.books:
        for b in sorted(books(), key=lambda b: (b.topic, b.name)):
            print(f"{b.topic:14} {b.name:32} {b.info['docs']:>8,} documents  {b.info['title']}")
    elif a.read:
        more(a.read, a.part)
    elif a.words:
        show(" ".join(a.words))
    else:
        print("Survival Library search. Type what you need, or: read REF, or: exit")
        while True:
            try:
                q = input("\nSearch: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if q.lower() in ("exit", "quit"):
                break
            m = re.match(r"read\s+(\S+:\d+)(?:\s+(\d+))?$", q, re.I)
            if m:
                more(m[1], int(m[2] or 1))
            elif q:
                show(q)
    for p in problems:
        print(f"Damaged index, skipped: {p}", file=sys.stderr)


if __name__ == "__main__":
    main()
