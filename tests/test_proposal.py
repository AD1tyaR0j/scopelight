from datetime import date

from fastapi.testclient import TestClient

from app.engine import pipeline, proposal
from app.main import app

client = TestClient(app)
T = date(2026, 12, 5)
TEXT = ("We need a website for our bakery.\n- 5 pages: Home, About, Menu, Gallery, Contact, maybe a blog\n"
        "- Contact form and Google Maps\n- No login needed\nLaunch by 15 March 2027. Budget is Rs. 40,000.\n"
        "We will provide all photos and the logo. Final approval by our owner Priya. 2 rounds of revisions included.")


def build(text=TEXT, **kw):
    return proposal.build(pipeline.review(text), 800, "INR", 30, today=T, **kw)


def test_deliverables_have_done_when_and_quotes():
    p = build()
    names = [d.name for d in p.deliverables]
    assert "Home page" in names and "Contact or enquiry form" in names and "Google Maps" in names
    assert all(d.done_when and d.quote and d.quote in TEXT for d in p.deliverables)


def test_unclear_and_excluded_are_not_included():
    p = build()
    joined = " ".join(p.out_of_scope)
    assert "login" in joined and "blog" in joined
    assert not any("blog" in d.name.lower() for d in p.deliverables)


def test_milestones_add_up_and_respect_deadline():
    p = build(price=40000)
    assert sum(m.percent for m in p.milestones) == 100 and sum(m.amount for m in p.milestones) == 40000
    assert p.end <= "2027-03-15" and [m.due for m in p.milestones] == sorted(m.due for m in p.milestones)
    tight = build("We need an online store with payments, login, admin panel and booking. Launch by 10 December 2026.")
    assert any("earlier than the estimate" in w for w in tight.warnings)


def test_terms_use_confirmed_facts():
    p = build()
    assert any("2 rounds of revisions" in t for t in p.terms)
    assert any("Final approval by our owner Priya" in t for t in p.terms)


def test_seal_detects_any_change():
    d = build().model_dump(mode="json")
    s = proposal.seal(d, "Priya Sharma")
    assert proposal.verify(d, "Priya Sharma", s["signed_at"], s["seal"])["valid"]
    for change in (lambda x: x.update(price=1), lambda x: x["deliverables"].pop(), lambda x: x["terms"].append("x")):
        e = build().model_dump(mode="json")
        change(e)
        assert not proposal.verify(e, "Priya Sharma", s["signed_at"], s["seal"])["valid"]
    assert not proposal.verify(d, "Someone Else", s["signed_at"], s["seal"])["valid"]


def test_proposal_api_roundtrip():
    r = client.post("/api/proposal", json={"text": TEXT, "rate": 800, "client": "Sweet Crumbs", "start": "2027-01-04"})
    assert r.status_code == 200 and r.json()["start"] == "2027-01-04"
    p = {k: v for k, v in r.json().items() if k not in ("markdown", "warnings")}
    s = client.post("/api/proposal/seal", json={"proposal": p, "signer": "  Priya   Sharma "}).json()
    assert s["signer"] == "Priya Sharma"
    v = client.post("/api/proposal/verify", json={"proposal": p, "signer": s["signer"], "signed_at": s["signed_at"], "seal": s["seal"]})
    assert v.json()["valid"]
    assert client.post("/api/proposal/seal", json={"proposal": p, "signer": "x"}).status_code == 422
    assert client.get("/proposal").status_code == 200


def test_proposal_optional_addons():
    p = build()
    names = {a.name: a for a in p.optional_addons}
    assert "Blog" in names and names["Blog"].price > 0
    assert not any("blog" in d.name.lower() for d in p.deliverables)
