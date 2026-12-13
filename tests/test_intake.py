"""WhatsApp chat import, voice notes, document intake (Round 3 features)."""
import base64
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.engine import chat, document, llm
from app.main import app

FX = Path(__file__).parent / "fixtures"
client = TestClient(app)
CHAT = (FX / "whatsapp_chat.zip")

ANDROID = """04/12/2026, 10:15 am - Messages and calls are end-to-end encrypted.
04/12/2026, 10:16 am - Meera Shah: Hi! Mujhe apne cafe ke liye ek website chahiye
04/12/2026, 10:16 am - Meera Shah: Pages: Home, Menu, Gallery, Contact
shayad ek blog bhi
04/12/2026, 10:20 am - Rahul Dev: Sure! Budget aur deadline kya hai?
04/12/2026, 10:25 am - Meera Shah: Budget Rs. 30,000. Launch by 10 January 2027
04/12/2026, 10:26 am - Meera Shah: <Media omitted>
05/12/2026, 9:00 am - Meera Shah: Sorry change of plan, budget 35,000 rupees. Blog nahi chahiye.
05/12/2026, 9:01 am - Rahul Dev: Noted"""
IOS = """[04/12/26, 10:16:02 AM] Meera Shah: Need a website for my cafe
[04/12/26, 10:17:10 AM] Rahul Dev: Budget?
[04/12/26, 10:18:44 AM] Meera Shah: Budget is $500‎"""


def test_parse_android_and_ios_formats():
    msgs = chat.parse(ANDROID)
    assert len(msgs) == 7 and msgs[1]["text"].endswith("shayad ek blog bhi")  # continuation line kept
    assert [m["sender"] for m in chat.parse(IOS)] == ["Meera Shah", "Rahul Dev", "Meera Shah"]
    assert chat.is_chat(ANDROID) and not chat.is_chat("Need a website please")


def test_latest_message_wins_and_provenance():
    r = chat.review_chat(ANDROID)
    assert r.client == "Meera Shah"  # picked automatically: her messages hold the requirements
    vals = {(i.slot, i.value): i for i in r.review.items}
    assert ("budget", "35,000 rupees") in vals and ("budget", "Rs. 30,000") not in vals
    blog = [i for i in r.review.items if i.slot == "features" and i.value.lower() == "blog"]
    assert len(blog) == 1 and blog[0].excluded  # "maybe a blog" then "blog nahi chahiye"
    assert {s.value for s in r.superseded} >= {"Rs. 30,000", "blog"}
    msg = r.messages[r.item_message[vals[("budget", "35,000 rupees")].id]]
    assert msg.time.startswith("05/12/2026") and msg.from_client
    assert all(not m.text.startswith("Sure") for m in r.messages if m.from_client)  # freelancer ignored


def test_choose_client_and_errors():
    assert chat.review_chat(ANDROID, client="Rahul Dev").client == "Rahul Dev"
    with pytest.raises(ValueError):
        chat.review_chat(ANDROID, client="Nobody")
    with pytest.raises(ValueError):
        chat.review_chat("just some text")


def test_zip_with_voice_note(monkeypatch):
    heard = "Also, we need online table booking. The launch date is now 20 January 2027."
    monkeypatch.setattr(llm, "transcriber", lambda: (lambda audio, name: heard))
    text, audio = chat.from_upload("chat.zip", CHAT.read_bytes())
    assert any(n.endswith(".opus") for n in audio)
    r = chat.review_chat(text, audio=audio)
    voice = [m for m in r.messages if m.kind == "voice"]
    assert voice and voice[0].text == heard
    vals = {(i.slot, i.value) for i in r.review.items}
    assert ("deadline", "20 January 2027") in vals and ("features", "table booking") in vals
    assert any("transcribed by AI" in w for w in r.review.warnings)


def test_voice_note_without_ai_is_skipped_with_warning(monkeypatch):
    monkeypatch.setattr(llm, "transcriber", lambda: None)
    text, audio = chat.from_upload("chat.zip", CHAT.read_bytes())
    r = chat.review_chat(text, audio=audio)
    assert any("skipped" in w for w in r.review.warnings)


def test_pdf_pages_are_cited():
    r = document.review_document("brief.pdf", (FX / "brief.pdf").read_bytes())
    assert r.kind == "pdf" and [p.label for p in r.pages] == ["Page 1", "Page 2", "Page 3"]
    page = lambda it: next(p.n for p in r.pages if p.start <= it.evidence.start <= p.end)  # noqa: E731
    got = {i.value: page(i) for i in r.review.items if i.evidence}
    assert got["Rs. 50,000"] == 3 and got["contact form"] == 2 and got["website"] == 1
    for i in r.review.items:  # every quote is in the document text
        assert r.review.original[i.evidence.start:i.evidence.end] == i.evidence.quote


def test_docx_sections():
    r = document.review_document("brief.docx", (FX / "brief.docx").read_bytes())
    assert r.kind == "docx" and [p.label for p in r.pages] == ["Online store brief", "Scope", "Dates"]
    assert any(i.slot == "platform" and i.value == "Shopify" for i in r.review.items)


def test_image_uses_ocr_and_warns(monkeypatch):
    monkeypatch.setattr(llm, "ocr_available", lambda: True)
    monkeypatch.setattr(llm, "ocr", lambda data, mime: "We need an online store. Budget is Rs. 60,000.")
    r = document.review_document("shot.png", b"\x89PNG fake")
    assert r.ocr and r.kind == "image" and any("read from the image" in w for w in r.review.warnings)
    monkeypatch.setattr(llm, "ocr_available", lambda: False)
    with pytest.raises(ValueError):
        document.review_document("shot.png", b"\x89PNG fake")


def test_ocr_dedupes_repeated_fragments():
    assert llm.dedupe_lines("Budget is Rs. 60,000.\nBudget is Rs.\nUse Shopify.") == "Budget is Rs. 60,000.\nUse Shopify."


def test_bad_files_are_rejected():
    with pytest.raises(ValueError):
        document.review_document("x.exe", b"MZ")
    with pytest.raises(ValueError):
        document.review_document("x.pdf", b"%PDF-1.4 broken")


def test_endpoints():
    b64 = base64.b64encode((FX / "brief.pdf").read_bytes()).decode()
    assert client.post("/api/document", json={"filename": "brief.pdf", "data_b64": b64}).status_code == 200
    assert client.post("/api/document", json={"filename": "brief.pdf", "data_b64": "!!notbase64"}).status_code == 422
    r = client.post("/api/chat-import", json={"text": ANDROID})
    assert r.status_code == 200 and r.json()["client"] == "Meera Shah"
    assert client.post("/api/chat-import", json={}).status_code == 422


def test_ocr_retries_once_on_rate_limit(monkeypatch):
    import httpx
    calls = []

    def fake_post(self, payload):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "1"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Budget is Rs. 60,000."}}]})
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setattr(llm.OpenAICompatible, "_post", fake_post)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm.ocr(b"img", "image/png") == "Budget is Rs. 60,000." and len(calls) == 2


def test_hinglish_voice_note_with_spaces_and_devanagari_romanization(monkeypatch):
    devanagari_heard = "हमें 5 पेज की वेबसाइट चाहिए, ऑनलाइन बुकिंग, बजट 35 हजार रुपये, ब्लॉग शायद, लॉगिन नहीं चाहिए।"
    monkeypatch.setattr(llm, "transcriber", lambda: (lambda audio, name: devanagari_heard))
    wa = (
        "04/12/2026, 10:15 am - Meera Shah: \u202aWhatsApp Audio 2026-12-04.opus (file attached)\u202c\n"
        "04/12/2026, 10:16 am - Rahul Dev: Sure!"
    )
    r = chat.review_chat(wa, audio={"whatsapp audio 2026-12-04.opus": b"OggSfake"})
    voice = [m for m in r.messages if m.kind == "voice"]
    assert voice and "website" in voice[0].text and "35 hazar rupees" in voice[0].text
    by_slot = {(i.slot, i.status.value): i for i in r.review.items}
    assert ("project_type", "confirmed") in by_slot
    assert ("pages", "confirmed") in by_slot
    assert ("budget", "confirmed") in by_slot
    assert ("features", "confirmed") in by_slot  # booking
    assert ("features", "unclear") in by_slot    # blog shayad
    assert any(i.slot == "features" and i.excluded for i in r.review.items)  # login nahi chahiye


def test_direct_devanagari_review_preserves_grounding():
    from app.engine import pipeline
    raw = "हमें 5 पेज की वेबसाइट चाहिए, बजट 35 हजार रुपये, ब्लॉग शायद, लॉगिन नहीं चाहिए।"
    rev = pipeline.review(raw)
    assert rev.grounding["rate"] == 1.0
    for it in rev.items:
        assert rev.original[it.evidence.start:it.evidence.end] == it.evidence.quote
        assert it.value in it.evidence.quote
    assert any(i.slot == "budget" and i.status.value == "confirmed" for i in rev.items)
    assert any(i.slot == "features" and i.excluded for i in rev.items)


def test_standalone_voice_note_endpoint_and_providers(monkeypatch):
    import httpx
    b64 = base64.b64encode(b"OggSfake").decode()
    # 1. No provider configured -> clear actionable 422
    monkeypatch.setattr(llm, "transcriber", lambda: None)
    r422 = client.post("/api/voice-note", json={"filename": "hinglish.opus", "data_b64": b64})
    assert r422.status_code == 422 and "AI provider" in r422.json()["detail"]

    # 2. Whisper/Groq sends Hinglish Roman prompt + audio/ogg MIME
    seen = {}

    def fake_whisper(url, *, headers=None, data=None, files=None, timeout=None, **kw):
        seen.update({"url": url, "data": data, "mime": files["file"][2]})
        return httpx.Response(200, json={"text": "Humein website chahiye, budget 30 hazar rupaye, launch agle hafte."})

    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("LLM_SPEECH_MODEL", raising=False)
    monkeypatch.setattr(httpx, "post", fake_whisper)
    # Restore real llm.transcriber before calling endpoint via TestClient
    monkeypatch.undo()
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("LLM_SPEECH_MODEL", raising=False)
    monkeypatch.setattr(httpx, "post", fake_whisper)
    r200 = client.post("/api/voice-note", json={"filename": "hinglish.opus", "data_b64": b64})
    assert r200.status_code == 200 and r200.json()["kind"] == "voice"
    assert seen["mime"] == "audio/ogg" and "Hinglish" in seen["data"]["prompt"]
    assert any(i["slot"] == "budget" and i["status"] == "confirmed" for i in r200.json()["review"]["items"])

    # 3. Gemini native audio support + Devanagari auto-romanization
    def fake_gemini(url, *, headers=None, json=None, timeout=None, **kw):
        seen["gemini_url"] = url
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "हमें वेबसाइट चाहिए, बजट 40 हजार रुपये"}]}}]})

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setattr(httpx, "post", fake_gemini)
    r_gem = client.post("/api/voice-note", json={"filename": "voice.m4a", "data_b64": b64})
    assert r_gem.status_code == 200 and ":generateContent" in seen["gemini_url"]
    assert "website" in r_gem.json()["review"]["original"]


def test_voice_only_chat_error_includes_skip_reason(monkeypatch):
    monkeypatch.setattr(llm, "transcriber", lambda: None)
    wa = "04/12/2026, 10:15 am - Meera Shah: PTT-20261204-WA0007.opus (file attached)"
    with pytest.raises(ValueError, match="speech-to-text"):
        chat.review_chat(wa, audio={"PTT-20261204-WA0007.opus": b"OggS"})


def test_transcribe_endpoint_hinglish_and_english(monkeypatch):
    import httpx
    b64 = base64.b64encode(b"webm-audio").decode()
    monkeypatch.setattr(llm, "transcriber", lambda: None)
    assert client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64}).status_code == 503

    # Compatible with 2-arg transcribers
    monkeypatch.setattr(llm, "transcriber", lambda: (lambda audio, name: "हमें वेबसाइट चाहिए"))
    r_compat = client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64, "mode": "hinglish"})
    assert r_compat.status_code == 200 and "website" in r_compat.json()["text"]

    # Real transcriber passes Hinglish prompt for hinglish mode and language='en' for english mode
    seen = []

    def fake_post(url, *, headers=None, data=None, files=None, timeout=None, **kw):
        seen.append(dict(data))
        return httpx.Response(200, json={"text": "हमें 5 पेज वेबसाइट चाहिए" if "language" not in data else "Need a 5 page website"})

    monkeypatch.undo()
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("LLM_SPEECH_MODEL", raising=False)
    monkeypatch.setattr(httpx, "post", fake_post)

    r_hi = client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64, "mode": "hinglish"})
    assert r_hi.status_code == 200 and "5 pages website" in r_hi.json()["text"]
    assert "language" not in seen[0] and "Hinglish" in seen[0]["prompt"]

    r_en = client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64, "mode": "english"})
    assert r_en.status_code == 200 and r_en.json()["text"] == "Need a 5 page website"
    assert seen[1]["language"] == "en"


def test_transcribe_auto_detects_hinglish_en_in_and_en_us(monkeypatch):
    import httpx
    b64 = base64.b64encode(b"webm-audio").decode()
    samples = [
        "हमें एक वेबसाइट चाहिए, बजट 35 हजार रुपये",
        "Need a website for Rs. 45,000 via Razorpay",
        "आई नीड ए वेबसाइट फॉर माई स्टूडियो",
        "Build a Shopify store with a gray color theme and $900 budget",
    ]
    seen_prompts = []

    def fake_post(url, *, headers=None, data=None, files=None, timeout=None, **kw):
        assert "language" not in data
        seen_prompts.append(data["prompt"])
        return httpx.Response(200, json={"text": samples[len(seen_prompts) - 1]})

    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.delenv("LLM_SPEECH_MODEL", raising=False)
    monkeypatch.setattr(httpx, "post", fake_post)

    r1 = client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64})
    assert r1.status_code == 200 and r1.json()["detected_mode"] == "hinglish" and "website chahiye" in r1.json()["text"]

    r2 = client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64, "mode": "auto"})
    assert r2.status_code == 200 and r2.json()["detected_mode"] == "en-IN"

    r3 = client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64, "mode": "auto"})
    assert r3.status_code == 200 and r3.json()["detected_mode"] == "en-IN" and "I need a website" in r3.json()["text"]

    r4 = client.post("/api/transcribe", json={"filename": "voice.webm", "data_b64": b64, "mode": "auto"})
    assert r4.status_code == 200 and r4.json()["detected_mode"] == "en-US"
    assert all("Auto-detect" in p for p in seen_prompts)


def test_ocr_strips_think_tags_and_reads_whatsapp_images(monkeypatch):
    import io, zipfile, httpx

    def fake_ocr_post(self, payload):
        return httpx.Response(200, json={"choices": [{"message": {"content": "<think>reading image...</think>\n```txt\nNeed a website. Budget Rs. 55,000.\n```"}}]})

    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setattr(llm.OpenAICompatible, "_post", fake_ocr_post)
    assert llm.ocr(b"img", "image/png") == "Need a website. Budget Rs. 55,000."

    # Build a WhatsApp .zip containing a chat .txt + attached screenshot .jpg
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("_chat.txt", "04/12/2026, 10:15 am - Meera Shah: IMG-20261204-WA0003.jpg (file attached)\n04/12/2026, 10:16 am - Rahul: OK")
        z.writestr("IMG-20261204-WA0003.jpg", b"\xff\xd8fakejpg")
    text, media = chat.from_upload("wa.zip", buf.getvalue())
    assert "IMG-20261204-WA0003.jpg" in media
    r = chat.review_chat(text, audio=media)
    img_msgs = [m for m in r.messages if m.kind == "image"]
    assert img_msgs and "55,000" in img_msgs[0].text
    assert any(i.slot == "budget" and i.value == "Rs. 55,000" for i in r.review.items)
    assert any("screenshot(s) read by AI" in w for w in r.review.warnings)


def test_devanagari_mic_variants_and_verb_do():
    from app.engine import hinglish, pipeline
    assert "hata do" in hinglish.romanize_voice("लॉगिन हटा दो")
    assert "2 lakh" in hinglish.romanize_voice("बजट दो लाख")
    rev = pipeline.review("हमें वेबसाइट चाहिए, 2 पेज, लॉगिन हटा दो, ब्लॉग छोड़ दो, पेमेंट नही चाहिये, बजट पचास हजार रुपये के आसपास।")
    excl = {i.value for i in rev.items if i.excluded}
    assert excl == {"लॉगिन", "ब्लॉग", "पेमेंट"}
    budget = next(i for i in rev.items if i.slot == "budget")
    assert budget.status.value == "unclear"
    assert any(s.slot == "pages" and s.status.value == "confirmed" for s in rev.slots)
