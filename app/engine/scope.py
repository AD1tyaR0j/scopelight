"""Scope guard: compares a new client message with the agreed scope.

Both texts go through the same review engine, so every flagged change carries a quote
from the new message. New features and pages get an hours range from the estimator.
"""
from __future__ import annotations

import re
from datetime import date

from . import hinglish, pipeline
from .estimate import FEATURES, OTHER_FEATURE, PER_PAGE, _page_count, money, parse_date
from .models import Item, Override, Review, ScopeChange, ScopeResponse, Status
from .text import segment

# Phrases that usually introduce extra work, even when the feature itself is unknown to the lexicon.
CREEP = re.compile(
    r"\b(?:also|one more thing|another thing|just (?:add|quickly|a small)|quick(?:ly)? (?:add|change)|"
    r"small (?:change|addition|thing|tweak)|can you (?:also )?add|could you (?:also )?add|add (?:a|an|one|some)|"
    r"while you(?:'| a)re at it|on top of (?:that|this)|in addition|as well|extra|bonus|"
    r"aur ek|ek aur|bhi (?:add|chahiye|daal))\b", re.I)


def _feature_group(value: str) -> str:
    v = hinglish.romanize_voice(value) if hinglish.has_devanagari(value) else value
    return next((lbl for rx, lbl, _, _ in FEATURES if rx.search(v)), value.strip().lower())


def _feature_hours(value: str) -> tuple[float, float]:
    v = hinglish.romanize_voice(value) if hinglish.has_devanagari(value) else value
    return next(((lo, hi) for rx, _, lo, hi in FEATURES if rx.search(v)), OTHER_FEATURE)


def _page_names(items: list[Item]) -> set[str]:
    names = set()
    for it in items:
        v = hinglish.romanize_voice(it.value) if hinglish.has_devanagari(it.value) else it.value
        tail = v.split(":", 1)[-1]
        for part in re.split(r",|\band\b|/", tail):
            p = re.sub(r"\b(?:\d+|new|more|extra|separate|an?|one|pages?|screens?)\b", "", part, flags=re.I).strip(" .-").lower()
            if p and len(p) < 30:
                names.add(p)
    return names


def _span(it: Item) -> dict:
    if not it.evidence:
        return {}
    return {"quote": it.evidence.quote, "start": it.evidence.start, "end": it.evidence.end}


def _confirmed(r: Review, slot: str) -> Item | None:
    return next((i for i in r.items if i.slot == slot and i.status == Status.confirmed and not i.excluded), None)


def check(agreed_text: str, message: str, today: date | None = None,
          agreed_overrides: list[Override] | None = None) -> ScopeResponse:
    today = today or date.today()
    agreed = pipeline.review(agreed_text, overrides=agreed_overrides)
    new = pipeline.review(message)
    changes: list[ScopeChange] = []

    # features
    a_conf = {_feature_group(i.value) for i in agreed.items if i.slot == "features" and i.status == Status.confirmed and not i.excluded}
    a_maybe = {_feature_group(i.value) for i in agreed.items if i.slot == "features" and i.status != Status.confirmed and not i.excluded}
    a_out = {_feature_group(i.value) for i in agreed.items if i.slot == "features" and i.excluded}
    seen = set()
    for it in new.items:
        if it.slot != "features":
            continue
        g = _feature_group(it.value)
        if g in seen:
            continue
        seen.add(g)
        lo, hi = _feature_hours(it.value)
        if it.excluded:
            if g in a_conf:
                changes.append(ScopeChange(kind="removed", slot="features", label=g, value=it.value, **_span(it),
                                           note="Agreed before; the client now says it is not needed"))
            continue
        if g in a_conf:
            changes.append(ScopeChange(kind="in_scope", slot="features", label=g, value=it.value, **_span(it),
                                       note="Already in the agreed scope"))
        elif g in a_maybe:
            changes.append(ScopeChange(kind="confirm", slot="features", label=g, value=it.value, **_span(it),
                                       low_h=lo, high_h=hi, note="Was only a maybe; confirm whether it is now in scope"))
        else:
            note = "Was agreed as out of scope" if g in a_out else "Not in the agreed scope"
            if it.status != Status.confirmed:
                note += " (the client sounds unsure)"
            changes.append(ScopeChange(kind="new", slot="features", label=g, value=it.value, **_span(it),
                                       low_h=lo, high_h=hi, note=note))

    # pages
    a_pages_items = [i for i in agreed.items if i.slot == "pages" and not i.excluded]
    a_names, a_count = _page_names(a_pages_items), _page_count(a_pages_items) or 0
    for it in new.items:
        if it.slot != "pages" or it.excluded:
            continue
        names = _page_names([it]) - a_names
        more = re.search(r"\b(\d+|one|two|three|four|five)\s+(?:more|extra|additional)\s+(?:pages?|screens?)", it.value, re.I)
        if more:
            w = more.group(1).lower()
            n = int(w) if w.isdigit() else ["one", "two", "three", "four", "five"].index(w) + 1
        else:
            n = len(names)
            cnt = _page_count([it]) or 0
            if not names and a_count and cnt > a_count:
                n = cnt - a_count
        if n:
            label = ", ".join(sorted(names)).title() + (" page" if n == 1 else " pages") if names else f"{n} more page{'s' if n > 1 else ''}"
            changes.append(ScopeChange(kind="new", slot="pages", label=label, value=it.value, **_span(it),
                                       low_h=n * PER_PAGE[0], high_h=n * PER_PAGE[1], note="Not in the agreed page list"))

    # platform
    a_plat = {i.value.lower() for i in agreed.items if i.slot == "platform" and not i.excluded}
    for it in new.items:
        if it.slot == "platform" and not it.excluded and it.status == Status.confirmed and a_plat and it.value.lower() not in a_plat:
            changes.append(ScopeChange(kind="changed", slot="platform", label="Technology", value=it.value,
                                       before=", ".join(sorted(a_plat)), **_span(it), note="Switching technology can mean redoing work"))

    # single-valued fields
    for slot, label in (("deadline", "Deadline"), ("budget", "Budget"), ("revisions", "Revisions"), ("project_type", "Project type")):
        n_it, a_it = _confirmed(new, slot), _confirmed(agreed, slot)
        if not n_it and slot in ("deadline", "budget"):  # "can we launch by 1 March instead?" is still a change
            n_it = next((i for i in new.items if i.slot == slot and not i.excluded and
                         (parse_date(i.value, today) if slot == "deadline" else money(i.value))), None)
        if not n_it:
            continue
        if not a_it:
            changes.append(ScopeChange(kind="info", slot=slot, label=label, value=n_it.value, **_span(n_it),
                                       note="New information: this was not agreed before"))
            continue
        if n_it.value.strip().lower() == a_it.value.strip().lower():
            continue
        note = "Changed from the agreed value"
        if slot == "deadline":
            d1, d2 = parse_date(a_it.value, today), parse_date(n_it.value, today)
            if d1 and d2:
                if d1 == d2:
                    continue
                days = (d1 - d2).days
                note = f"Moved {abs(days)} days {'earlier: less time for the same work' if days > 0 else 'later'}"
        elif slot == "budget":
            m1, m2 = money(a_it.value), money(n_it.value)
            if m1 and m2:
                if m1[0] == m2[0]:
                    continue
                note = "Budget reduced: the agreed scope may no longer fit" if m2[0] < m1[0] else "Budget increased"
        changes.append(ScopeChange(kind="changed", slot=slot, label=label, value=n_it.value, before=a_it.value,
                                   **_span(n_it), note=note))

    # creep language that no extracted item explains
    covered = [(c.start, c.end) for c in changes if c.start is not None]
    for cl in segment(message):
        cl_norm = hinglish.romanize_voice(cl.text) if hinglish.has_devanagari(cl.text) else cl.text
        m = CREEP.search(cl_norm)
        if not m or any(s < cl.end and e > cl.start for s, e in covered):
            continue
        if not re.search(r"\b(?:add|need|want|make|build|include|chahiye|page|feature|section|option|button|integrat|popup|pop-up|"
                         r"would be (?:nice|great|good|cool)|nice to have|should (?:be able|have|show)|can we|could we)", cl_norm, re.I):
            continue
        q = cl.text.strip()
        start = cl.start + cl.text.index(q)
        changes.append(ScopeChange(kind="possible", slot="other", label="Possible extra request", value=q, quote=q,
                                   start=start, end=start + len(q), low_h=OTHER_FEATURE[0], high_h=OTHER_FEATURE[1],
                                   note=f"“{m.group(0)}” usually means extra work; check it against the agreed brief"))

    changes.sort(key=lambda c: (c.start if c.start is not None else 10**9))
    flagged = [c for c in changes if c.kind in ("new", "changed", "possible", "confirm")]
    extra_lo = sum(c.low_h for c in changes if c.kind in ("new", "possible", "confirm"))
    extra_hi = sum(c.high_h for c in changes if c.kind in ("new", "possible", "confirm"))
    verdict = "change_request" if flagged else "in_scope"
    if flagged:
        summary = f"{len(flagged)} change{'s' if len(flagged) != 1 else ''} to the agreed scope"
        if extra_hi:
            summary += f", about {extra_lo:g}–{extra_hi:g} extra hours"
    else:
        summary = "Everything in this message is within the agreed scope"
    return ScopeResponse(verdict=verdict, summary=summary, changes=changes, extra_low_h=extra_lo,
                         extra_high_h=extra_hi, message=_message(flagged))


def _message(flagged: list[ScopeChange]) -> str:
    if not flagged:
        return "Thanks! That's all within what we agreed, so I'll carry on as planned."
    lines = []
    for n, c in enumerate(flagged, 1):
        what = c.quote or c.value
        if c.kind == "changed":
            lines.append(f"{n}. {c.label}: changed from “{c.before}” to “{c.value}”")
        else:
            hrs = f" (about {c.low_h:g}–{c.high_h:g} hours)" if c.high_h else ""
            lines.append(f"{n}. {c.label if c.kind != 'possible' else 'Your request'}: “{what}”{hrs}")
    return ("Hi! Happy to help with this. A few of these points are outside what we agreed, "
            "so here is a quick change request:\n\n" + "\n".join(lines) +
            "\n\nIf you'd like to go ahead, I'll send an updated quote and timeline. "
            "Everything we already agreed stays as planned.")
