"""Builds the search index for every finished .zim (and .pdf) file in the Survival Library.

Run it again whenever new files finish downloading: it only does new or changed files, skips unfinished
downloads, and never moves, changes or deletes a library file. Works with no internet.

  update_index.py                 index whatever is new
  update_index.py --only water    only files with "water" in the name
  update_index.py --rebuild       redo everything
  update_index.py --full-books    also index every page of Project Gutenberg (very large, many hours)
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

import build_contradictions
from library_search import library_files, put_ready_in_place
from pdf_books import PDF_BOOKS, book_of, part_title
from zimread import Incomplete, Zim

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parent
BOOKS = HERE / "books"
# Raise one of these when the way text is extracted changes, so that the books it affects are redone
QA_VERSION, BOOK_VERSION = 3, 5  # forum answers and LibreTexts; everything else
TARGET, LIMIT = 1100, 1500  # characters per passage, sized so five fit easily in the agent's 16K context

# name in the file -> (topic, how much to trust it when ranking, plain description for the catalogue)
KNOWN = {
    "CONTRADICTIONS": ("emergency", 1.7, "Checked answers where books in this library disagree, with the source to trust"),
    "zimgit-medicine": ("medicine", 1.65, "Field and emergency medicine books"),
    "zimgit-water": ("water", 1.55, "Finding, collecting and purifying water"),
    "zimgit-food-preparation": ("food", 1.25, "Preparing and storing food without modern supplies"),
    "zimgit-post-disaster": ("emergency", 1.5, "Post-disaster manuals: first aid, shelter, hunting, trapping, preparedness"),
    "zimgit-knots": ("crafts", 1.2, "Knots, ladders, lashings and sutures"),
    "usda-2015": ("food", 1.65, "USDA guide to safe home canning"),
    "cd3wdproject.org": ("self-reliance", 1.2, "900+ technical manuals for low-resource living: farming, water, health, building, energy"),
    "appropedia": ("self-reliance", 1.1, "Wiki of low-cost sustainable technology"),
    "energypedia": ("energy", 1.0, "Wiki of off-grid and renewable energy"),
    "solar.lowtechmagazine.com": ("energy", 1.05, "Articles on low-tech and pre-industrial methods"),
    "gardenology.org": ("farming", 1.0, "Plant and garden encyclopedia"),
    "wikivet.net": ("animals", 1.05, "Veterinary medicine encyclopedia"),
    "theworldfactbook": ("reference", 0.9, "Facts about every country"),
    "websters1913": ("dictionary", 0.45, "English dictionary"),
    "medcoe.army.mil_en_borden": ("medicine", 1.45, "Borden Institute military medicine textbooks, including Emergency War Surgery"),
    "armypubs": ("self-reliance", 1.05, "US Army field and technical manuals: engineering, construction, water, medicine, survival"),
    "survivorlibrary.com": ("self-reliance", 0.95, "About 7,000 books from before 1920 on farming, crafts, medicine, tools and industry"),
    "ifixit": ("electronics", 1.0, "Repair guides for devices, appliances, tools and vehicles"),
    "wikibooks": ("education", 0.85, "How-to books, cookbook and textbooks"),
    "open-textbook-library": ("education", 0.85, "College textbooks"),
    "wikipedia": ("reference", 0.8, "Encyclopedia, text only"),
    "gutenberg": ("books", 0.8, "Project Gutenberg: public-domain books"),
    "medlineplus.gov": ("medicine", 1.3, "Plain-language health encyclopedia and drug information from the US National Library of Medicine"),
    "mdwiki": ("medicine", 1.3, "Medical encyclopedia: conditions, medicines and treatment"),
    "ready.gov": ("emergency", 1.1, "US government advice on preparing for disasters and emergencies"),
    "libretexts.org_en_med": ("medicine", 1.25, "Medicine and nursing textbooks"),
    "libretexts.org_en_chem": ("science", 1.0, "Chemistry textbooks"),
    "libretexts.org_en_phys": ("science", 0.95, "Physics textbooks"),
    "libretexts.org_en_geo": ("science", 0.95, "Earth science textbooks"),
    "libretexts.org_en_bio": ("science", 1.0, "Biology textbooks"),
    "libretexts.org_en_eng": ("engineering", 0.95, "Engineering textbooks"),
    "libretexts.org_en_math": ("math", 0.9, "Mathematics textbooks"),
    "libretexts.org_en_stats": ("math", 0.9, "Statistics textbooks"),
    "libretexts.org_en_k12": ("education", 0.95, "School textbooks, kindergarten to grade 12"),
    "libretexts.org_en_workforce": ("trades", 1.05, "Trades textbooks: carpentry, plumbing, electrical, welding, cooking"),
    "libretexts.org_en_biz": ("society", 0.8, "Business textbooks"),
    "libretexts.org_en_socialsci": ("society", 0.8, "Social science textbooks"),
    "biology.stackexchange.com": ("science", 0.9, ""), "chemistry.stackexchange.com": ("science", 0.9, ""),
    "physics.stackexchange.com": ("science", 0.75, ""), "earthscience.stackexchange.com": ("science", 0.9, ""),
    "cooking.stackexchange.com": ("food", 1.0, ""), "homebrew.stackexchange.com": ("food", 0.95, ""),
    "crafts.stackexchange.com": ("crafts", 1.0, ""), "woodworking.stackexchange.com": ("crafts", 1.0, ""),
    "diy.stackexchange.com": ("building", 1.0, ""), "mechanics.stackexchange.com": ("vehicles", 1.0, ""),
    "electronics.stackexchange.com": ("electronics", 0.85, ""), "ham.stackexchange.com": ("radio", 1.05, ""),
    "engineering.stackexchange.com": ("engineering", 0.9, ""), "gardening.stackexchange.com": ("farming", 1.05, ""),
    "outdoors.stackexchange.com": ("outdoors", 0.95, ""), "pets.stackexchange.com": ("animals", 1.0, ""),
    "sustainability.stackexchange.com": ("self-reliance", 1.0, ""), "law.stackexchange.com": ("society", 0.7, ""),
    "politics.stackexchange.com": ("society", 0.65, ""), "economics.stackexchange.com": ("society", 0.7, ""),
}

SCHEMA = """
PRAGMA page_size=8192; PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-65536;
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE docs(id INTEGER PRIMARY KEY, path TEXT, title TEXT, section TEXT, first INTEGER, last INTEGER);
CREATE TABLE passages(id INTEGER PRIMARY KEY, doc INTEGER, place TEXT, votes INTEGER, text TEXT);
CREATE VIRTUAL TABLE fts USING fts5(title, body, content='', tokenize='porter unicode61 remove_diacritics 2');
"""


def slug(name: str) -> str:
    """Short, steady name for a book: no language, edition or date, so a newer edition replaces the older one."""
    s = re.sub(r"\.(zim|pdf)$", "", name, flags=re.I)
    s = re.sub(r"_\d{4}-\d{2}[a-z]?$", "", s)
    s = re.sub(r"_(en|mul)(_all)?(_(maxi|mini|nopic))?(?=_|$)", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s.lower().replace(".stackexchange.com", "-qa").replace(".org", "")
                  .replace(".com", "").replace(".net", "").replace("zimgit", "guide")).strip("-")


def version(name: str) -> int:
    return QA_VERSION if "stackexchange" in name or "libretexts" in name else BOOK_VERSION


def known(name: str, book: str = ""):
    if book in PDF_BOOKS:
        return PDF_BOOKS[book][2:5]
    for key, value in KNOWN.items():
        if name.startswith(key):
            return value
    if re.match(r"[A-Z]{2}_.+_TM_geo\.pdf$", name):
        return ("maps", 0.8, "USGS topographic map sheet")
    return ("other", 1.0, "")


# ---------------------------------------------------------------- web page to plain text
BLOCK = {"p", "div", "section", "article", "ul", "ol", "dl", "dt", "dd", "table", "blockquote", "figure", "figcaption", "center",
         "header", "main", "hr", "form", "address", "details", "summary", "tbody", "thead", "caption"}
DROP = {"script", "style", "nav", "footer", "svg", "noscript", "button", "input", "select", "head", "iframe", "video", "audio", "template"}
DROP_CLASS = re.compile(r"\b(navbox|mw-editsection|toc|reference|reflist|noprint|catlinks|zim-footer|metadata|mw-jump-link|"
                        r"printfooter|mt-feedback|mt-author-container|site-header|battery_bg)\b")


def to_text(node) -> str:
    out: list[str] = []

    def walk(e, pre):
        tag = e.tag if isinstance(e.tag, str) else None
        if tag is None or tag in DROP or DROP_CLASS.search(e.get("class") or "") or "display:none" in (e.get("style") or "").replace(" ", ""):
            return
        close = ""
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            out.append("\n\n# ")
            close = "\n"
        elif tag == "li":
            out.append("\n- ")
        elif tag == "tr":
            out.append("\n")
        elif tag in ("td", "th"):
            close = " | "
        elif tag == "br":
            out.append("\n")
        elif tag == "pre":
            out.append("\n")
            pre, close = True, "\n"
        elif tag in BLOCK:
            out.append("\n")
            close = "\n"
        elif tag == "sup":
            out.append("^")
        if e.text:
            out.append(e.text if pre else re.sub(r"\s+", " ", e.text))
        for c in e:
            walk(c, pre)
            if c.tail:
                out.append(c.tail if pre else re.sub(r"\s+", " ", c.tail))
        out.append(close)

    walk(node, False)
    lines = [re.sub(r"[ \t\xa0]+", " ", s).strip(" |") for s in "".join(out).split("\n")]
    return "\n".join(s for s in lines if s and s not in ("#", "-", "^"))


def parse(data: bytes):
    import lxml.html
    head = data[:2048].lower()
    found = re.search(rb"charset=[\"']?([\w-]+)", head)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = data.decode(found.group(1).decode() if found else "cp1252", "replace")
        except LookupError:
            text = data.decode("cp1252", "replace")
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text).replace("\0", "")
    return lxml.html.document_fromstring(text) if text.strip() else None


ENGLISH = frozenset("the of and to in is that it for with as on are be this by from or an at not can you if which have".split())
FOREIGN = frozenset("de la les des et est une dans pour que el los las del una por con para der die und das den von mit ist nicht ein eine "
                    "het een van niet voor il di che per non della si os um uma nao com da em na w nie jest sie do z dan yang untuk dengan".split())


def english(text: str) -> bool:
    sample = text[:6000]
    if len(sample) < 200:
        return sum(c.isascii() for c in sample) > 0.8 * len(sample)
    if sum(ord(c) > 0x24F for c in sample) > 0.25 * len(sample):
        return False
    words = re.findall(r"[^\W\d_]+", sample.lower())
    return sum(w in FOREIGN for w in words) <= max(4, 1.2 * sum(w in ENGLISH for w in words))


def chunks(text: str):
    """Split on paragraph ends into passages of about TARGET characters, keeping each heading with its text."""
    parts: list[str] = []
    for line in text.split("\n"):
        while len(line) > LIMIT:
            cut = max(line.rfind(s, TARGET // 2, TARGET) for s in (". ", "? ", "! ", "; "))
            cut = cut + 1 if cut > 0 else (line.rfind(" ", TARGET // 2, TARGET) if line.rfind(" ", TARGET // 2, TARGET) > 0 else TARGET)
            parts.append(line[:cut].strip())
            line = line[cut:].strip()
        if line:
            parts.append(line)
    out, cur, size = [], [], 0
    for p in parts:
        heading = p.startswith("# ")
        if cur and (size + len(p) > LIMIT or (heading and size > TARGET * 0.6) or size > TARGET):
            carry = []
            while cur and cur[-1].startswith("# "):  # a heading belongs with what follows it
                carry.insert(0, cur.pop())
            if cur:
                out.append("\n".join(cur))
            cur, size = carry, sum(map(len, carry))
        cur.append(p)
        size += len(p) + 1
    if cur:
        if out and size < 250:
            out[-1] += "\n" + "\n".join(cur)
        else:
            out.append("\n".join(cur))
    return out


# ---------------------------------------------------------------- one extractor for each kind of book
# Each yields (path, title, section, [(place, votes, text), ...])
def pages_in_order(z: Zim, keep):
    """Entries whose mime and path pass `keep`, in storage order, so each block is unpacked once."""
    found = []
    for i in range(z.count):
        mime, key, title, where = z.entry(i)
        if mime and key[0] in "CA" and keep(mime, key[2:]):
            found.append((where, key[2:], title))
    found.sort()
    return found


def stack_exchange(z: Zim):
    for where, path, title in pages_in_order(z, lambda m, p: m.startswith("text/html") and re.match(r"questions/\d+/", p)):
        doc = parse(z.blob(where))
        if doc is None:
            continue
        question = doc.xpath('//div[@id="question"]')
        answers = doc.xpath('//div[starts-with(@id,"answer-") and @data-answerid]')
        if not question or not answers:
            continue
        body = question[0].xpath('.//div[contains(@class,"js-post-body")]')
        tags = list(dict.fromkeys(t.text_content().strip() for t in question[0].xpath('.//a[contains(@class,"post-tag")]')))
        rows = [("question", int(question[0].get("data-score") or 0), c) for c in chunks(to_text(body[0]) if body else "")][:3]
        kept = 0
        for a in sorted(answers, key=lambda a: -int(a.get("data-score") or 0)):
            score = int(a.get("data-score") or 0)
            best = "accepted" in (a.get("class") or "")
            b = a.xpath('.//div[contains(@class,"js-post-body")]')
            if not b or (score < 0 and not best):
                continue
            kept += 1
            rows += [(f"answer, {score} votes" + (", accepted" if best else ""), score, c) for c in chunks(to_text(b[0]))]
        if kept:
            yield path, title, ", ".join(tags), rows


def libretexts(z: Zim):
    shared = json.loads(z.read("C/content/shared.json"))
    names = {str(p["id"]): (p["title"], p["path"]) for p in shared["pages"]}
    for where, path, _ in pages_in_order(z, lambda m, p: re.match(r"content/page_content_\d+\.json$", p)):
        title, place = names.get(re.search(r"(\d+)\.json", path)[1], ("", ""))
        if re.search(r"(Front|Back)_Matter|TitlePage|InfoPage|Table_of_Contents|Licensing|Glossary$", place):
            continue
        body = json.loads(z.blob(where)).get("htmlBody") or ""
        doc = parse(body.encode()) if body.strip() else None
        text = to_text(doc) if doc is not None else ""
        crumbs = [re.sub(r"^\w+:\s*", "", html.unescape(c.replace("_", " "))) for c in place.split("/")[1:-1]]
        if len(text) > 150 and english(text):
            yield path, title, " > ".join(crumbs[-3:]), [("", 0, c) for c in chunks(text)]


NAV = re.compile(r"^(Back to (Home Page|list) |or\b|Previous|Next|Contents|Table of contents|Home)[^.]{0,60}$|^Back to Home Page of CD3WD.*$", re.I)


def web_pages(z: Zim):
    """Wikis and plain web sites."""
    name, volumes = z.path.name, {}
    other_language = (re.compile(r"solar\.lowtechmagazine\.com/[a-z]{2}(-[a-z]+)?/") if "lowtech" in name else
                      re.compile(r"ready\.gov/[a-z]{2}(-[a-z]+)?/|\?|pinterest") if name.startswith("ready.gov") else
                      re.compile(r"^(Wikibooks|Subject|Shelf|Department|Cookbook_talk|Transwiki):|RuneScape|Chess_Opening") if name.startswith("wikibooks") else  # the same pages again in other languages
                      re.compile(r"/(zh|es|fr|de|it|pt|ru|ar|hi|id|ja|ko|nl|pl|sv|tr|uk|vi|sw|bn|fa|he|ro|cs|el|th|ur|ta|te|[a-z]{2}-[a-z]+)$"))
    skip = re.compile(r"(^|/)(tags|page|categories|archives)/|^(Category|Special|Template|User|Talk|File|Help|MediaWiki):|_page=\d+$")
    if name.startswith("wikivet"):  # its category pages hold the overview of each group of diseases
        skip = re.compile(r"^(Special|Template|User|Talk|File|Help|MediaWiki):|Flashcards?$")
    for where, path, title in pages_in_order(z, lambda m, p: m.startswith("text/html") and not other_language.search(p) and not skip.search(p)):
        doc = parse(z.blob(where))
        if doc is None:
            continue
        tag = doc.xpath("//title")
        root = None
        for x in ('//div[@id="mw-content-text"]', '//article', '//main', '//body'):
            hit = doc.xpath(x)
            if hit:
                root = hit[0]
                break
        if root is None or (root.get("lang") or "en")[:2].lower() != "en":
            continue
        text = "\n".join(s for s in to_text(root).split("\n") if not NAV.match(s))
        if path.startswith("Category:"):
            text = re.split(r"# (?:Pages in category|Subcategories|Media in category)", text)[0].strip()
            if len(text) < 300:
                continue
            title = title.removeprefix("Category:")
        if len(text) < (30 if "webster" in name else 150) or not ("webster" in name or english(text)):
            continue
        if "/" in title and (title == path or "." in title):  # no real title: use the page's own, or the book named on it
            title = (tag[0].text_content().strip() if tag else "") or ""
        title = re.sub(r"\s*(\||—|-)\s*(LOW.TECH MAGAZINE|Webster).*$", "", re.sub(r"\s+", " ", title)).strip()
        section = ""
        shelf = re.match(r"html/(\d+)/", path)
        if shelf and "textbook" in name:  # a chapter: name the book it is in
            if shelf[1] not in volumes:
                record = z.read(f"C/books/{shelf[1]}.json")
                volumes[shelf[1]] = json.loads(record).get("title", "") if record else ""
            section = volumes[shelf[1]]
            text = re.sub(r"^(Previous Section|Table of Contents|Next Section)\n", "", text, count=3, flags=re.M)
        book = re.search(r"^(.{8,160}?\([^()\n]*\d{4}[^()\n]*\bp\.\))", text, re.M)
        if book:
            section = book[1].lstrip("#- ").strip()
        if not title:
            head = re.search(r"^# (.{4,120})$", text, re.M)
            title = head[1] if head else section or text.split("\n")[0][:100]
        linked = sum(len(a.text_content()) for a in root.iter("a") if a.get("href"))
        if "file is Named:" in text or (linked > 0.7 * len(text) and "webster" not in name):
            continue  # only a list of links, or a page that just shows one picture
        yield path, title, section, [("", 0, c) for c in chunks(text)]


def printed_rows(words: list) -> list:
    """Words put back into the lines they are printed on, with | where there is a wide gap between columns."""
    lines: list[list] = []
    for w in sorted(words, key=lambda w: (w[1] + w[3]) / 2):
        mid, height = (w[1] + w[3]) / 2, w[3] - w[1]
        if lines and abs(mid - lines[-1][0]) < 0.45 * height:
            lines[-1][1].append(w)
        else:
            lines.append([mid, [w]])
    out = []
    for _, row in lines:
        row.sort(key=lambda w: w[0])
        text = row[0][4]
        for a, b in zip(row, row[1:]):
            text += (" | " if b[0] - a[2] > 0.8 * (a[3] - a[1]) else " ") + b[4]
        out.append(text)
    return out


def pdf_page(page) -> str:
    """A page as text, with each row of a ruled table on one line: doses and amounts must stay beside their labels."""
    words: dict[int, list] = {}
    for w in page.get_text("words"):
        words.setdefault(w[5], []).append(w)
    blocks = []
    for x0, y0, x1, y1, text, number, kind in page.get_text("blocks", sort=False):
        if kind == 0:
            own = words.get(number, [])
            if len(own) > len(text.split()):  # some PDFs lose the spaces in plain text but not in the word list
                text = "".join(("" if k == 0 else " " if w[6] == own[k - 1][6] else "\n") + w[4] for k, w in enumerate(own))
            blocks.append([x0, y0, x1, y1, text, number, None])
    if len(page.get_drawings()) > 3:
        try:
            tables = [t for t in page.find_tables(strategy="lines", use_layout=False).tables if t.col_count > 1 and t.row_count > 1]
        except Exception:
            tables = []
        for t in tables:
            x0, y0, x1, y1 = t.bbox
            members: list = []
            while True:  # the ruled part is often smaller than the table, so take in every block it touches
                more = [b for b in blocks if b[6] is None and b not in members and b[0] < x1 and b[2] > x0 and b[1] < y1 - 1 and b[3] > y0 + 1]
                if not more:
                    break
                members += more
                x0, y0, x1, y1 = (min(x0, *(b[0] for b in more)), min(y0, *(b[1] for b in more)),
                                  max(x1, *(b[2] for b in more)), max(y1, *(b[3] for b in more)))
            rows = printed_rows([w for b in members for w in words.get(b[5], [])])
            if len(rows) > 1 and sum(" | " in r for r in rows) > len(rows) / 4:
                for k, b in enumerate(sorted(members, key=blocks.index)):
                    b[6] = "\n".join(rows) if k == 0 else ""
    out = []
    for *_, text, _, table in blocks:
        if table is not None:
            out.append(table)
            continue
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
        out += [re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n|\n(?=\s*(?:[•●▪♦\-–]|\d+[.)])\s)", text)]
    return "\n".join(b for b in out if b)

def pdf_rows(data: bytes, only: int = 0):
    """Passages for each page, the PDF's own title, and (pages, pages without text).
    Pages that are only pictures use the text that ocr_scans.py read from them, if it has been run. `only` reads one page."""
    import pymupdf
    ocr = HERE / "ocr" / f"{hashlib.md5(data).hexdigest()}.json"
    read = json.loads(ocr.read_text(encoding="utf-8")) if ocr.exists() else {}
    pymupdf.TOOLS.mupdf_display_errors(False)
    with pymupdf.open(stream=data, filetype="pdf") as d:
        if d.needs_pass and not d.authenticate(""):
            return [], "", (d.page_count, d.page_count)
        rows, empty = [], 0
        for n in [only] if only else range(1, d.page_count + 1):
            text = pdf_page(d[n - 1])
            if len(text) < 40 and read.get(str(n)):
                text = re.sub(r"-\n(?=[a-z])", "", read[str(n)]).replace("\n", " ")
            if len(text) < 40:
                empty += 1
                continue
            rows += [(f"p. {n}", 0, c) for c in chunks(text)]
        return rows, (d.metadata or {}).get("title") or "", (d.page_count, empty)


_reader: ProcessPoolExecutor | None = None


def pdf_rows_safely(data: bytes):
    """pdf_rows in a process of its own. A broken PDF can crash the PDF reader outright; then only its bad pages are lost."""
    global _reader

    def ask(*a):
        global _reader
        _reader = _reader or ProcessPoolExecutor(1)
        try:
            return _reader.submit(pdf_rows, *a).result()
        except BrokenProcessPool:
            _reader.shutdown(wait=False)
            _reader = None
            return None

    whole = ask(data)
    if whole:
        return whole
    rows, title, pages, empty, n = [], "", 1, 0, 1
    while n <= pages and n <= 2000:
        got = ask(data, n)
        if got:
            more, title, (pages, none) = got
            rows += more
            empty += none
        else:
            empty += 1
            if n == 1:  # the count of pages is not known yet, so ask the next one
                pages = 2
        n += 1
    if not rows:
        raise RuntimeError("it crashes the PDF reader")
    return rows, title, (pages, empty)


ARMY_MANUAL = re.compile(r"(?:^|[_ \-])(?:fm|tm|tb[ _]?med|tb|tc|atp|attp|adp|adrp|stp|gta|p(?=\d)|da[ _]?pam|pam)[ _\-]?\d", re.I)


def army_titles(z: Zim) -> dict:
    """PDF name -> (number and title, date), from the record page of each publication."""
    names = {}
    for where, path, _ in pages_in_order(z, lambda m, p: m.startswith("text/html") and "/Details.aspx" in p):
        page = z.blob(where).decode("utf-8", "replace")
        linked = {f for f in re.findall(r"([^/\"'<>=]+\.pdf)", page, re.I) if ARMY_MANUAL.search(f)}
        if not linked:
            continue
        text = to_text(parse(page.encode()))
        number, title = (re.search(rf"^Pub/Form {k} \| (.+)$", text, re.M) for k in ("Number", "Title"))
        for f in linked:
            names.setdefault(html.unescape(f.replace("%20", " ")).lower(), (f"{number[1] if number else ''}: {title[1].capitalize() if title else ''}".strip(": "), ""))
    return names


def survivor_subjects(z: Zim) -> dict:
    """PDF name -> (title, subject), from Survivor Library's subject pages."""
    from urllib.parse import unquote
    names = {}
    for where, path, title in pages_in_order(z, lambda m, p: m.startswith("text/html") and "/library-" in p):
        subject = re.sub(r"^Library-", "", title).replace("_", " ")
        page = z.blob(where).decode("utf-8", "replace")
        for name, link in re.findall(r"<td>([^<]{3,300})</td><td>[^<]*</td><td><a href=\"([^\"]+\.pdf)\"", page, re.I):
            names.setdefault(unquote(link.rsplit("/", 1)[-1]).lower(), (html.unescape(name).replace("_", " ").strip(), f"Survivor Library > {subject}"))
    return names


def pdfs(z: Zim, scans: list, unread: list):
    army = z.path.name.startswith("armypubs")
    survivor = z.path.name.startswith("survivorlibrary")
    names = army_titles(z) if army else survivor_subjects(z) if survivor else {}
    listing = (z.read("C/database.js") or b"").decode("utf-8", "replace")
    if listing:
        import ast
        for line in re.findall(r"^\s*(\{.*\})\s*,?\s*$", listing, re.M):
            try:
                row = ast.literal_eval(line)
            except (ValueError, SyntaxError):
                continue
            for f in row.get("fp", []):
                names[f] = (row.get("ti", ""), " - ".join(x for x in (row.get("dsc", ""), row.get("aut", "")) if x))
    for where, path, _ in pages_in_order(z, lambda m, p: m == "application/pdf"):
        base = path.rsplit("/", 1)[-1]
        if army:  # leave out forms, orders, awards and regulations
            base = base.replace("%20", " ").lower()
            if not ARMY_MANUAL.search(base):
                continue
        try:
            data = z.blob(where)
            rows, own, (pages, empty) = pdf_rows_safely(data)
        except Exception as e:
            scans.append(f"{path}: could not be read ({type(e).__name__}: {e})")
            continue
        title, section = names.get(base, ("", "")) if not survivor else names.get(base.replace("%20", " ").lower(), ("", ""))
        plain = re.sub(r"[_+]+|%20", " ", re.sub(r"\.pdf$", "", base.replace("File:", ""), flags=re.I))
        title = title or (own if len(own) > 8 and not re.search(r"\.\w{3,4}$|untitled|microsoft word", own, re.I) else plain)
        if " " not in title.strip():
            title = re.sub(r"[_\-.]+", " ", title).strip()
        section = re.sub(r"_+", " ", section)
        if empty > pages / 2:
            unread.append(hashlib.md5(data).hexdigest())
            scans.append(f"{path} ({title}): {empty} of {pages} pages are pictures without text")
        if (not rows or empty > 0.9 * pages) and (path.startswith("files/") or survivor):  # still findable by its title
            rows = [("whole file", 0, f"{title}. {section}. This book is scanned pictures with little or no searchable text; open it in Kiwix to read it.")] + rows
        if rows and english(" ".join(r[2] for r in rows[:6])):
            yield path, title, section, rows


# Project Gutenberg books that are indexed in full, by title. Old medical books are not: their advice can be dangerous.
PRACTICAL = re.compile(
    r"\b(farm(?!er's (boy|wife|daughter|son))|farming|agricultur|garden(?:ing|er's)|horticultur|orchard|fruit.grow|vegetables?|crops?|so"
    r"ils?|manures?|fertili[sz]|poultry|chickens?|dairy|cattle|sheep|swine|hogs?|goats?|horses? (?:shoe|care|doctor)|shoeing|veterinar|b"
    r"ee.?keep|bees\b|honey.?bee|cook(?:ery|ing|book| book)|recipes?|receipts|household|housekeep|domestic economy|preserving|canning|pi"
    r"ckling|bread|baking|butter|cheese|brewing|distill|carpent|joinery|woodwork|cabinet.?mak|furniture|mason(?:ry)?\b(?! lodge)|brick|c"
    r"oncrete|cement|plumb|blacksmith|forging|foundry|metal.?work|tinsmith|solder|weld|machin(?:ist|e shop|ery)|lathe|tools\b|mechanic|e"
    r"ngine(?!er's daughter)|steam|boiler|windmill|water.?wheel|pump|dynamo|electric|telegraph|telephone|wireless|radio|batter(?:y|ies) "
    r"(?:electric|stor)|photograph|print(?:ing|er's)|bookbind|paper.?mak|tann(?:ing|er)|leather|shoe.?mak|saddl|harness|weav|spinning|dy"
    r"e(?:ing|s)|knit|sew(?:ing)?\b|dressmak|tailor|lace.?mak|crochet|needlework|basket|pottery|glass.?(?:mak|blow)|soap|candle|rope|kno"
    r"ts|splic|camp(?:ing|craft)|woodcraft|trapp(?:ing|er's)|fishing|angling|boat.?build|canoe|navigation|seamanship|surveying|scout(?:i"
    r"ng|s? handbook)|shelters?|forestry|timber|lumber|botany|edible|mushrooms?|sanita|manual of|handbook|hand-book|how to make|home.?ma"
    r"de|workshop|mechanics|building construction|architect|road.?mak|bridge.?build|well.?(?:sinking|digging|boring)|mining|metallurg|as"
    r"say|gunsmith|clock|watch.?mak)", re.I)
NOT_PRACTICAL = re.compile(r"\b(novel|romance|poems?|poetry|tales?|stor(?:y|ies)|adventures?|comedy|mystery|boys of|boy (?:inventors|scouts?|allies)|girls of|ocean wireless boys|young engineers|Ruth Fielding|Tom Swift|Punch, or|Mirror of Literature|Notes and Queries|Encyclop|history of|memoirs?|reminiscen\w+|letters|sermon|gospel|masonic|literature|marriage|play in|judges|medicin\w*|medical|an.?esthe\w+|anæsth\w+|diseases?|surg\w+|nurs\w+|doctor|physician|hygiene|remed\w+)\b", re.I)


def gutenberg_titles(z: Zim, full: bool):
    """Every book by title, author and opening lines, and practical ones in full. The rest stays in the ZIM and is read from there on demand."""
    cover = re.compile(r"_cover\.\d+(\.html)?$|^cover|-cover")
    for where, path, title in pages_in_order(z, lambda m, p: m.startswith("text/html") and re.search(r"\.\d+(\.html)?$|/\d+$|^\d+$", p) and not cover.search(p)):
        doc = parse(z.blob(where))
        if doc is None:
            continue
        text = to_text(doc)
        if len(text) > 500 and english(text[1500:7500] or text):
            whole = full or bool(PRACTICAL.search(title) and not NOT_PRACTICAL.search(title))
            rows = [("", 0, c) for c in chunks(text if whole else text[:3000])]
            if not whole:
                rows[-1] = ("", 0, rows[-1][2] + "\n[The rest of this book is read from the library file.]")
            yield path, re.sub(r"\.\d+(\.html)?$", "", title).replace("_", " "), "full book", rows


def wikipedia_text(page: bytes, opening: bool = False) -> str:
    """The article itself, or only its introduction and the names of its sections."""
    start = page.find(b'id="mw-content-text"')
    if start < 0:
        return ""  # a page that only sends the reader on to another one
    start = page.rfind(b"<", 0, start)
    sections = page.find(b'<div class="mw-heading mw-heading2"', start) if opening else -1
    doc = parse(page[start:sections] if sections > 0 else page[start:])
    if doc is None:
        return ""
    if not opening:
        return to_text(doc)
    for box in doc.xpath('//table[contains(@class,"infobox") or contains(@class,"sidebar") or contains(@class,"box-")] | //sup[contains(@class,"reference")]'
                         ' | //div[contains(@class,"hatnote")] | //span[@id="coordinates"]'):
        box.drop_tree()
    text = to_text(doc)
    if len(text) > 2200:
        text = text[:2200].rsplit(" ", 1)[0]
    names = [html.unescape(re.sub(r"<[^>]+>", "", m.decode("utf-8", "replace"))).strip() for m in re.findall(rb"<h2[^>]*>(.*?)</h2>", page[sections:], re.S)] if sections > 0 else []
    names = [n for n in names if n and n not in ("References", "External links", "See also", "Notes", "Further reading", "Bibliography", "Sources", "Citations", "Footnotes")]
    return text + ("\nSections: " + ", ".join(names)[:400] if names and text else "")


_zim: Zim | None = None


def _wikipedia_part(path: str, numbers: list) -> list:
    global _zim
    if _zim is None:
        _zim = Zim(path)
    out = []
    for i in numbers:
        _, key, title, where = _zim.entry(i)
        text = wikipedia_text(_zim.blob(where), opening=True)
        if len(text) > 60 and not title.endswith("(disambiguation)") and not re.search(r"\b(may|can) (also )?refer to:?\n", text[:400]):
            out.append((key[2:], title, "", [("", 0, c) for c in chunks(text)]))
    return out


def wikipedia(z: Zim):
    """Seven million articles: every one by title, introduction and section names. The rest is read from the ZIM on demand."""
    places = []
    for i in range(z.count):
        mime, key, _, where = z.entry(i)
        if mime and key[0] == "C" and mime.startswith("text/html"):
            places.append(where[0] << 45 | where[1] << 25 | i)  # one number each, to save memory
    places.sort()
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 4) // 3)) as pool:
        waiting, at, done = [], 0, 0
        while waiting or at < len(places):
            while at < len(places) and len(waiting) < 24:
                waiting.append(pool.submit(_wikipedia_part, str(z.path), [p & 0x1FFFFFF for p in places[at:at + 2000]]))
                at += 2000
            yield from waiting.pop(0).result()
            done += 2000
            if done % 500_000 == 0:
                print(f"  Wikipedia: {done:,} of {len(places):,} pages", flush=True)


def extract(z: Zim, scans: list, unread: list, full_books: bool):
    name = z.path.name
    if name.startswith("wikipedia"):
        yield from wikipedia(z)
        return
    if "stackexchange" in name:
        yield from stack_exchange(z)
    elif "libretexts" in name:
        yield from libretexts(z)
    elif "gutenberg" in name:
        yield from gutenberg_titles(z, full_books)
    else:
        if not name.startswith(("zimgit", "usda", "armypubs")):  # their web pages are only a search form
            yield from web_pages(z)
        yield from pdfs(z, scans, unread)


# ---------------------------------------------------------------- building
def stamps(files: list[Path]) -> list:
    return [[p.name, p.stat().st_size, int(p.stat().st_mtime)] for p in files]


def pdf_groups(files: dict[str, Path]) -> dict[str, list[Path]]:
    """PDFs by book: the chapters of one book are indexed together."""
    groups: dict[str, list[Path]] = {}
    for name, p in files.items():
        if p.suffix.lower() == ".pdf":
            groups.setdefault(book_of(name) or slug(name), []).append(p)
    return groups


def pdf_book(files: list[Path], scans: list, unread: list):
    for p in files:
        data = p.read_bytes()
        rows, own, (pages, empty) = pdf_rows_safely(data)
        title = part_title(p.name) if len(files) > 1 else PDF_BOOKS[book_of(p.name)][1] if book_of(p.name) else own or p.stem
        if empty > pages / 2:
            unread.append(hashlib.md5(data).hexdigest())
            scans.append(f"{p.name}: {empty} of {pages} pages are pictures without text")
        if rows:
            yield p.name, title, "", rows


def build(path: str, full_books: bool, group: tuple = ()) -> dict:
    """Index one ZIM, or with `group` (short name, files) one book made of PDFs."""
    path = Path(path)
    began, name, scans, unread = time.time(), path.name, [], []
    stat = path.stat()
    book = group[0] if group else slug(name)
    out = BOOKS / f"{book}.db"
    temp = out.with_suffix(".building")
    info = {"file": name, "size": stat.st_size, "mtime": int(stat.st_mtime), "version": version(name), "book": book}
    topic, weight, about = known(name, book)
    z = db = None
    try:
        if group:
            files = [Path(p) for p in group[1]]
            info.update(files=stamps(files), names=[p.name for p in files])
            source = pdf_book(files, scans, unread)
            title, date = PDF_BOOKS[book][1] if book in PDF_BOOKS else path.stem, ""
        else:
            z = Zim(path)
            if not z.verify():
                raise Incomplete("checksum does not match: the file is damaged, download it again")
            source = extract(z, scans, unread, full_books)
            title, date = z.meta("Title") or path.stem, z.meta("Date")
            about = about or z.meta("Description")
        temp.unlink(missing_ok=True)
        db = sqlite3.connect(temp)
        db.executescript(SCHEMA)
        docs = passages = 0
        for where, heading, section, rows in source:
            rows = [r for r in rows if r[2].strip()]
            if not rows:
                continue
            docs += 1
            first = passages + 1
            for place, votes, text in rows:
                passages += 1
                db.execute("INSERT INTO passages VALUES(?,?,?,?,?)", (passages, docs, place, votes, text))
                db.execute("INSERT INTO fts(rowid,title,body) VALUES(?,?,?)", (passages, f"{heading} {section}", text))
            db.execute("INSERT INTO docs VALUES(?,?,?,?,?,?)", (docs, where, heading, section, first, passages))
        if not docs:
            raise RuntimeError("no readable English text was found in it")
        db.execute("INSERT INTO fts(fts) VALUES('optimize')")
        info.update(title=title, about=about, topic=topic, weight=weight, date=date, docs=docs, passages=passages,
                    scans=scans, unread=unread, full=full_books, seconds=round(time.time() - began))
        db.executemany("INSERT INTO meta VALUES(?,?)", [(k, json.dumps(v)) for k, v in info.items()])
        db.commit()
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("the new index failed its self-check")
        db.close()
        db = None
        for attempt in range(10):
            try:
                os.replace(temp, out)  # only now does it take the place of an older index
                break
            except PermissionError:  # an open assistant is using the old one
                time.sleep(2)
        else:
            os.replace(temp, out.with_suffix(".ready"))  # library_search.py puts it in place when it next starts
        return {"ok": True, **info}
    except Incomplete as e:
        return {"ok": False, "file": name, "why": str(e)}
    except Exception as e:
        return {"ok": False, "file": name, "why": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}
    finally:
        global _reader
        if _reader:
            _reader.shutdown(wait=False)
            _reader = None
        if db:
            db.close()
        if z:
            z.close()
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def book_info(db_path: Path) -> dict | None:
    try:
        db = sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True)
        try:
            return {k: json.loads(v) for k, v in db.execute("SELECT key,value FROM meta")}
        finally:
            db.close()
    except sqlite3.Error:
        return None


def ocr_since(key: str, index: Path) -> bool:
    done = HERE / "ocr" / f"{key}.json"
    return done.exists() and done.stat().st_size > 2 and done.stat().st_mtime > index.stat().st_mtime


def unfinished(p: Path) -> str:
    if any(Path(f"{p}{x}").exists() for x in (".aria2", ".part")):
        return "still downloading"
    if time.time() - p.stat().st_mtime < 60:
        return "changed in the last minute, so it may still be downloading"
    if p.suffix.lower() == ".zim":
        try:
            Zim(p).close()
        except Incomplete as e:
            return str(e)
        except (OSError, ValueError) as e:
            return f"cannot be opened: {e}"
    return ""


def refresh_ranking() -> None:
    """Carry a changed topic or trust level from KNOWN into indexes that are already built."""
    for p in BOOKS.glob("*.db"):
        have = book_info(p)
        if not have:
            continue
        topic, weight, about = known(have["file"], have["book"])
        if (have["topic"], have["weight"]) != (topic, weight):
            try:
                with sqlite3.connect(p, timeout=10) as db:
                    db.executemany("UPDATE meta SET value=? WHERE key=?", [(json.dumps(topic), "topic"), (json.dumps(weight), "weight")])
                db.close()
            except sqlite3.Error as e:
                print(f"Could not update {p.name}: {e}")


def write_catalogue(waiting: list, failed: list) -> None:
    books = sorted((b for b in (book_info(p) for p in BOOKS.glob("*.db")) if b), key=lambda b: (b["topic"], b["book"]))
    files = library_files((".zim", ".pdf"))
    files |= {p.name: p for p in LIBRARY.glob("CONTRADICTIONS*.md")}
    for b in books:
        b["present"] = b["file"] in files
        b["folder"] = files[b["file"]].parent.relative_to(LIBRARY).as_posix() if b["present"] else ""
    (HERE / "catalog.json").write_text(json.dumps({"updated": time.strftime("%Y-%m-%d %H:%M"), "books": books, "waiting": waiting,
                                                   "failed": failed}, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = ["# What is in the Survival Library", "", f"Updated {time.strftime('%Y-%m-%d %H:%M')}. Made by `update_index.py`; do not edit.",
             f"{len(books)} sources, {sum(b['docs'] for b in books):,} documents, {sum(b['passages'] for b in books):,} searchable passages.", ""]
    for topic in dict.fromkeys(b["topic"] for b in books):
        lines += [f"## {topic}", ""]
        lines += [f"- **{b['title']}** (`{b['book']}`): {b['about']}. {b['docs']:,} documents. {'File' if len(b.get('names', [])) < 2 else str(len(b['names'])) + ' files, beginning with'}: `{b['file']}`"
                  + (f" in `{b['folder']}`" if b["folder"] not in ("", ".") else "")
                  + ("" if b["present"] else " (library file is missing; the index still works)") for b in books if b["topic"] == topic]
        lines.append("")
    if waiting:
        lines += ["## Not searchable yet", ""] + [f"- `{n}`: {why}" for n, why in waiting] + [""]
    if failed:
        lines += ["## Problems", ""] + [f"- `{n}`: {why}" for n, why in failed] + [""]
    scans = [(b["title"], s) for b in books for s in b.get("scans", [])]
    if scans:
        lines += ["## Scanned files with little or no searchable text", "", "Open these in Kiwix.", ""] + [f"- {t}: {s}" for t, s in scans] + [""]
    (HERE / "CATALOG.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="")
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--full-books", action="store_true")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    a = ap.parse_args()
    BOOKS.mkdir(exist_ok=True)
    put_ready_in_place(BOOKS)
    build_contradictions.build_if_changed()
    for left in BOOKS.glob("*.building"):  # from a run that was cut off
        try:
            left.unlink()
        except OSError:
            pass
    todo, waiting, failed = [], [], []
    files = library_files((".zim", ".pdf", ".part"))
    groups = pdf_groups(files)
    for key, members in list(groups.items()):
        late = [(p.name, why) for p in members if (why := unfinished(p))]
        waiting += late
        have = book_info(BOOKS / f"{key}.db")
        same = have and have["version"] == BOOK_VERSION and have.get("files") == stamps(members)
        if same and any(ocr_since(k, BOOKS / f"{key}.db") for k in have.get("unread", [])):
            same = False
        if late or (same and not a.rebuild) or a.only.lower() not in f"{key} {' '.join(p.name for p in members)}".lower():
            del groups[key]
    for p in files.values():
        if p.suffix.lower() == ".pdf":
            continue
        if p.suffix.lower() == ".part":
            waiting.append((p.name.removesuffix(".part"), "still downloading"))
            continue
        why = unfinished(p)
        if why:
            waiting.append((p.name, why))
            continue
        have = book_info(BOOKS / f"{slug(p.name)}.db")
        stat = p.stat()
        same = have and have["version"] == version(p.name) and (have["file"], have["size"], have["mtime"]) == (p.name, stat.st_size, int(stat.st_mtime))
        if same and any(ocr_since(k, BOOKS / f"{slug(p.name)}.db") for k in have.get("unread", [])):
            same = False  # a scan in it has been read since
        newer = have and have["file"] != p.name and have["file"] in files and have["file"] > p.name
        if a.only.lower() in p.name.lower() and not newer and (a.rebuild or not same or (a.full_books and "gutenberg" in p.name and not have.get("full"))):
            todo.append(p)
    todo.sort(key=lambda p: -p.stat().st_size)  # longest first keeps all workers busy
    for n, why in waiting:
        print(f"Skipped  {n}: {why}", flush=True)
    work = [(p, ()) for p in todo] + [(members[0], (key, [str(p) for p in members])) for key, members in groups.items()]
    print(f"{len(work)} file(s) or PDF books to index.", flush=True)
    refresh_ranking()
    began = time.time()
    if work:
        def results():
            again = []  # if one file crashes its worker, the others are stopped with it: redo each of those alone
            with ProcessPoolExecutor(min(a.workers, len(work))) as pool:
                jobs = {pool.submit(build, str(p), a.full_books, group): (p, group) for p, group in work}
                for job in as_completed(jobs):
                    try:
                        yield job.result()
                    except BrokenProcessPool:
                        again.append(jobs[job])
                    except Exception as e:
                        yield {"ok": False, "file": jobs[job][0].name, "why": f"{type(e).__name__}: {e}"}
            for p, group in again:
                try:
                    with ProcessPoolExecutor(1) as alone:
                        yield alone.submit(build, str(p), a.full_books, group).result()
                except Exception as e:
                    yield {"ok": False, "file": p.name, "why": f"{type(e).__name__}: {e}"}

        for n, r in enumerate(results(), 1):
            if r["ok"]:
                print(f"[{n}/{len(work)}] {r['title'] if r.get('names') else r['file']}: {r['docs']:,} documents, {r['passages']:,} passages, {r['seconds']} s", flush=True)
            else:
                failed.append((r["file"], r["why"]))
                print(f"[{n}/{len(work)}] PROBLEM {r['file']}: {r['why']}\n{r.get('trace', '')}", flush=True)
            write_catalogue(waiting, failed)
    write_catalogue(waiting, failed)
    print(f"Finished in {(time.time() - began) / 60:.1f} minutes. {len(failed)} problem(s).", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
