"""The Survival Library as tools for a local model. Read-only, and needs no internet.
The search itself is in the library folder (library_search.py), so it also works without any AI."""
from __future__ import annotations

import functools
import os
import sys
from pathlib import Path

LIBRARY = Path(os.environ.get("SURVIVAL_LIBRARY") or Path(__file__).resolve().parent.parent)
CODE = LIBRARY / "_library"
SHOWN = 5          # passages per search: about 1,800 tokens, so several searches fit in the 16K context
shown: dict[str, str] = {}  # ref -> the text itself, to check the numbers in an answer against
used: dict[str, str] = {}  # ref -> source, for everything shown to the model; the programs print these as sources


def engine():
    if not (CODE / "library_search.py").exists():
        raise RuntimeError(f"The Survival Library was not found at {LIBRARY}.")
    if str(CODE) not in sys.path:
        sys.path.append(str(CODE))
    import library_search
    return library_search


def _guard(fn):
    @functools.wraps(fn)
    def wrapped(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:
            return f"ERROR: {e}"
    return wrapped


def passages(words: str, n: int = SHOWN, widen: int = 0) -> list[dict]:
    """Search, and give the best `widen` results the passage that follows them, where the steps often carry on."""
    e = engine()
    found = e.search(words, n)
    for i, r in enumerate(found):
        if i < widen:
            r["text"] = e.following(r["ref"], r["text"], 2 if i < 2 else 1)
        used[r["ref"]], shown[r["ref"]] = e.describe(r), r["text"]
    return found


def as_text(found: list[dict]) -> str:
    e = engine()
    return "\n\n".join(f"[ref {r['ref']}] {e.describe(r)}\n{r['text']}" for r in found)


@_guard
def search_library(words: str) -> str:
    """Search the offline Survival Library: medicine, first aid, water, food, farming, animals, building, repair,
    energy, radio, science and more. Returns the best passages, each with a ref.

    Args:
        words: Three to six key words for one subject, for example "disinfect water bleach drops gallon".
    """
    found = passages(words)
    if not found:
        return "Nothing found. Try fewer or different words."
    note = "" if max(r["share"] for r in found) > 0.6 else "These only partly match. Try other words if they do not answer the question.\n\n"
    return note + as_text(found)


@_guard
def read_library(ref: str, part: int = 1) -> str:
    """Read more of the page or chapter around a passage that search_library found.

    Args:
        ref: The ref exactly as search_library showed it, for example "guide-water:120".
        part: Which part to read, starting at 1.
    """
    e = engine()
    r = e.read(ref, part)
    used[r["ref"]], shown[r["ref"]] = e.describe(r), shown.get(r["ref"], "") + "\n" + r["text"]
    more = f"\n[More: part {part + 1}]" if part < r["parts"] else ""
    return f"[ref {r['ref']}] {e.describe(r)}, part {part} of {r['parts']}\n{r['text']}{more}"


TOOLS = [search_library, read_library]
