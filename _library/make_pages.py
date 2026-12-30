"""Makes the two pages people open first: the guide, and the checked answers as a web page with links.
Run it again after editing guide.html or the contradictions file. Then print the guide to PDF from a browser."""
import html
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parent
GUIDE = LIBRARY / "00 START HERE - How to Use This Library.html"
TRUST = LIBRARY / "01 CHECKED ANSWERS - Which Book to Trust.html"


def inline(t: str) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<i>\1</i>", t)


def page(md: str) -> str:
    out, kind, contents = [], "", False

    def close():
        nonlocal kind
        if kind:
            out.append(f"</{kind}>")
            kind = ""
    for line in md.replace("\r\n", "\n").split("\n"):
        head, item = re.match(r"(#{1,4}) (.+)", line), re.match(r"(?:(-)|(\d+)\.) (.+)", line)
        if head:
            close()
            n, level = re.match(r"(\d+)\. ", head[2]), len(head[1])
            contents = head[2].strip() == "Contents"
            out.append(f"<h{level}{f' id=t{n[1]}' if n else ''}>{inline(head[2])}</h{level}>")
        elif item:
            want = "ul" if item[1] else "ol"
            if kind != want:
                close()
                kind = want
                out.append(f"<{want}>")
            text = inline(item[3])
            out.append(f'<li value={item[2]}><a href="#t{item[2]}">{text}</a></li>' if contents and item[2] else f"<li>{text}</li>")
        elif line.strip():
            close()
            out.append(f"<p>{inline(line)}</p>")
    close()
    return "\n".join(out)


def main() -> None:
    guide = (HERE / "guide.html").read_text(encoding="utf-8")
    style = re.search(r"<style>.*?</style>", guide, re.S)[0]
    md = next(LIBRARY.glob("CONTRADICTIONS*.md")).read_text(encoding="utf-8-sig")
    TRUST.write_text(f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                     f"<title>Checked answers: which book to trust</title>\n{style}</head><body>\n{page(md)}\n</body></html>\n", encoding="utf-8")
    shutil.copyfile(HERE / "guide.html", GUIDE)
    print("Made the guide and the checked answers page.")


if __name__ == "__main__":
    main()
