"""Scopelight API + static UI. Stateless: nothing is stored server-side."""
from __future__ import annotations

import mimetypes
import os
import time
from collections import deque
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import base64
import binascii

from .engine import agent, chat, document, estimate, hinglish, llm, pipeline, proposal, scope, sync
from .engine.evaluate import DATASETS, available, run_eval
from .engine.models import (AgentRequest, AgentResponse, ChatRequest, ChatResponse, ConversationRequest, DocumentRequest,
                            DocumentResponse, SyncAuth, SyncRegister,
                            EstimateRequest, EstimateResponse, Proposal, ProposalRequest, Review, ReviewRequest,
                            ScopeRequest, ScopeResponse, SealRequest, TranscribeRequest, TranscribeResponse,
                            UpdateRequest, UpdateResponse, VerifyRequest, VoiceRequest)

STATIC = Path(__file__).parent / "static"
mimetypes.add_type("application/manifest+json", ".webmanifest")

app = FastAPI(title="Scopelight", version="1.3.1", docs_url="/api/docs", redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=800)  # HTML, JS, CSS and JSON compress 3-5x

_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])


# ---- rate limiting: sliding window per client IP on POST /api/* (in memory; one instance)
RATE_LIMIT = int(os.getenv("RATE_LIMIT_PER_MIN", "60"))
TRUST_PROXY = os.getenv("TRUST_PROXY", "") == "1"
_hits: dict[str, deque] = {}


def _client_ip(request: Request) -> str:
    if TRUST_PROXY:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if (RATE_LIMIT > 0 and request.method == "POST" and request.url.path.startswith("/api/")
            and not request.url.path.startswith("/api/inbound/")):  # the email service is limited by its own plan
        now = time.monotonic()
        if len(_hits) > 10_000:  # drop idle clients so memory stays bounded
            for k in [k for k, q in _hits.items() if not q or now - q[-1] > 60]:
                del _hits[k]
        q = _hits.setdefault(_client_ip(request), deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            retry = max(1, int(60 - (now - q[0])) + 1)
            return JSONResponse({"detail": [{"msg": f"Too many requests. Try again in {retry}s."}]},
                                status_code=429, headers={"Retry-After": str(retry)})
        q.append(now)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    path = request.url.path
    if path.startswith("/api"):
        cache = "no-store"
    elif path.endswith((".png", ".svg", ".woff2")):
        cache = "public, max-age=86400"  # icons and images: a day, so a new logo shows up soon
    else:
        cache = "no-cache"  # revalidate with ETag, so new deploys show up at once
    resp.headers.setdefault("Cache-Control", cache)
    return resp


@app.get("/api/health")
def health() -> dict:
    client = llm.from_env()
    info = {"ok": True, "version": app.version, "llm_available": client is not None}
    if client is not None:  # provider and model only, never the key
        s = llm.settings()
        info["llm"] = {"provider": s["provider"], "model": s["model"]}
    info["voice_notes"] = llm.transcriber() is not None
    info["image_ocr"] = llm.ocr_available()
    return info


@app.post("/api/review", response_model=Review)
def review(req: ReviewRequest) -> Review:
    return pipeline.review(req.text, use_llm=req.use_llm, overrides=req.overrides)


@app.post("/api/update", response_model=UpdateResponse)
def update(req: UpdateRequest) -> UpdateResponse:
    return pipeline.update(req.original, req.reply, req.questions, use_llm=req.use_llm)


@app.post("/api/agent", response_model=AgentResponse)
def run_agent(req: AgentRequest) -> AgentResponse:
    return agent.run(req.text, goal=req.goal, reply=req.reply, questions=req.questions, use_llm=req.use_llm)


@app.post("/api/estimate", response_model=EstimateResponse)
def make_estimate(req: EstimateRequest) -> EstimateResponse:
    r = pipeline.review(req.text, use_llm=req.use_llm, overrides=req.overrides)
    return estimate.estimate(r, req.rate, req.currency, req.hours_per_week)


@app.post("/api/scope-check", response_model=ScopeResponse)
def scope_check(req: ScopeRequest) -> ScopeResponse:
    return scope.check(req.agreed, req.message, agreed_overrides=req.agreed_overrides)


def _b64(data: str) -> bytes:
    try:
        return base64.b64decode(data.split(",", 1)[-1], validate=True)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(422, "The file could not be decoded") from e


@app.post("/api/chat-import", response_model=ChatResponse)
def chat_import(req: ChatRequest) -> ChatResponse:
    """WhatsApp chat (.txt, or .zip exported 'with media' so voice notes can be transcribed)."""
    try:
        if req.data_b64:
            text, audio = chat.from_upload(req.filename, _b64(req.data_b64))
        elif req.text:
            text, audio = req.text, {}
        else:
            raise ValueError("Upload a chat file or paste the chat")
        return chat.review_chat(text, client=req.client, audio=audio, use_llm=req.use_llm)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/document", response_model=DocumentResponse)
def document_intake(req: DocumentRequest) -> DocumentResponse:
    try:
        return document.review_document(req.filename, _b64(req.data_b64), use_llm=req.use_llm)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/voice-note", response_model=DocumentResponse)
def voice_note_intake(req: VoiceRequest) -> DocumentResponse:
    """Transcribe a standalone voice note (.opus/.ogg/.m4a/.mp3/.wav) in English or Hinglish and review it."""
    try:
        return chat.review_voice(req.filename, _b64(req.data_b64), use_llm=req.use_llm)
    except (ValueError, llm.LLMError) as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/transcribe", response_model=TranscribeResponse)
def transcribe_audio(req: TranscribeRequest) -> TranscribeResponse:
    """Transcribe recorded microphone audio, auto-detecting Hinglish or English."""
    t = llm.transcriber()
    if t is None:
        raise HTTPException(
            503,
            "Voice transcription needs an AI provider (Groq, OpenAI, or Gemini) configured on the server.",
        )
    raw = _b64(req.data_b64)
    if not raw or len(raw) > chat.MAX_AUDIO_BYTES:
        raise HTTPException(422, "Audio recording is empty or larger than 8 MB.")
    try:
        lang = "en" if req.mode == "english" else ("auto" if req.mode == "auto" else None)
        try:
            raw_heard = t(raw, req.filename, language=lang).strip()
        except TypeError:
            raw_heard = t(raw, req.filename).strip()
    except llm.LLMError as e:
        raise HTTPException(502, str(e)) from e
    romanized = hinglish.romanize_voice(raw_heard)
    if req.mode == "hinglish":
        det_mode, det_label = "hinglish", "Hinglish (Hi + En)"
    elif req.mode == "english":
        m, _ = hinglish.detect_voice_mode(romanized)
        det_mode, det_label = ("en-US", "English (US)") if m == "en-US" else ("en-IN", "English (IN)")
    else:
        det_mode, det_label = hinglish.detect_voice_mode(romanized, raw_hint=raw_heard)
    return TranscribeResponse(text=romanized, detected_mode=det_mode, detected_label=det_label)


@app.post("/api/proposal", response_model=Proposal)
def make_proposal(req: ProposalRequest) -> Proposal:
    from datetime import date
    r = pipeline.review(req.text, use_llm=req.use_llm, overrides=req.overrides)
    start = date.fromisoformat(req.start) if req.start else None
    return proposal.build(r, req.rate, req.currency, req.hours_per_week, start=start, price=req.price,
                          freelancer=req.freelancer, client=req.client)


@app.post("/api/proposal/seal")
def seal_proposal(req: SealRequest) -> dict:
    return proposal.seal(req.proposal, req.signer)  # nothing is stored: the seal travels with the proposal


@app.post("/api/proposal/verify")
def verify_proposal(req: VerifyRequest) -> dict:
    return proposal.verify(req.proposal, req.signer, req.signed_at, req.seal)


# ---- conversation sync: one private, end-to-end encrypted address per project ------------
@app.get("/api/sync/config")
def sync_config() -> dict:
    return {"enabled": sync.enabled(), "domain": sync.inbound_address().partition("@")[2] or None}


@app.post("/api/sync/projects")
def sync_register(req: SyncRegister) -> dict:
    if not sync.enabled():
        raise HTTPException(503, "Email sync is not set up on this server (INBOUND_ADDRESS and INBOUND_SECRET).")
    try:
        sync.register(req.id, req.public_key, req.key_hash)
    except PermissionError as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"address": sync.project_address(req.id)}


def _sync_call(fn, *args):
    try:
        return fn(*args)
    except LookupError as e:
        raise HTTPException(404, "Project not registered here (yet): sync again") from e
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e


@app.post("/api/sync/projects/{pid}/fetch")
def sync_fetch(pid: str, req: SyncAuth) -> dict:
    return {"messages": _sync_call(sync.fetch, pid, req.sync_key)}


@app.post("/api/sync/projects/{pid}/ack")
def sync_ack(pid: str, req: SyncAuth) -> dict:
    return {"deleted": _sync_call(sync.ack, pid, req.sync_key, req.ids)}


@app.post("/api/sync/projects/{pid}/delete")
def sync_delete(pid: str, req: SyncAuth) -> dict:
    _sync_call(sync.delete_project, pid, req.sync_key)
    return {"ok": True}


@app.post("/api/inbound/{secret}", include_in_schema=False)
async def inbound(secret: str, request: Request) -> JSONResponse:
    """Webhook for the inbound email service (Postmark or CloudMailin JSON)."""
    if not sync.secret_ok(secret):
        raise HTTPException(404)
    try:
        payload = await request.json()
    except ValueError as e:
        raise HTTPException(400, "send JSON") from e
    if not isinstance(payload, dict) or len(str(payload)) > 2_000_000:
        raise HTTPException(413, "too large")
    status, _ = sync.receive(payload)
    if status in ("unknown", "full"):  # ask the email service to retry later
        return JSONResponse({"status": status}, status_code=503, headers={"Retry-After": "600"})
    return JSONResponse({"status": status})


@app.post("/api/conversation", response_model=ChatResponse)
def conversation(req: ConversationRequest) -> ChatResponse:
    """Review a synced conversation (emails and WhatsApp messages, oldest first)."""
    msgs = [m.model_dump() for m in req.messages]
    msgs.sort(key=lambda m: m.get("iso") or "")
    try:
        return chat.review_messages(msgs, client=req.client, use_llm=req.use_llm)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/share", include_in_schema=False)
def share_fallback():
    # only reached before the service worker is installed: open the app and explain
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/app?shared=failed", status_code=303)


@app.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    # served from the root so it can receive files shared from WhatsApp (Android share sheet)
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Service-Worker-Allowed": "/"})


@app.get("/proposal", include_in_schema=False)
def proposal_page() -> FileResponse:
    return FileResponse(STATIC / "proposal.html")


@app.get("/answer", include_in_schema=False)
def answer_page() -> FileResponse:
    return FileResponse(STATIC / "answer.html")  # the questions travel in the URL fragment, never to the server


@lru_cache(maxsize=4)
def _eval_cached(name: str) -> dict:
    return run_eval(DATASETS[name][0])  # datasets are fixed at deploy time, so compute once


@app.get("/api/eval/sets")
def eval_sets() -> list[dict]:
    return available()


@app.get("/api/eval")
def evaluation(set: str = "dev") -> dict:
    if set not in DATASETS or not DATASETS[set][0].exists():
        raise HTTPException(404, f"dataset {set!r} not available")
    try:
        return {"set": set, "description": DATASETS[set][1], **_eval_cached(set)}
    except ValueError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/eval", include_in_schema=False)
def eval_page() -> FileResponse:
    return FileResponse(STATIC / "eval.html")


@app.get("/", include_in_schema=False)
def landing() -> FileResponse:
    return FileResponse(STATIC / "landing.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(STATIC / "icon-32.png", media_type="image/png")


@app.get("/login", include_in_schema=False)
@app.get("/signup", include_in_schema=False)
def auth_page() -> FileResponse:
    return FileResponse(STATIC / "auth.html")  # accounts live in the browser; the server stores nothing


@app.get("/app", include_in_schema=False)
def workspace() -> FileResponse:
    return FileResponse(STATIC / "app.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
