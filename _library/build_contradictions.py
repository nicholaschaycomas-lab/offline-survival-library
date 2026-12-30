"""Makes the checked answers (CONTRADICTIONS - Which Source to Trust.md) searchable, ranked above everything else.

update_index.py runs this by itself whenever the .md file has changed. Each topic becomes two passages: the checked
answer, and the conflicting quotes. Only the answer is put in the search, so bad advice is never what a search finds first.
"""
import json
import os
import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "books" / "contradictions.db"
KEYWORDS = HERE / "sources" / "contradiction-keywords.json"  # topic -> extra words people might search for
VERDICT = {"Do not follow": "WRONG, do not follow", "Agrees": "Correct"}


def field(part: str, name: str) -> str:
    m = re.search(rf"^\*\*{re.escape(name)}:\*\* (.+)$", part, re.M)
    return m[1].strip() if m else ""


def topics(md: str):
    """(title, checked answer, what the books say) for each numbered topic."""
    checked = re.search(r"^Checked (\d+ \w+ \d{4})", md, re.M)
    for part in re.split(r"^## (?=\d+\. )", md, flags=re.M)[1:]:
        part = re.split(r"^## ", part, flags=re.M)[0]
        title = re.match(r"\d+\. (.+)", part)[1].strip()
        against = "; ".join(re.findall(r"\[([^\]]+)\]\(http", field(part, "Checked against")))
        answer = (f"CHECKED ANSWER, where books in this library disagree. {title}.\n{field(part, 'Use this')}\n"
                  f"Why: {field(part, 'Why')}\n"
                  f"Trust: {field(part, 'Trust in this library')} Checked {checked[1] if checked else ''} against {against}.")
        quotes = []
        for verdict, book, quote in re.findall(r"^- ([^:\n]+): (.+?) \(`[^`]+`\): (\".*\")$", part, re.M):
            quotes.append(f"- {VERDICT.get(verdict, verdict)}: {book} says {quote}")
        said = f"What the books say about: {title}. The checked answer is just above.\n" + "\n".join(quotes)
        note = field(part, "Note")
        yield title, answer, said + (f"\nNote: {note}" if note else "")


def build(source: Path) -> int:
    from update_index import SCHEMA, known
    md = source.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    words = json.loads(KEYWORDS.read_text(encoding="utf-8")) if KEYWORDS.exists() else {}
    topic, weight, about = known(source.name)
    temp = OUT.with_suffix(".building")
    temp.unlink(missing_ok=True)
    db = sqlite3.connect(temp)
    db.executescript(SCHEMA)
    n = 0
    for n, (title, answer, said) in enumerate(topics(md), 1):
        heading = f"Which source to trust: {title}"
        section = f"Contradiction log, checked answer. {words.get(title, '')}".strip()
        db.execute("INSERT INTO docs VALUES(?,?,?,?,?,?)", (n, source.name, heading, section, 2 * n - 1, 2 * n))
        db.executemany("INSERT INTO passages VALUES(?,?,?,?,?)", [(2 * n - 1, n, "", 0, answer), (2 * n, n, "", 0, said)])
        db.execute("INSERT INTO fts(rowid,title,body) VALUES(?,?,?)", (2 * n - 1, f"{heading} {section}", answer))
    if not n:
        db.close()
        temp.unlink()
        raise ValueError(f"No numbered topics were found in {source.name}.")
    stat = source.stat()
    info = {"file": source.name, "size": stat.st_size, "mtime": int(stat.st_mtime), "version": 1, "book": "contradictions",
            "title": "Contradiction log: which source to trust", "about": about, "topic": topic, "weight": weight, "date": "",
            "docs": n, "passages": 2 * n, "scans": [], "unread": [], "full": False, "seconds": 0}
    db.executemany("INSERT INTO meta VALUES(?,?)", [(k, json.dumps(v)) for k, v in info.items()])
    db.commit()
    db.close()
    os.replace(temp, OUT)
    return n


def build_if_changed() -> None:
    source = next(HERE.parent.glob("CONTRADICTIONS*.md"), None)
    if not source:
        return
    from update_index import book_info
    OUT.parent.mkdir(exist_ok=True)
    have, stat = book_info(OUT) if OUT.exists() else None, source.stat()
    if have and (have["size"], have["mtime"]) == (stat.st_size, int(stat.st_mtime)):
        return
    try:
        print(f"Checked answers: {build(source)} topics made searchable.", flush=True)
    except PermissionError:
        print("Checked answers: a search window is using the old copy. Close it and run this again.", flush=True)


if __name__ == "__main__":
    build_if_changed()
