from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_review_roundtrip():
    r = client.post("/api/review", json={"text": "Build a modern website quickly"})
    assert r.status_code == 200
    body = r.json()
    assert body["counts"]["confirmed"] == 1 and body["mode"] == "rules"
    assert body["items"][0]["evidence"]["quote"] == "Build a modern website quickly"


def test_validation():
    assert client.post("/api/review", json={"text": ""}).status_code == 422
    assert client.post("/api/review", json={"text": "   \n "}).status_code == 422
    assert client.post("/api/review", json={"text": "a" * 20001}).status_code == 422
    assert client.post("/api/review", json={"text": "a" * 20000}).status_code == 200


def test_update_loop():
    first = client.post("/api/review", json={"text": "Build a modern website quickly"}).json()
    r = client.post("/api/update", json={
        "original": first["original"],
        "reply": "1. Home, About, Contact\n2. Contact form\n3. We need it live by 20 January 2027",
        "questions": first["questions"],
    })
    assert r.status_code == 200
    body = r.json()
    changed = {c["slot"]: c["after"] for c in body["changes"]}
    assert changed["deadline"] == "confirmed" and changed["pages"] == "confirmed"
    assert any(line.startswith("+- **Deadline:** 20 January 2027") for line in body["brief_diff"])


def test_pages_served():
    assert "Scopelight" in client.get("/").text
    assert 'id="req"' in client.get("/app").text
    assert client.get("/static/app.js").status_code == 200


def test_agent_endpoint():
    r = client.post("/api/agent", json={"text": "Build a modern website quickly", "goal": "Is this ready to quote?"})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "planner" and body["steps"][0]["tool"] == "review_request"
    assert client.post("/api/agent", json={"text": ""}).status_code == 422


def test_eval_endpoint_and_page():
    body = client.get("/api/eval").json()
    assert body["requests"] >= 25 and all(body["passed"].values())
    assert len(body["per_slot"]) == 11
    assert client.get("/eval").status_code == 200


def test_rate_limit(monkeypatch):
    from app import main
    monkeypatch.setattr(main, "RATE_LIMIT", 3)
    main._hits.clear()
    codes = [client.post("/api/review", json={"text": "Build a website"}).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]
    main._hits.clear()


def test_favicon_and_manifest():
    assert client.get("/favicon.ico").headers["content-type"] == "image/png"
    manifest = client.get("/static/manifest.webmanifest").json()
    assert manifest["name"] == "Scopelight"
    assert all("?v=" in icon["src"] for icon in manifest["icons"])
    for page in ("/", "/app", "/login", "/eval", "/answer", "/proposal"):
        html = client.get(page).text
        assert '/static/icon.svg?v=' in html and '/static/icon-32.png?v=' in html


def test_auth_pages_served():
    for path in ("/login", "/signup"):
        r = client.get(path)
        assert r.status_code == 200 and 'id="form"' in r.text and "this browser" in r.text
    assert client.get("/static/account.js").status_code == 200


def test_estimate_endpoint_and_validation():
    r = client.post("/api/estimate", json={"text": "Need a website with 5 pages and a contact form", "rate": 20, "currency": "USD"})
    assert r.status_code == 200 and r.json()["cost_high"] >= r.json()["cost_low"] > 0
    assert client.post("/api/estimate", json={"text": "website", "rate": 0}).status_code == 422
    assert client.post("/api/estimate", json={"text": "website", "currency": "XYZ"}).status_code == 422


def test_scope_endpoint():
    r = client.post("/api/scope-check", json={"agreed": "A website with a contact form.", "message": "Can you also add a blog?"})
    assert r.status_code == 200 and r.json()["verdict"] == "change_request"
    assert client.post("/api/scope-check", json={"agreed": "x", "message": "  "}).status_code == 422


def test_answer_page_and_gzip_and_caching():
    assert client.get("/answer").status_code == 200
    r = client.get("/static/app.js", headers={"Accept-Encoding": "gzip"})
    assert r.headers.get("content-encoding") == "gzip"
    assert "max-age=86400" in client.get("/static/icon-512.png").headers["cache-control"]
    assert client.get("/api/health").headers["cache-control"] == "no-store"


def test_proposal_accepts_use_llm_flag():
    r = client.post("/api/proposal", json={
        "text": "Need a 5 page bakery website with contact form. Launch 15 March 2027.",
        "rate": 800,
        "currency": "INR",
        "use_llm": False,
    })
    assert r.status_code == 200 and r.json()["price"] > 0


def test_manual_overrides_and_grounding():
    text = "Hey! Need a website, maybe with online booking."
    overrides = [
        {"action": "confirm", "slot": "features", "match": "online booking"},
        {"action": "add", "slot": "budget", "value": "Rs. 45,000", "note": "Confirmed on call"},
    ]
    r = client.post("/api/review", json={"text": text, "overrides": overrides}).json()
    assert r["grounding"]["rate"] == 1.0
    assert r["counts"]["confirmed"] >= 3
    assert "45,000" in r["brief_markdown"] and "confirmed by you" in r["brief_markdown"]
    est = client.post("/api/estimate", json={"text": text, "rate": 800, "overrides": overrides}).json()
    assert est["budget"] and est["budget"]["amount"] == 45000
    prop = client.post("/api/proposal", json={"text": text, "rate": 800, "overrides": overrides}).json()
    assert any("Booking" in d["name"] for d in prop["deliverables"])
    assert not any("Booking" in a["name"] for a in prop["optional_addons"])
