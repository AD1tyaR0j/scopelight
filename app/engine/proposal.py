"""Proposal with milestones, acceptance criteria and a tamper-evident client sign-off.

The proposal is built only from confirmed facts plus the estimate. Anything unclear is written
down as "not included until confirmed". Sign-off is stateless: the server seals
(proposal hash, signer, time) with an HMAC; any later edit to the proposal breaks the seal.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from . import hinglish
from .estimate import FEATURES, OTHER_FEATURE, PER_PAGE, estimate, parse_date
from .models import Addon, Deliverable, Milestone, Proposal, Review, Status

DONE_WHEN = {
    "Payments and checkout": "a test payment goes through end to end and the order reaches the owner",
    "Booking and calendar": "a customer can book a free slot, both sides get a confirmation, and double booking is blocked",
    "User accounts and login": "a user can sign up, log in, log out and reset the password",
    "Admin panel or CMS": "the owner can add, edit and remove content without help",
    "Multiple languages": "every page is available in each agreed language",
    "Chat or WhatsApp": "the chat or WhatsApp button opens a conversation on phone and desktop",
    "Tracking and notifications": "a test order sends the agreed notifications at each status",
    "Search and filters": "search and filters return correct results on the live data",
    "Blog": "the owner can publish a post and it appears on the blog page",
    "Contact or enquiry form": "a test enquiry arrives in the owner's inbox",
    "Google Maps": "the map shows the correct location and opens directions",
    "Gallery and media": "images load quickly and open full size on phone and desktop",
    "Reviews and testimonials": "reviews show on the agreed pages",
    "Newsletter signup": "a test signup reaches the mailing list",
    "SEO and analytics": "titles and descriptions are set and analytics records a visit",
    "File upload": "an allowed file uploads and a blocked file type is rejected",
    "Responsive polish": "every page works on a phone, a tablet and a desktop",
}
PAGE_DONE = "the page is live, works on phone and desktop, and shows the client's final content"
MILESTONES = [("Design and setup", 0.30, 0.30), ("Build", 0.40, 0.80), ("Launch and handover", 0.30, 1.0)]


def _group(value: str) -> str:
    v = hinglish.romanize_voice(value) if hinglish.has_devanagari(value) else value
    return next((lbl for rx, lbl, _, _ in FEATURES if rx.search(v)), value.strip().capitalize())


def _page_names(value: str) -> list[str]:
    v = hinglish.romanize_voice(value) if hinglish.has_devanagari(value) else value
    tail = v.split(":", 1)[1] if ":" in v else v
    names = []
    for part in re.split(r",|\band\b|/", tail):
        p = re.sub(r"\b(?:\d+|pages?|screens?)\b", "", part, flags=re.I).strip(" .-")
        if p and len(p) < 30:
            names.append(p[0].upper() + p[1:])
    return names


def build(review: Review, rate: float, currency: str = "INR", hours_per_week: float = 30,
          start: date | None = None, price: float | None = None, freelancer: str = "", client: str = "",
          today: date | None = None) -> Proposal:
    today = today or date.today()
    start = start or today + timedelta(days=3)
    est = estimate(review, rate, currency, hours_per_week, today=today)
    sym = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(currency, "")
    warnings: list[str] = []

    deliverables: list[Deliverable] = []
    seen = set()
    for it in review.items:
        if it.excluded or it.status != Status.confirmed:
            continue
        quote = it.evidence.quote if it.evidence else None
        if it.slot == "pages":
            for name in _page_names(it.value):
                if name.lower() not in seen:
                    seen.add(name.lower())
                    deliverables.append(Deliverable(name=f"{name} page", done_when=PAGE_DONE, quote=quote))
        elif it.slot == "features":
            g = _group(it.value)
            if g.lower() not in seen:
                seen.add(g.lower())
                deliverables.append(Deliverable(name=g, done_when=DONE_WHEN.get(g, "it works as described in the client's words"), quote=quote))
    if not deliverables:
        warnings.append("No confirmed pages or features yet: confirm the scope before sending this proposal.")

    out_of_scope = [f"{it.value} (the client said it is not needed)" for it in review.items if it.excluded]
    pending = sorted({it.value for it in review.items
                      if it.slot in ("features", "pages") and it.status != Status.confirmed and not it.excluded})
    out_of_scope += [f"{v} (not included until the client confirms it)" for v in pending]

    optional_addons: list[Addon] = []
    seen_addons = {d.name.lower() for d in deliverables}
    for it in review.items:
        if it.excluded or it.status == Status.confirmed:
            continue
        quote = it.evidence.quote if it.evidence else it.value
        if it.slot == "features":
            g = _group(it.value)
            lo, hi = next(((l, h) for rx, lbl, l, h in FEATURES if lbl == g), OTHER_FEATURE)
            if g.lower() not in seen_addons:
                seen_addons.add(g.lower())
                est_price = round((((lo + hi) / 2) * rate) / 50) * 50 or round(((lo + hi) / 2) * rate)
                optional_addons.append(Addon(
                    name=g, slot="features", quote=quote,
                    done_when=DONE_WHEN.get(g, "it works as described in the client's words"),
                    low_h=lo, high_h=hi, price=est_price))
        elif it.slot == "pages":
            p_names = _page_names(it.value) or [it.value.strip().capitalize()]
            for pn in p_names:
                lbl = f"{pn} page" if not pn.lower().endswith("page") else pn
                if lbl.lower() not in seen_addons:
                    seen_addons.add(lbl.lower())
                    lo, hi = PER_PAGE
                    est_price = round((((lo + hi) / 2) * rate) / 50) * 50 or round(((lo + hi) / 2) * rate)
                    optional_addons.append(Addon(
                        name=lbl, slot="pages", quote=quote, done_when=PAGE_DONE,
                        low_h=lo, high_h=hi, price=est_price))

    # Timeline: the estimate's high end, ending no later than a confirmed deadline.
    weeks = max(1, math.ceil(est.timeline["weeks_high"]))
    end = start + timedelta(weeks=weeks)
    dl = next((it for it in review.items if it.slot == "deadline" and it.status == Status.confirmed), None)
    d = parse_date(dl.value, today) if dl else None
    if d:
        if d < end:
            warnings.append(f"The client's deadline ({d:%d %b %Y}) is earlier than the estimate needs "
                            f"({end:%d %b %Y}). Agree a smaller first release or a later date.")
        end = min(end, d) if d > start else end
    total_days = max(7, (end - start).days)

    total = price if price else round(((est.cost_low + est.cost_high) / 2) / 500) * 500 or est.cost_high
    feature_names = [x.name for x in deliverables if not x.name.endswith(" page")]
    page_names = [x.name for x in deliverables if x.name.endswith(" page")]
    milestones = []
    for n, (name, pct, at) in enumerate(MILESTONES, 1):
        due = start + timedelta(days=round(total_days * at))
        what = {1: ["Design of the main pages", "Project setup"] + (page_names[:1] if page_names else []),
                2: page_names[1:] + feature_names or ["Build of the agreed scope"],
                3: ["Testing on phone and desktop", "Launch", "Handover and a short walkthrough"]}[n]
        milestones.append(Milestone(n=n, name=name, due=due.isoformat(), percent=round(pct * 100),
                                    amount=round(total * pct), items=what))

    rev = next((it for it in review.items if it.slot == "revisions" and it.status == Status.confirmed), None)
    revisions = rev.value if rev else "2 rounds of revisions (assumed: please confirm)"
    content = next((it for it in review.items if it.slot == "content" and it.status == Status.confirmed), None)
    approver = next((it for it in review.items if it.slot == "approval" and it.status == Status.confirmed), None)
    pt = next((it for it in review.items if it.slot == "project_type" and it.status == Status.confirmed), None)

    terms = [
        f"Payment: {', '.join(f'{m.percent}% at {m.name.lower()}' for m in milestones)}. Each milestone is paid before the next starts.",
        f"Revisions: {revisions}. More rounds are billed at {sym}{rate:,.0f}/hour.",
        "Change requests: anything not listed under Deliverables is a change. It is quoted in writing and starts only after approval.",
        f"Content: {content.value}." if content else "Content: the client provides all text, images and logins before the Build milestone (assumed).",
        f"Sign-off: {approver.value}." if approver else "Sign-off: each deliverable is accepted when its \"done when\" check passes.",
    ]
    p = Proposal(
        title=f"Proposal: {pt.value if pt else 'project'}" + (f" for {client}" if client else ""),
        freelancer=freelancer[:80], client=client[:80], currency=currency, price=total, rate=rate,
        start=start.isoformat(), end=end.isoformat(), deliverables=deliverables, out_of_scope=out_of_scope,
        optional_addons=optional_addons, milestones=milestones, terms=terms, assumptions=est.assumptions,
        warnings=warnings, created=today.isoformat(), markdown="")
    p.markdown = to_markdown(p, sym)
    return p


def to_markdown(p: Proposal, sym: str) -> str:
    out = [f"# {p.title}", ""]
    if p.freelancer or p.client:
        out += [f"From: {p.freelancer or '-'}  ·  To: {p.client or '-'}  ·  Date: {p.created}", ""]
    out += [f"**Price: {sym}{p.price:,.0f}**  ·  {p.start} → {p.end}", "", "## Deliverables", ""]
    out += [f"- **{d.name}**: done when {d.done_when}." for d in p.deliverables] or ["- To be confirmed"]
    out += ["", "## Milestones", "", "| # | Milestone | Due | Payment |", "|---|---|---|---|"]
    out += [f"| {m.n} | {m.name}: {', '.join(m.items)} | {m.due} | {m.percent}% ({sym}{m.amount:,.0f}) |" for m in p.milestones]
    if p.out_of_scope:
        out += ["", "## Not included", ""] + [f"- {x}" for x in p.out_of_scope]
    out += ["", "## Terms", ""] + [f"- {t}" for t in p.terms]
    if p.assumptions:
        out += ["", "## Assumptions", ""] + [f"- {a}" for a in p.assumptions]
    return "\n".join(out)


# ---- sealing ---------------------------------------------------------------------
def _secret() -> bytes:
    """SIGN_SECRET if set; otherwise a key derived one-way from the API key, so seals survive restarts."""
    if os.getenv("SIGN_SECRET"):
        return os.getenv("SIGN_SECRET", "").encode()
    if os.getenv("LLM_API_KEY"):
        return hashlib.sha256(b"scopelight-seal|" + os.getenv("LLM_API_KEY", "").encode()).digest()
    return secrets.token_bytes(32)  # seals stop verifying after a restart: set SIGN_SECRET in production


_SECRET = _secret()


def canonical(proposal: dict) -> str:
    return json.dumps(proposal, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(proposal: dict) -> str:
    return hashlib.sha256(canonical(proposal).encode()).hexdigest()


def _mac(h: str, signer: str, signed_at: str) -> str:
    return hmac.new(_SECRET, f"{h}|{signer}|{signed_at}".encode(), hashlib.sha256).hexdigest()


def seal(proposal: dict, signer: str) -> dict:
    h = digest(proposal)
    at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return {"hash": h, "signer": signer, "signed_at": at, "seal": _mac(h, signer, at)}


def verify(proposal: dict, signer: str, signed_at: str, seal_hex: str) -> dict:
    h = digest(proposal)
    ok = hmac.compare_digest(_mac(h, signer, signed_at), seal_hex)
    return {"valid": ok, "hash": h,
            "reason": "The proposal is exactly what was signed." if ok else
            "The proposal or the signature details were changed after signing, or the seal is from another server."}
