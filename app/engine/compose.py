"""Template brief, checklist and prioritised questions. Built only from verified items."""
from __future__ import annotations

from collections import defaultdict

from . import lexicon as L
from .models import ChecklistItem, Item, Question, SlotSummary, Status
from .rules import _scope
from .text import Clause

MAX_QUESTIONS = 7
TBC = "To be confirmed"


def by_slot(items: list[Item]) -> dict[str, list[Item]]:
    d: dict[str, list[Item]] = defaultdict(list)
    for it in items:
        d[it.slot].append(it)
    return d


def slot_status(its: list[Item]) -> Status:
    if any(i.status == Status.confirmed for i in its):
        return Status.confirmed
    if its:
        return Status.unclear
    return Status.missing


def summaries(items: list[Item]) -> list[SlotSummary]:
    g = by_slot(items)
    return [SlotSummary(slot=s.key, label=s.label, status=slot_status(g[s.key]), priority=s.priority)
            for s in L.SLOTS]


def short_quote(text: str, it: Item) -> str:
    """The client's words to quote back: the hedged sub-clause, or the vague value itself."""
    if it.reason.startswith("Hedged") and it.evidence and it.value_span:
        ev = it.evidence
        c = Clause(text[ev.start:ev.end], ev.start, ev.end)
        scope, _ = _scope(c, it.value_span.start, it.value_span.end)
        if len(scope) <= 90:
            return scope
    return it.value


def _join(vals: list[str]) -> str:
    seen: list[str] = []
    for v in vals:
        if v.lower() not in (s.lower() for s in seen):
            seen.append(v)
    return "; ".join(seen)


def brief_markdown(text: str, items: list[Item]) -> str:
    g = by_slot(items)
    lines = [
        "# Project brief (draft)",
        "",
        "> Filled fields use only the client's own words. Everything else is **To be confirmed**.",
        "",
    ]
    for s in L.SLOTS:
        its = g[s.key]
        conf_items = [i for i in its if i.status == Status.confirmed and not i.excluded]
        conf = [f"{i.value} (confirmed by you)" if i.source == "manual" else i.value for i in conf_items]
        unclear = [i for i in its if i.status == Status.unclear]
        if conf:
            val = _join(conf)
            if unclear and s.key in ("features", "pages"):
                val += f" (to confirm: {_join([short_quote(text, u) for u in unclear])})"
        elif unclear:
            val = f'{TBC} (client said "{short_quote(text, unclear[0])}")'
        elif any(i.excluded for i in its):
            val = "None requested"
        else:
            val = TBC
        lines.append(f"- **{s.label}:** {val}")
    excl = [f"{i.value} (excluded by you)" if i.source == "manual" else i.value for i in items if i.excluded]
    if excl:
        lines += ["", "## Out of scope (client said)", *[f"- {v}" for v in dict.fromkeys(excl)]]
    return "\n".join(lines) + "\n"


def checklist(text: str, items: list[Item]) -> list[ChecklistItem]:
    out: list[ChecklistItem] = []
    g = by_slot(items)
    for key in ("pages", "features"):
        for i in g[key]:
            if i.status == Status.confirmed and not i.excluded:
                out.append(ChecklistItem(text=f"Build: {i.value}", kind="deliverable"))
    for i in items:
        if i.excluded:
            out.append(ChecklistItem(text=f"Out of scope: {i.value}", kind="exclusion"))
    for s in L.SLOTS:
        its = g[s.key]
        st = slot_status(its)
        if st == Status.missing:
            out.append(ChecklistItem(text=f"Confirm: {s.label} (not mentioned)", kind="confirm"))
        elif st == Status.unclear:
            out.append(ChecklistItem(
                text=f'Confirm: {s.label} (client said "{short_quote(text, its[0])}")', kind="confirm"))
        elif s.key in ("features", "pages"):
            for u in (i for i in its if i.status == Status.unclear):
                out.append(ChecklistItem(text=f'Confirm: {u.value} (client said "{short_quote(text, u)}")',
                                         kind="confirm"))
    # de-duplicate while keeping order
    seen: set[str] = set()
    return [c for c in out if not (c.text.lower() in seen or seen.add(c.text.lower()))]


def questions(text: str, items: list[Item]) -> list[Question]:
    g = by_slot(items)
    cands: list[tuple[int, int, int, Question]] = []
    for order, s in enumerate(L.SLOTS):
        its = g[s.key]
        st = slot_status(its)
        unclear = [i for i in its if i.status == Status.unclear]
        if st == Status.missing:
            cands.append((s.priority, 1, order, Question(slot=s.key, text=s.question, reason="Missing",
                                                         priority=s.priority)))
        elif st == Status.unclear or (s.key in ("features", "pages") and unclear):
            quotes = list(dict.fromkeys(short_quote(text, u) for u in unclear))
            q = s.unclear_question.format(quote='" and "'.join(quotes[:2]))
            if s.key == "features" and len(quotes) > 1:
                q = q.replace("Do you need this", "Do you need these")
            cands.append((s.priority, 0, order, Question(slot=s.key, text=q, reason=f"Unclear: {unclear[0].reason}",
                                                         priority=s.priority)))
    cands.sort(key=lambda x: x[:3])
    return [c[3] for c in cands[:MAX_QUESTIONS]]


def counts(slots: list[SlotSummary], items: list[Item]) -> dict[str, int]:
    c = {"confirmed": 0, "unclear": 0, "missing": 0}
    for s in slots:
        c[s.status.value] += 1
    c["items"] = len(items)
    c["excluded"] = sum(1 for i in items if i.excluded)
    return c
