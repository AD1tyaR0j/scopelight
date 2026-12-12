"""Uncertainty-aware estimate: turns a review into an hours and price range.

Every line is either backed by a quote from the request or marked as an assumption.
Unclear and missing fields widen the range instead of being guessed, so a vague
request produces a wide, honest range and a clear one produces a narrow range.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from . import hinglish
from .lexicon import PAGE_COUNT
from .models import EstimateLine, EstimateResponse, Item, Review, Status


def _norm(text: str) -> str:
    return hinglish.romanize_voice(text) if hinglish.has_devanagari(text) else text

# Base effort for setup, layout system and deployment, by kind of project (hours, low-high).
BASE = [
    (re.compile(r"landing page", re.I), "Landing page", (6, 10)),
    (re.compile(r"mobile app|android|ios|iphone", re.I), "Mobile app", (60, 110)),
    (re.compile(r"web ?app|web application|saas|dashboard|admin panel|crm|portal", re.I), "Web app", (40, 80)),
    (re.compile(r"store|shop|commerce|shopify", re.I), "Online store", (24, 40)),
    (re.compile(r"chatbot|extension", re.I), "Bot or extension", (16, 30)),
    (re.compile(r"portfolio", re.I), "Portfolio site", (8, 14)),
    (re.compile(r"site|website|web site|pwa", re.I), "Website", (10, 16)),
    (re.compile(r"app|application", re.I), "App", (40, 90)),
]
DEFAULT_BASE = ("Project setup (type not confirmed)", (10, 40))
PER_PAGE = (2.0, 4.0)
ASSUMED_PAGES = (3, 8)  # used when the page list is unclear or missing

# Feature groups: (pattern, label, low, high). First match wins; same group is counted once.
FEATURES = [
    (r"payment|razorpay|stripe|paypal|upi|checkout|cart|cash on delivery|\bcod\b|coupon|invoice", "Payments and checkout", 10, 18),
    (r"booking|appointment|reservation|calendar|schedule", "Booking and calendar", 10, 20),
    (r"log ?in|sign ?up|sign-up|account|registration|authentication|otp|membership|subscription", "User accounts and login", 8, 16),
    (r"admin|cms|dashboard|inventory", "Admin panel or CMS", 12, 24),
    (r"multilingual|multi-language|translation", "Multiple languages", 8, 16),
    (r"chat|chatbot|whatsapp", "Chat or WhatsApp", 2, 8),
    (r"order tracking|delivery tracking|notification", "Tracking and notifications", 8, 14),
    (r"search|filter|wishlist", "Search and filters", 4, 10),
    (r"blog|news", "Blog", 4, 8),
    (r"form|enquiry|inquiry|lead", "Contact or enquiry form", 2, 4),
    (r"map", "Google Maps", 1, 2),
    (r"gallery|portfolio grid|video|instagram", "Gallery and media", 2, 5),
    (r"review|rating|testimonial", "Reviews and testimonials", 2, 5),
    (r"newsletter|email signup", "Newsletter signup", 2, 4),
    (r"seo|analytics", "SEO and analytics", 3, 6),
    (r"upload", "File upload", 3, 6),
    (r"responsive|mobile.friendly|dark mode", "Responsive polish", 2, 6),
]
FEATURES = [(re.compile(p, re.I), lbl, lo, hi) for p, lbl, lo, hi in FEATURES]
OTHER_FEATURE = (3, 8)

PLATFORM_FACTOR = [
    (re.compile(r"shopify|wix|squarespace|webflow", re.I), 0.85, "builder platform saves custom work"),
    (re.compile(r"wordpress|woocommerce", re.I), 0.9, "themes and plugins save some work"),
    (re.compile(r"flutter|react native", re.I), 0.9, "one codebase for both phones"),
]
PER_REVISION = (2.0, 4.0)
ASSUMED_REVISIONS = 2

# How much each unconfirmed field widens the high end of the range.
RISK = {
    "features": (0.25, "Feature list is not final"),
    "pages": (0.15, "Page list is not final"),
    "design": (0.15, "No design reference yet"),
    "content": (0.10, "Who writes the content is not agreed"),
    "platform": (0.10, "Technology is not chosen"),
    "project_type": (0.20, "Kind of project is not certain"),
    "hosting": (0.05, "Domain and hosting are not settled"),
    "approval": (0.05, "Sign-off person is not named"),
}

CURRENCIES = [
    (re.compile(r"₹|\brs\.?|\binr\b|rupee|rupaye|rupay|rupye", re.I), "INR"),
    (re.compile(r"\$|\busd\b|dollar", re.I), "USD"),
    (re.compile(r"€|\beur\b|euro", re.I), "EUR"),
    (re.compile(r"£|\bgbp\b|pound", re.I), "GBP"),
]
SYMBOL = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}
NUMBER = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lacs?|thousand|haza?r|hazaar|hajar|crores?|cr|l)?\b", re.I)
WORDNUM = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
WORDNUM |= {"fifteen": 15, "twenty": 20}


def money(text: str) -> tuple[float, str | None] | None:
    """Parse an amount like 'Rs. 40,000', '$1.5k' or '2 lakh'. Ranges take the upper value."""
    text = _norm(text)
    vals = []
    for m in NUMBER.finditer(text):
        v = float(m.group(1).replace(",", ""))
        unit = (m.group(2) or "").lower()
        if unit in ("k", "thousand", "hazar", "hazaar", "hajar", "hazr"):
            v *= 1_000
        elif unit.startswith(("lakh", "lac")) or unit == "l":
            v *= 100_000
        elif unit in ("cr", "crore", "crores"):
            v *= 10_000_000
        vals.append(v)
    if not vals:
        return None
    cur = next((c for rx, c in CURRENCIES if rx.search(text)), None)
    return max(vals), cur


def parse_date(text: str, today: date) -> date | None:
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", _norm(text).strip(" .,"), flags=re.I)
    t = re.sub(r"\s+", " ", t.replace(",", " "))
    for fmt in ("%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d",
                "%d %B", "%d %b", "%B %d", "%b %d", "%B %Y", "%b %Y"):
        has_year = "%Y" in fmt
        try:  # add the year ourselves so a bare "29 Feb" still parses in a leap year
            d = datetime.strptime(t if has_year else f"{t} {today.year}", fmt if has_year else f"{fmt} %Y").date()
        except ValueError:
            continue
        if not has_year:
            if d < today:
                d = d.replace(year=today.year + 1)
        return d
    m = re.search(r"\b(\d+|" + "|".join(WORDNUM) + r")\s*(day|week|month)s?\b", t, re.I)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else WORDNUM[m.group(1).lower()]
        days = n * {"day": 1, "week": 7, "month": 30}[m.group(2).lower()]
        return date.fromordinal(today.toordinal() + days)
    return None


def _quote(it: Item) -> str | None:
    return it.evidence.quote if it.evidence else None


def _page_count(items: list[Item]) -> int | None:
    counts, names = [], set()
    for it in items:
        val = _norm(it.value)
        m = PAGE_COUNT.search(val)
        if m:
            w = m.group(0).split()[0].split("-")[0].lower()
            counts.append(int(w) if w.isdigit() else WORDNUM.get(w, 0))
        tail = val.split(":", 1)[-1] if ":" in val else ("" if m else val)
        for part in re.split(r",|\band\b|/", tail):
            p = re.sub(r"\b(pages?|screens?)\b", "", part, flags=re.I).strip(" .-").lower()
            if p and len(p) < 30:
                names.add(p)
    best = max(counts + [len(names)]) if (counts or names) else 0
    return best or None


def estimate(review: Review, rate: float, currency: str = "INR", hours_per_week: float = 30,
             today: date | None = None) -> EstimateResponse:
    today = today or date.today()
    status = {s.slot: s.status for s in review.slots}
    by_slot: dict[str, list[Item]] = {}
    for it in review.items:
        if not it.excluded:
            by_slot.setdefault(it.slot, []).append(it)
    lines: list[EstimateLine] = []
    assumptions: list[str] = []

    # 1. base
    pt = next((it for it in by_slot.get("project_type", []) if it.status == Status.confirmed), None)
    if pt:
        pt_val = _norm(pt.value)
        label, (lo, hi) = next(((lbl, r) for rx, lbl, r in BASE if rx.search(pt_val)), DEFAULT_BASE)
        lines.append(EstimateLine(label=f"{label}: setup, layout and launch", kind="base", low_h=lo, high_h=hi,
                                  basis="Confirmed project type", quote=_quote(pt)))
    else:
        lo, hi = DEFAULT_BASE[1]
        lines.append(EstimateLine(label=DEFAULT_BASE[0], kind="base", low_h=lo, high_h=hi,
                                  basis="Wide range until the client confirms what to build", assumption=True))
        assumptions.append("The kind of project (website, app, store) is not confirmed.")

    # 2. pages (skip for mobile apps/bots where pages are screens counted in the base)
    pages = by_slot.get("pages", [])
    n = _page_count([p for p in pages if p.status == Status.confirmed]) if status.get("pages") == Status.confirmed else None
    if n:
        lines.append(EstimateLine(label=f"{n} page{'s' if n != 1 else ''}", kind="page", low_h=n * PER_PAGE[0],
                                  high_h=n * PER_PAGE[1], basis=f"{PER_PAGE[0]:g}–{PER_PAGE[1]:g} h per page",
                                  quote=_quote(pages[0])))
    else:
        a, b = ASSUMED_PAGES
        lines.append(EstimateLine(label=f"Pages: assumed {a}–{b}", kind="page", low_h=a * PER_PAGE[0],
                                  high_h=b * PER_PAGE[1], basis="Page list not confirmed", assumption=True))
        assumptions.append(f"Assumed {a}–{b} pages; the client has not listed them.")

    # 3. features, grouped so 'online payments' and 'Razorpay' count once
    seen: dict[str, EstimateLine] = {}
    for it in by_slot.get("features", []):
        val = _norm(it.value)
        grp = next(((lbl, lo, hi) for rx, lbl, lo, hi in FEATURES if rx.search(val)), None)
        lbl, lo, hi = grp or (it.value.strip().capitalize(), *OTHER_FEATURE)
        if lbl in seen:
            continue
        unsure = it.status != Status.confirmed
        seen[lbl] = EstimateLine(label=lbl + (" (if confirmed)" if unsure else ""), kind="feature",
                                 low_h=0 if unsure else lo, high_h=hi, quote=_quote(it), assumption=unsure,
                                 basis="Client is unsure: counted only in the high end" if unsure else f"{lo}–{hi} h")
        if unsure:
            assumptions.append(f"“{it.value}” is not confirmed; it is in the high end only.")
    lines += seen.values()

    # 4. revisions
    rev = next((it for it in by_slot.get("revisions", []) if it.status == Status.confirmed), None)
    m = re.search(r"\d+|" + "|".join(WORDNUM), _norm(rev.value), re.I) if rev else None
    rounds = (int(m.group(0)) if m.group(0).isdigit() else WORDNUM[m.group(0).lower()]) if m else None
    if rounds is not None:
        lines.append(EstimateLine(label=f"{rounds} revision round{'s' if rounds != 1 else ''}", kind="revisions",
                                  low_h=rounds * PER_REVISION[0], high_h=rounds * PER_REVISION[1],
                                  basis="Confirmed revision rounds", quote=_quote(rev)))
    else:
        r = ASSUMED_REVISIONS
        lines.append(EstimateLine(label=f"Revisions: assumed {r} rounds", kind="revisions", low_h=r * PER_REVISION[0],
                                  high_h=r * PER_REVISION[1], basis="Not agreed yet", assumption=True))
        assumptions.append(f"Assumed {r} revision rounds; agree this in writing.")

    low = sum(line.low_h for line in lines)
    high = sum(line.high_h for line in lines)

    # 5. platform factor
    plat = next((it for it in by_slot.get("platform", []) if it.status == Status.confirmed), None)
    if plat:
        hit = next(((f, why) for rx, f, why in PLATFORM_FACTOR if rx.search(_norm(plat.value))), None)
        if hit:
            f, why = hit
            lines.append(EstimateLine(label=f"{plat.value}: {why}", kind="platform", low_h=round(low * (f - 1), 1),
                                      high_h=round(high * (f - 1), 1), basis=f"×{f}", quote=_quote(plat)))
            low, high = low * f, high * f

    # 6. risk buffer for everything still unclear or missing
    risk_pct, reasons = 0.0, []
    for slot, (pct, why) in RISK.items():
        if status.get(slot) != Status.confirmed:
            risk_pct += pct
            reasons.append(f"{why} (+{round(pct * 100)}%)")
    if risk_pct:
        add = round(high * risk_pct, 1)
        lines.append(EstimateLine(label="Uncertainty buffer", kind="risk", low_h=0, high_h=add,
                                  basis="; ".join(reasons), assumption=True))
        high += add

    low, high = round(low, 1), round(high, 1)
    spread = round((high - low) / high * 100) if high else 0
    guessed = sum(1 for line in lines if line.assumption and line.kind != "risk")
    confidence = ("high" if risk_pct <= 0.15 and not guessed else
                  "medium" if risk_pct <= 0.4 and guessed <= 1 else "low")
    cost_low, cost_high = round(low * rate, -1), round(high * rate, -1)

    # budget check
    budget = None
    b_item = next((it for it in by_slot.get("budget", []) if it.status == Status.confirmed), None)
    if b_item and (parsed := money(b_item.value)):
        amount, cur = parsed
        if cur and cur != currency:
            verdict, msg = "unknown", f"Budget is in {cur}; your rate is in {currency}, so they can't be compared."
        elif amount >= cost_high:
            verdict, msg = "fits", "The client's budget covers even the high end."
        elif amount >= cost_low:
            verdict, msg = "tight", "The budget sits inside the range: agree scope carefully."
        else:
            verdict, msg = "below", f"The budget is {round((1 - amount / cost_low) * 100)}% below the low end: cut scope or discuss price."
        budget = {"amount": amount, "currency": cur or currency, "verdict": verdict, "text": msg, "quote": _quote(b_item)}

    # timeline check
    weeks_low, weeks_high = round(low / hours_per_week, 1), round(high / hours_per_week, 1)
    timeline = {"weeks_low": weeks_low, "weeks_high": weeks_high, "hours_per_week": hours_per_week}
    d_item = next((it for it in by_slot.get("deadline", []) if it.status == Status.confirmed), None)
    if d_item and (d := parse_date(d_item.value, today)):
        avail = round((d - today).days / 7, 1)
        verdict = "fits" if avail >= weeks_high else "tight" if avail >= weeks_low else "too_short"
        timeline |= {"deadline": d.isoformat(), "weeks_available": avail, "verdict": verdict, "quote": _quote(d_item)}

    sym = SYMBOL.get(currency, currency + " ")
    resp = EstimateResponse(
        lines=lines, low_h=low, high_h=high, rate=rate, currency=currency, cost_low=cost_low, cost_high=cost_high,
        spread_pct=spread, confidence=confidence, budget=budget, timeline=timeline, assumptions=assumptions,
        quote_markdown="", review=review)
    resp.quote_markdown = quote_markdown(resp, sym)
    return resp


def hours(lo: float, hi: float) -> str:
    if lo < 0 or hi < 0:  # a saving: show the larger saving last
        return f"−{abs(lo):g} to −{abs(hi):g}"
    return f"{lo:g}–{hi:g}"


def _fmt(v: float, sym: str) -> str:
    return f"{sym}{v:,.0f}"


def quote_markdown(e: EstimateResponse, sym: str) -> str:
    out = ["# Estimate", "",
           f"**{_fmt(e.cost_low, sym)} – {_fmt(e.cost_high, sym)}** ({e.low_h:g}–{e.high_h:g} hours at {_fmt(e.rate, sym)}/hour)",
           f"About {e.timeline['weeks_low']:g}–{e.timeline['weeks_high']:g} weeks at {e.timeline['hours_per_week']:g} hours a week.",
           "", "## Breakdown", "", "| Item | Hours |", "|---|---|"]
    for line in e.lines:
        out.append(f"| {line.label} | {hours(line.low_h, line.high_h)} |")
    if e.assumptions:
        out += ["", "## Assumptions (please confirm)", ""] + [f"- {a}" for a in e.assumptions]
    out += ["", "The range narrows once the points above are confirmed. Anything not listed is out of scope "
            "and can be added through a change request."]
    return "\n".join(out)
