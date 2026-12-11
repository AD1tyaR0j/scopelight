"""Quote verification and status re-check for untrusted (LLM) extractions.

The guarantee: every item that survives has a quote found in the request, a value found in
the request, and a status computed by code. The LLM may downgrade a status, never upgrade it.
"""
from __future__ import annotations

from typing import Any

from . import lexicon as L
from .models import Evidence, Item, Span, Status
from .rules import assess, is_question
from .text import Clause, find_quote, segment


def _enclosing_clause(text: str, start: int, end: int) -> Clause:
    for c in segment(text):
        if c.start <= start < c.end:
            # quote may run across clause boundaries; widen to cover it
            if end <= c.end:
                return c
            return Clause(text[c.start:end], c.start, end)
    return Clause(text[start:end], start, end)


def verify_llm_items(text: str, raw: list[Any]) -> tuple[list[Item], list[str]]:
    kept: list[Item] = []
    bad_slot = invented = injected = value_fixed = upgrades = 0
    for r in raw:
        if not isinstance(r, dict):
            bad_slot += 1
            continue
        slot = str(r.get("slot", "")).strip()
        quote = str(r.get("quote", "") or "")
        value = str(r.get("value", "") or "")
        claimed = str(r.get("status", "")).lower().strip()
        if slot not in L.SLOT_BY_KEY or claimed not in ("confirmed", "unclear"):
            bad_slot += 1
            continue
        loc = find_quote(text, quote)
        if not loc:
            invented += 1
            continue
        qs, qe = loc
        clause = _enclosing_clause(text, qs, qe)
        if L.INJECTION.search(clause.text):
            injected += 1
            continue
        vloc = find_quote(text[qs:qe], value) if value else None
        if vloc:
            vs, ve = qs + vloc[0], qs + vloc[1]
        else:
            value_fixed += 1
            vs, ve = qs, qe
        status, reason, excluded = assess(clause, vs, ve, slot, asked=is_question(text, clause))
        if claimed == "unclear" and status == Status.confirmed and not excluded:
            status = Status.unclear
            reason = str(r.get("reason") or "Flagged as unclear by AI assist")[:200]
        elif claimed == "confirmed" and status == Status.unclear:
            upgrades += 1  # LLM wanted confirmed; code says unclear: code wins
        kept.append(Item(
            slot=slot, slot_label=L.SLOT_BY_KEY[slot].label, value=text[vs:ve].strip(), status=status,
            evidence=Evidence(quote=text[qs:qe], start=qs, end=qe), value_span=Span(start=vs, end=ve),
            reason=reason, excluded=excluded, source="llm",
        ))
    warnings: list[str] = []
    if invented:
        warnings.append(f"AI assist returned {invented} quote(s) not found in the request; discarded")
    if injected:
        warnings.append(f"AI assist cited {injected} instruction-like sentence(s); discarded")
    if bad_slot:
        warnings.append(f"AI assist returned {bad_slot} malformed item(s); discarded")
    if value_fixed:
        warnings.append(f"AI assist paraphrased {value_fixed} value(s); replaced with the client's exact words")
    if upgrades:
        warnings.append(f"AI assist marked {upgrades} hedged/vague item(s) as confirmed; kept as unclear")
    return kept, warnings


def merge(rules_items: list[Item], llm_items: list[Item]) -> tuple[list[Item], int]:
    """Rules win on overlap (deterministic). Returns merged items and how many LLM items were added."""
    out = list(rules_items)
    added = 0
    for li in llm_items:
        dup = False
        for ri in out:
            if ri.slot != li.slot:
                continue
            if ri.value.lower() == li.value.lower():
                dup = True
                break
            a, b = ri.value_span, li.value_span
            if a and b and a.start < b.end and b.start < a.end:
                dup = True
                break
        if not dup:
            out.append(li)
            added += 1
    return out, added


def grounding(text: str, items: list[Item]) -> dict[str, float | int]:
    """Re-check every Confirmed/Unclear item against the original text (should always be 100%)."""
    checked = ok = 0
    for it in items:
        if it.status == Status.missing or it.source == "manual":
            continue
        checked += 1
        ev = it.evidence
        if ev and text[ev.start:ev.end] == ev.quote and find_quote(text, it.value) is not None:
            ok += 1
    return {"checked": checked, "grounded": ok, "rate": (ok / checked) if checked else 1.0}
