"""Deterministic rules extractor: the always-on baseline (no network, same output every time)."""
from __future__ import annotations

import re

from . import hinglish, lexicon as L
from .models import Evidence, Item, Span, Status, VagueTerm
from .text import Clause, segment, subclauses

NEG_SLOTS = {"features", "platform"}
# vague groups that also create an Unclear item in their slot
VAGUE_ITEM_SLOTS = {"design", "deadline", "budget", "pages"}
_DESIGN_WHYS = {g.why for g in L.VAGUE if g.slot == "design"}


# --------------------------------------------------------------------------- status
def _scope(clause: Clause, start: int, end: int) -> tuple[str, int]:
    """Text of the sub-clauses that overlap [start, end), plus a trailing pure-hedge sub-clause.

    Returns (scope_text, scope_start_offset).
    """
    subs = subclauses(clause)
    hit = [i for i, s in enumerate(subs) if s.start < end and s.end > start]
    if not hit:
        return clause.text, clause.start
    lo, hi = hit[0], hit[-1]
    # "a blog, if possible" / "a blog (ideally)": attach a following sub-clause that is only a hedge
    if hi + 1 < len(subs) and _is_pure_hedge(subs[hi + 1].text) and (
            hi + 2 == len(subs) or _TRAILING_ONLY.match(subs[hi + 1].text)):
        hi += 1
    # "maybe, a blog": attach a preceding sub-clause that is only a hedge
    if lo - 1 >= 0 and _is_pure_hedge(subs[lo - 1].text):
        lo -= 1
    a, b = subs[lo].start, subs[hi].end
    return clause.text[a - clause.start:b - clause.start], a


_TRAILING_ONLY = re.compile(
    r"^\s*(?:if possible|would be nice|nice to have|or so|or something|if budget allows)\b", re.I)


def _is_pure_hedge(t: str) -> bool:
    if not L.TRAILING_HEDGES.match(t):
        return False
    rest = L.HEDGES.sub("", t)
    rest = re.sub(r"\b(?:too|also|as well|though|please|later|for now)\b", "", rest, flags=re.I)
    return not re.search(r"\w", rest)


def assess(clause: Clause, start: int, end: int, slot: str, asked: bool = False) -> tuple[Status, str, bool]:
    """Decide Confirmed/Unclear (and exclusion) for a value span inside a clause.

    Shared by the rules extractor and the LLM verifier, so the LLM can never upgrade a status.
    """
    if hinglish.has_devanagari(clause.text):
        latin, spans = hinglish.to_latin_with_map(clause.text)
        rel_a, rel_b = start - clause.start, end - clause.start
        hits = [j for j, (a, b) in enumerate(spans) if a < rel_b and b > rel_a]
        l_start = hits[0] if hits else 0
        l_end = (hits[-1] + 1) if hits else len(latin)
        return _assess_raw(Clause(latin, 0, len(latin)), l_start, l_end, slot, asked=asked)
    return _assess_raw(clause, start, end, slot, asked=asked)


def _assess_raw(clause: Clause, start: int, end: int, slot: str, asked: bool = False) -> tuple[Status, str, bool]:
    scope, s0 = _scope(clause, start, end)
    hedge = L.HEDGES.search(scope)
    if hedge:
        return Status.unclear, f'Hedged: "{hedge.group(0)}"', False

    value = clause.text[start - clause.start:end - clause.start]
    if asked and slot not in {"features", "project_type"}:
        return Status.unclear, "Asked as a question, not stated", False
    if slot == "deadline":
        if L.REL_DATE.search(value):
            return Status.unclear, "Relative date: needs a calendar date", False
        if not L.ABS_DATE.search(value):
            return Status.unclear, "Timing with no calendar date", False
    for g in L.VAGUE:
        if g.slot == slot and g.slot in VAGUE_ITEM_SLOTS and g.pattern.search(value):
            return Status.unclear, f"{g.why}", False

    if slot in NEG_SLOTS:
        before = scope[: max(0, start - s0)]
        after = scope[end - s0:]
        neg = None
        for m in L.NEGATION_BEFORE.finditer(before):
            gap = before[m.end():]
            if len(gap.split()) <= 3 and not re.search(r"\bforget\b", gap, re.I):
                neg = m
        if neg or L.NEGATION_AFTER.match(after.lstrip(" ,:-")):
            return Status.confirmed, "Explicit exclusion: out of scope", True
    return Status.confirmed, "Stated explicitly", False


# --------------------------------------------------------------------------- extraction
class _Builder:
    def __init__(self, text: str):
        self.text = text
        self.items: list[Item] = []
        self._seen: set[tuple] = set()

    def add(self, slot: str, clause: Clause, start: int, end: int, *,
            status: Status | None = None, reason: str | None = None, value: str | None = None) -> None:
        val = (value if value is not None else self.text[start:end]).strip(" ,:;-")
        if not val:
            return
        st, rs, excl = assess(clause, start, end, slot, asked=is_question(self.text, clause))
        if status is not None and not (st == Status.unclear and status == Status.confirmed):
            # caller may only downgrade, never upgrade a hedged value
            st, rs = status, reason or rs
        key = (slot, val.lower(), st, excl, start if slot not in ("features", "project_type", "platform") else None)
        if key in self._seen:
            return
        self._seen.add(key)
        self.items.append(Item(
            slot=slot, slot_label=L.SLOT_BY_KEY[slot].label, value=val, status=st,
            evidence=Evidence(quote=clause.text, start=clause.start, end=clause.end),
            value_span=Span(start=start, end=end), reason=rs, excluded=excl, source="rules",
        ))


def is_question(text: str, clause: Clause) -> bool:
    return text[clause.end:clause.end + 3].lstrip(" ").startswith("?")


def _spans(pattern: re.Pattern[str], clause: Clause):
    for m in pattern.finditer(clause.text):
        yield clause.start + m.start(), clause.start + m.end(), m


def _overlaps(a: int, b: int, taken: list[tuple[int, int]]) -> bool:
    return any(a < y and b > x for x, y in taken)


def _cut_at_hedge(text: str, a: int, b: int) -> int:
    h = L.HEDGES.search(text, a, b)
    seg = text[a:h.start() if h else b]
    while True:
        trimmed = re.sub(r"(?:[\s,;:\-(&]+|\s+(?:and|or|plus))$", "", seg, flags=re.I)
        if trimmed == seg:
            return a + len(seg)
        seg = trimmed


def extract(text: str) -> tuple[list[Item], list[VagueTerm], list[str]]:
    """Run the rules engine. Returns (items, vague_terms, warnings)."""
    if hinglish.has_devanagari(text):
        latin, spans = hinglish.to_latin_with_map(text)
        items, vague, warnings = _extract_raw(latin)
        return _remap_items(text, items, spans), _remap_vague(text, vague, spans), warnings
    return _extract_raw(text)


def _remap_items(orig: str, items: list[Item], spans: list[tuple[int, int]]) -> list[Item]:
    if not spans:
        return items
    n = len(spans)
    out: list[Item] = []
    for it in items:
        ev = it.evidence
        vs = it.value_span
        ca = spans[min(max(0, ev.start), n - 1)][0] if ev else 0
        ce = spans[min(max(0, ev.end - 1), n - 1)][1] if ev and ev.end > 0 else ca
        va = spans[min(max(0, vs.start), n - 1)][0] if vs else ca
        ve = spans[min(max(0, vs.end - 1), n - 1)][1] if vs and vs.end > 0 else va
        val = orig[va:ve].strip(" ,:;-।") or it.value
        out.append(it.model_copy(update={
            "value": val,
            "evidence": Evidence(quote=orig[ca:ce], start=ca, end=ce),
            "value_span": Span(start=va, end=ve),
        }))
    return out


def _remap_vague(orig: str, vague: list[VagueTerm], spans: list[tuple[int, int]]) -> list[VagueTerm]:
    if not spans:
        return vague
    n = len(spans)
    return [
        v.model_copy(update={
            "term": orig[spans[min(max(0, v.start), n - 1)][0]:spans[min(max(0, v.end - 1), n - 1)][1]],
            "start": spans[min(max(0, v.start), n - 1)][0],
            "end": spans[min(max(0, v.end - 1), n - 1)][1],
        })
        for v in vague
    ]


def _extract_raw(text: str) -> tuple[list[Item], list[VagueTerm], list[str]]:
    b = _Builder(text)
    warnings: list[str] = []
    quarantined = 0
    vague = find_vague(text)

    for c in segment(text):
        if L.INJECTION.search(c.text):
            quarantined += 1
            continue
        _project_type(b, c)
        _pages(b, c)
        _features(b, c)
        _approval(b, c)
        _deadline(b, c)
        _content(b, c)
        _budget(b, c)
        _platform(b, c)
        _design(b, c)
        _hosting(b, c)
        _revisions(b, c)
        for v in vague:
            if v.slot == "deadline" and L.REPLY_URGENCY.search(b.text[c.start:v.start]):
                continue  # "get back asap" is about the reply, not the project
            if v.slot in VAGUE_ITEM_SLOTS and c.start <= v.start < c.end and v.slot != "design":
                b.add(v.slot, c, v.start, v.end, status=Status.unclear, reason=v.why)
            elif v.slot == "design" and v.why in _DESIGN_WHYS and c.start <= v.start < c.end:
                b.add("design", c, v.start, v.end, status=Status.unclear, reason=v.why)

    if quarantined:
        warnings.append(
            f"Ignored {quarantined} instruction-like sentence(s) in the request; request text is treated as data only")
    return b.items, vague, warnings


def find_vague(text: str) -> list[VagueTerm]:
    found: list[tuple[int, int, L.VagueGroup]] = []
    for g in L.VAGUE:
        for m in g.pattern.finditer(text):
            found.append((m.start(), m.end(), g))
    found.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    out: list[VagueTerm] = []
    taken: list[tuple[int, int]] = []
    for a, e, g in found:
        if _overlaps(a, e, taken):
            continue
        taken.append((a, e))
        out.append(VagueTerm(term=text[a:e], start=a, end=e, slot=g.slot, why=g.why, suggestion=g.suggestion))
    return out


def _project_type(b: _Builder, c: Clause) -> None:
    hits = list(_spans(L.PROJECT_TYPE, c))
    kinds = {m.group(0).lower() for _, _, m in hits}
    # two different kinds offered as alternatives ("a website or maybe an app"): the client hasn't decided
    undecided = len(kinds) > 1 and any(
        L.ALTERNATIVES.search(b.text[hits[i][1]:hits[i + 1][0]]) for i in range(len(hits) - 1))
    for a, e, _ in hits:
        if undecided:
            b.add("project_type", c, a, e, status=Status.unclear, reason="Undecided between options")
        else:
            b.add("project_type", c, a, e)


def _pages(b: _Builder, c: Clause) -> None:
    taken: list[tuple[int, int]] = []
    t = b.text
    for pat in (L.PAGE_COUNT, L.PAGES_LIST):
        for a, e, _ in _spans(pat, c):
            if _overlaps(a, e, taken):
                continue
            end = e
            rest = t[e:c.end]
            if pat is L.PAGES_LIST or re.match(r"\s*(?:[:(\-–]|including|incl\.?|like|such as)", rest, re.I):
                end = _cut_at_hedge(t, e, c.end)
                if t[a:end].count("(") > t[a:end].count(")"):
                    close = t.find(")", end, c.end)
                    end = close + 1 if close != -1 and not L.HEDGES.search(t, end, close) else end
            if pat is L.PAGES_LIST and end - e < 3:
                continue
            taken.append((a, end))
            b.add("pages", c, a, end)
    for pat in (L.NAMED_PAGE, L.HOMEPAGE):
        for a, e, m in _spans(pat, c):
            lead = len(m.group(0)) - len(m.group(0).lstrip())
            if not _overlaps(a + lead, e, taken):
                taken.append((a + lead, e))
                b.add("pages", c, a + lead, e)


def _features(b: _Builder, c: Clause) -> None:
    talk = [(c.start + m.start(), c.start + m.end()) for m in L.NOT_A_FEATURE.finditer(c.text)]
    for a, e, _ in _spans(L.FEATURES, c):
        if not _overlaps(a, e, talk):
            b.add("features", c, a, e)


def _approval(b: _Builder, c: Clause) -> None:
    if L.APPROVAL.search(c.text):
        b.add("approval", c, c.start, c.end)


def _deadline(b: _Builder, c: Clause) -> None:
    taken: list[tuple[int, int]] = []
    for pat in (L.ABS_DATE, L.REL_DATE):
        for a, e, _ in _spans(pat, c):
            if not _overlaps(a, e, taken):
                taken.append((a, e))
                b.add("deadline", c, a, e)
    if not taken:
        has_vague_time = any(g.slot == "deadline" and g.pattern.search(c.text) for g in L.VAGUE)
        m = L.TIMING_WORDS.search(c.text)
        if m and not has_vague_time and not L.ASKS_FREELANCER.search(c.text) and not L.DISCUSS.search(c.text):
            b.add("deadline", c, c.start + m.start(), c.start + m.end(),
                  status=Status.unclear, reason="Timing mentioned without a calendar date")


def _content(b: _Builder, c: Clause) -> None:
    if not L.CONTENT_NOUN.search(c.text):
        return
    if L.CONTENT_OWNER.search(c.text):
        b.add("content", c, c.start, c.end)
    else:
        m = L.CONTENT_NOUN.search(c.text)
        b.add("content", c, c.start + m.start(), c.start + m.end(), status=Status.unclear,
              reason="Content mentioned, but who provides it is not stated")


def _budget(b: _Builder, c: Clause) -> None:
    found = False
    for a, e, _ in _spans(L.MONEY, c):
        found = True
        b.add("budget", c, a, e)
    bw = L.BUDGET_WORD.search(c.text)
    if not found and bw:
        m = L.BARE_AMOUNT.search(c.text, bw.end())
        if m and re.search(r"\d{3,}|\dk\b|lakh|thousand|hazar|hazaar|hajar", m.group(0), re.I):
            b.add("budget", c, c.start + m.start(), c.start + m.end())
            return
        if not any(g.slot == "budget" and g.pattern.search(c.text) for g in L.VAGUE) and not L.DISCUSS.search(c.text):
            b.add("budget", c, c.start + bw.start(), c.start + bw.end(), status=Status.unclear,
                  reason="Budget mentioned without an amount")


def _platform(b: _Builder, c: Clause) -> None:
    undecided = bool(L.UNDECIDED_TECH.search(c.text))
    for a, e, _ in _spans(L.PLATFORMS, c):
        if undecided:
            b.add("platform", c, a, e, status=Status.unclear, reason="Client hasn't chosen the technology")
        else:
            b.add("platform", c, a, e)


def _design(b: _Builder, c: Clause) -> None:
    hostingish = bool(L.HOSTING.search(c.text))
    got = False
    for a, e, m in _spans(L.DESIGN_CONCRETE, c):
        tok = m.group(0)
        if re.fullmatch(r"[\w-]+\.(?:com|in|io|co|org|net|app|dev)", tok, re.I):
            if hostingish or L.OWNED_DOMAIN.search(c.text) or b.text[max(0, a - 1):a] == "@":
                continue
        got = True
        b.add("design", c, a, e)
    if not got and L.DESIGN_WORDS.search(c.text):
        has_style = any(g.slot == "design" and g.pattern.search(c.text) for g in L.VAGUE)
        if not has_style:
            m = L.DESIGN_WORDS.search(c.text)
            b.add("design", c, c.start + m.start(), c.start + m.end(), status=Status.unclear,
                  reason="Design mentioned without references")


def _hosting(b: _Builder, c: Clause) -> None:
    m = L.HOSTING.search(c.text)
    if not m:
        if L.OWNED_DOMAIN.search(c.text):
            b.add("hosting", c, c.start, c.end)
        return
    if L.HOSTING_CONCRETE.search(c.text):
        b.add("hosting", c, c.start, c.end)
    else:
        b.add("hosting", c, c.start + m.start(), c.start + m.end(), status=Status.unclear,
              reason="Hosting/domain mentioned, but ownership is not stated")


def _revisions(b: _Builder, c: Clause) -> None:
    got = False
    for a, e, _ in _spans(L.REVISIONS_NUM, c):
        got = True
        b.add("revisions", c, a, e)
    if not got:
        m = L.REVISIONS_WORD.search(c.text)
        if m:
            b.add("revisions", c, c.start + m.start(), c.start + m.end(), status=Status.unclear,
                  reason="Revisions mentioned without a number")
