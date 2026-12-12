"""Text utilities: clause segmentation with offsets, and a tolerant quote locator."""
from __future__ import annotations

import re
from dataclasses import dataclass

_SMART = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "–": "-", "—": "-", "−": "-", " ": " ",
}


@dataclass(frozen=True)
class Clause:
    text: str
    start: int
    end: int


def _norm_char(c: str) -> str:
    return _SMART.get(c, c).lower()


def normalize_with_map(s: str) -> tuple[str, list[int]]:
    """Lowercase, map smart quotes/dashes, collapse whitespace.

    Returns the normalized string and, for each normalized char, its index in ``s``.
    """
    out: list[str] = []
    idx: list[int] = []
    prev_space = True  # strip leading whitespace
    for i, c in enumerate(s):
        if c.isspace():
            if not prev_space:
                out.append(" ")
                idx.append(i)
            prev_space = True
            continue
        out.append(_norm_char(c))
        idx.append(i)
        prev_space = False
    if out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def normalize(s: str) -> str:
    return normalize_with_map(s)[0]


def find_quote(original: str, quote: str, hint: int = 0) -> tuple[int, int] | None:
    """Locate ``quote`` in ``original`` (case/whitespace/smart-quote tolerant).

    Returns (start, end) offsets into ``original`` or None if the quote is not present.
    Prefers the first match at or after ``hint``.
    """
    norm, idx = normalize_with_map(original)
    full = normalize(quote).strip()
    # try the quote as given, then without wrapping quote marks an LLM may add
    for q in dict.fromkeys((full, full.strip(" \"'"))):
        if not q:
            continue
        pos = norm.find(q, max(0, _norm_pos(idx, hint)))
        if pos < 0:
            pos = norm.find(q)
        if pos >= 0:
            return idx[pos], idx[pos + len(q) - 1] + 1
    return None


def _norm_pos(idx: list[int], orig_pos: int) -> int:
    for n, o in enumerate(idx):
        if o >= orig_pos:
            return n
    return len(idx)


# Clause boundaries: sentence punctuation, newlines, semicolons, " but ".
_BOUNDARY = re.compile(
    r"(?:(?<!\brs)(?<!approx)(?<!e\.g)(?<!i\.e)(?<!\bno)(?<!\bvs)(?<!\bmr)(?<!\bms)(?<!\bdr)"
    r"[।.!?]+(?=\s|$)|[;\n\r]+|\s+but\s+)",
    re.I,
)
_BULLET = re.compile(r"^\s*(?:[-*•●>]+|\d{1,2}[.)])\s+")


def segment(text: str) -> list[Clause]:
    """Split text into clauses, keeping exact character offsets into ``text``."""
    clauses: list[Clause] = []
    pos = 0
    for m in _BOUNDARY.finditer(text):
        _add(text, pos, m.start(), clauses)
        pos = m.end()
    _add(text, pos, len(text), clauses)
    return clauses


def _add(text: str, a: int, b: int, out: list[Clause]) -> None:
    chunk = text[a:b]
    bm = _BULLET.match(chunk)
    if bm:
        a += bm.end()
        chunk = text[a:b]
    lead = len(chunk) - len(chunk.lstrip())
    chunk = chunk.strip().rstrip(",:")
    if not chunk:
        return
    a += lead
    out.append(Clause(chunk, a, a + len(chunk)))


# Sub-clauses scope hedges: "5 pages, maybe a blog" -> hedge applies to the blog only.
_SUB = re.compile(r",|\s+(?:and|or|plus|also)\s+|\s*\(\s*|\s*\)\s*", re.I)


def subclauses(clause: Clause) -> list[Clause]:
    parts: list[Clause] = []
    pos = 0
    t = clause.text
    for m in _SUB.finditer(t):
        _add_sub(t, pos, m.start(), clause.start, parts)
        pos = m.end()
    _add_sub(t, pos, len(t), clause.start, parts)
    return parts


def _add_sub(t: str, a: int, b: int, base: int, out: list[Clause]) -> None:
    chunk = t[a:b]
    lead = len(chunk) - len(chunk.lstrip())
    chunk = chunk.strip()
    if chunk:
        out.append(Clause(chunk, base + a + lead, base + a + lead + len(chunk)))
