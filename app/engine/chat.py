"""WhatsApp chat import: exported chats (.txt or .zip with media) and voice notes.

Only the client's messages are reviewed. Later messages win over earlier ones, and every
fact keeps a link to the message (sender, time) it came from.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime

from . import hinglish, llm, pipeline
from .lexicon import SLOT_BY_KEY
from .models import ChatMessage, ChatResponse, DocPage, DocumentResponse, Item, Status, Superseded

# Android: "12/03/24, 10:15 pm - Name: text"   iOS: "[12/03/24, 10:15:32 PM] Name: text"
_TIME = r"\d{1,2}:\d{2}(?::\d{2})?(?:\s?[apAP]\.?\s?[mM]\.?)?"
_DATE = r"\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4}"
LINE = re.compile(
    rf"^\[?(?P<date>{_DATE}),?\s+(?P<time>{_TIME})\]?\s*(?:-\s+)?(?P<who>[^:\n]{{1,60}}?):\s(?P<text>.*)$")
SYSTEM_START = re.compile(rf"^\[?{_DATE},?\s+{_TIME}\]?\s*(?:-\s+)?")
AUDIO_EXT = (".opus", ".ogg", ".m4a", ".mp3", ".aac", ".wav", ".amr", ".webm")
ATTACHED = re.compile(
    r"(?:<attached:\s*(?P<a>[^>]+?)>|(?P<b>[^\r\n<>]+?\.(?:opus|ogg|m4a|mp3|aac|wav|amr|webm|jpg|jpeg|png|webp|pdf|mp4))\s*\((?:file attached|फ़ाइल संलग्न[^)]*)\))", re.I)
MEDIA_OMITTED = re.compile(r"^\s*(?:<media omitted>|(?:audio|image|video|sticker|gif|document) omitted|"
                           r"this message was deleted|you deleted this message|null)\s*$", re.I)
SINGLE = {"deadline", "budget", "revisions", "project_type", "platform"}
MAX_VOICE_NOTES = 8
MAX_CHAT_IMAGES = 5
MAX_AUDIO_BYTES = 8 * 1024 * 1024
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def _clean(s: str) -> str:
    return re.sub(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", s).replace(" ", " ").replace("\xa0", " ")


def to_iso(d: str, t: str) -> str | None:
    """WhatsApp dates are day-first in most locales; switch to month-first when the day is impossible."""
    try:
        a, b, c = (int(x) for x in re.split(r"[/.\-]", d))
        if a > 31:                       # 2026-12-04
            y, mo, dd = a, b, c
        elif b > 12:                     # 12/24/26: month first
            mo, dd, y = a, b, c
        else:
            dd, mo, y = a, b, c
        y += 2000 if y < 100 else 0
        tm = re.match(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap])?", t.strip(), re.I)
        h, mi, sec = int(tm[1]), int(tm[2]), int(tm[3] or 0)
        if tm[4]:
            h = h % 12 + (12 if tm[4].lower() == "p" else 0)
        return datetime(y, mo, dd, h, mi, sec).isoformat()
    except (ValueError, TypeError):
        return None


def parse(text: str) -> list[dict]:
    """Split an exported chat into messages; continuation lines join the previous message."""
    msgs: list[dict] = []
    for raw in _clean(text).splitlines():
        m = LINE.match(raw.strip())
        if m:
            msgs.append({"sender": m["who"].strip(), "time": f"{m['date']} {m['time']}", "iso": to_iso(m["date"], m["time"]),
                         "text": m["text"], "channel": "whatsapp"})
        elif SYSTEM_START.match(raw.strip()):
            continue  # "Messages and calls are end-to-end encrypted", "X added Y"
        elif msgs and raw.strip():
            msgs[-1]["text"] += "\n" + raw
    return msgs


def is_chat(text: str) -> bool:
    lines = [l for l in _clean(text).splitlines() if l.strip()][:40]
    return sum(bool(LINE.match(l.strip())) for l in lines) >= 2


def _transcribe_one(audio: bytes, name: str) -> tuple[str | None, str | None]:
    t = llm.transcriber()
    if t is None:
        return None, "missing_provider"
    try:
        heard = hinglish.romanize_voice(t(audio, name).strip())
        return (heard or None), (None if heard else "empty transcript")
    except llm.LLMError as e:
        return None, str(e)


def _transcribe(audio: bytes, name: str) -> str | None:
    return _transcribe_one(audio, name)[0]


def from_upload(filename: str, data: bytes) -> tuple[str, dict[str, bytes]]:
    """Return the chat text and any audio/image media files from a .txt or a WhatsApp 'export with media' .zip."""
    if filename.lower().endswith(".zip") or data[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise ValueError("That .zip file could not be opened") from e
        txts = [n for n in z.namelist() if n.lower().endswith(".txt")]
        if not txts:
            raise ValueError("No chat .txt file inside the .zip. In WhatsApp use More > Export chat.")
        main = next((n for n in txts if "chat" in n.lower()), txts[0])
        text = z.read(main).decode("utf-8", errors="replace")
        media = {}
        allowed = AUDIO_EXT + tuple(IMAGE_MIME)
        for info in z.infolist():
            base = info.filename.rsplit("/", 1)[-1]
            if base.lower().endswith(allowed) and info.file_size <= MAX_AUDIO_BYTES and len(media) < 50:
                media[base] = z.read(info)
        return text, media
    return data.decode("utf-8", errors="replace"), {}


def review_chat(text: str, client: str | None = None, audio: dict[str, bytes] | None = None,
                use_llm: bool = False) -> ChatResponse:
    msgs = parse(text)
    if not msgs:
        raise ValueError("No WhatsApp messages found. Export the chat from WhatsApp (More > Export chat) and upload the file.")
    audio = audio or {}
    audio_lc = {k.lower(): v for k, v in audio.items()}
    voice_done = voice_skipped = img_done = img_skipped = 0
    voice_errs: list[str] = []
    for m in msgs:
        a = ATTACHED.search(m["text"])
        name = a and _clean((a["a"] or a["b"])).strip()
        m["kind"] = "text"
        ext = ("." + name.lower().rsplit(".", 1)[-1]) if name and "." in name else ""
        if name and ext in AUDIO_EXT:
            m["kind"] = "voice"
            heard, err = None, None
            raw_audio = audio.get(name) if name in audio else audio_lc.get(name.lower())
            if raw_audio is not None and voice_done < MAX_VOICE_NOTES:
                heard, err = _transcribe_one(raw_audio, name)
            if heard:
                voice_done += 1
                m["text"] = heard
            else:
                voice_skipped += 1
                if err and err != "missing_provider" and err not in voice_errs:
                    voice_errs.append(err)
                m["text"] = ""
        elif name and ext in IMAGE_MIME:
            raw_img = audio.get(name) if name in audio else audio_lc.get(name.lower())
            if raw_img is not None and llm.ocr_available() and img_done < MAX_CHAT_IMAGES:
                try:
                    ocr_txt = hinglish.romanize_voice(llm.ocr(raw_img, IMAGE_MIME[ext]).strip())
                except llm.LLMError:
                    ocr_txt = ""
                if ocr_txt:
                    m["kind"] = "image"
                    m["text"] = ocr_txt
                    img_done += 1
                else:
                    img_skipped += 1
                    m["text"] = ""
            else:
                if raw_img is not None:
                    img_skipped += 1
                m["text"] = ""
        elif name or MEDIA_OMITTED.match(m["text"]):
            m["text"] = ""

    notes = []
    if voice_done:
        notes.append(f"{voice_done} voice note(s) transcribed by AI. Check quotes from voice notes against the audio.")
    if img_done:
        notes.append(f"{img_done} screenshot(s) read by AI. Check quotes against the image.")
    if img_skipped:
        notes.append(f"{img_skipped} screenshot(s) skipped" + ("" if llm.ocr_available() else ": image OCR needs an AI vision model"))
    if voice_skipped:
        if llm.transcriber() is None:
            why = ": voice notes need an AI provider with speech-to-text (Groq, OpenAI, or Gemini)"
        elif voice_errs:
            why = f" ({'; '.join(voice_errs[:2])})"
        elif not audio:
            why = "; export the chat 'with media' to include them"
        else:
            why = ""
        notes.append(f"{voice_skipped} voice note(s) skipped{why}")
    return review_messages(msgs, client=client, use_llm=use_llm, notes=notes)


def review_voice(filename: str, data: bytes, *, use_llm: bool = False) -> DocumentResponse:
    """Transcribe a standalone voice note (.opus/.ogg/.m4a/.mp3/.wav) in English/Hinglish and review it."""
    name = filename.strip() or "voice.opus"
    if not name.lower().endswith(AUDIO_EXT):
        raise ValueError(f"Unsupported audio file. Try {', '.join(AUDIO_EXT)}.")
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise ValueError("Voice note is empty or larger than 8 MB.")
    t = llm.transcriber()
    if t is None:
        raise ValueError(
            "Voice-note transcription needs an AI provider (Groq, OpenAI, or Gemini) configured on the server. "
            "Set LLM_PROVIDER and LLM_API_KEY, or use the mic button in the composer for browser dictation."
        )
    heard = hinglish.romanize_voice(t(data, name).strip())
    if not heard:
        raise ValueError("Could not hear clear speech in that voice note.")
    rev = pipeline.review(heard, use_llm=use_llm)
    rev.warnings = ["Voice note transcribed by AI. Check quotes against the audio.", *rev.warnings]
    return DocumentResponse(
        review=rev, kind="voice", filename=name,
        pages=[DocPage(n=1, label="Voice note", start=0, end=len(rev.original))], ocr=False,
    )


def review_messages(msgs: list[dict], client: str | None = None, use_llm: bool = False,
                    notes: list[str] | None = None) -> ChatResponse:
    """Review one conversation: messages with sender, time, text and kind (WhatsApp, email or both)."""
    warnings: list[str] = []
    for m in msgs:
        m.setdefault("kind", "text")
    people: dict[str, int] = {}
    for m in msgs:
        people[m["sender"]] = people.get(m["sender"], 0) + 1
    if client and client not in people:
        raise ValueError(f"No messages from {client!r} in this chat")
    if not client:  # the client is whoever's messages describe the most requirements
        client = max(people, key=lambda p: (len(pipeline.review("\n".join(m["text"] for m in msgs if m["sender"] == p) or "-").items), people[p]))

    # Join the client's messages; remember where each one sits in the joined text.
    parts, spans, pos = [], [], 0
    for i, m in enumerate(msgs):
        if m["sender"] != client or not m["text"].strip():
            continue
        t = m["text"].strip()
        parts.append(t)
        spans.append((i, pos, pos + len(t)))
        pos += len(t) + 2
    joined = "\n\n".join(parts)
    if not joined:
        hint = f" ({'; '.join(notes)})" if notes else ""
        raise ValueError(f"{client} sent no text messages{hint}")

    items, vague, w, mode = pipeline._extract(joined, use_llm, None)
    warnings += w

    def msg_of(it: Item) -> int:
        start = it.value_span.start if it.value_span else (it.evidence.start if it.evidence else 0)
        return next((i for i, a, b in spans if a <= start < b + 2), -1)

    items, superseded = _latest_wins(items, msg_of)
    review = pipeline._finish(joined, items, vague, warnings, mode)
    review.warnings += notes or []

    messages = []
    for i, m in enumerate(msgs):
        sp = next(((a, b) for j, a, b in spans if j == i), (None, None))
        messages.append(ChatMessage(i=i, sender=m["sender"], time=m["time"], text=m["text"], kind=m["kind"],
                                    from_client=m["sender"] == client, start=sp[0], end=sp[1],
                                    iso=m.get("iso"), channel=m.get("channel", "whatsapp")))
    item_msg = {it.id: msg_of(it) for it in review.items}
    return ChatResponse(review=review, client=client, participants=sorted(people, key=lambda p: -people[p]),
                        messages=messages, item_message=item_msg, superseded=superseded)


def _latest_wins(items: list[Item], msg_of) -> tuple[list[Item], list[Superseded]]:
    """When the client changes their mind, keep the newest statement for each field."""
    out, dropped = [], []
    by_slot: dict[str, list[Item]] = {}
    for it in items:
        by_slot.setdefault(it.slot, []).append(it)
    for slot, its in by_slot.items():
        newest = max(msg_of(i) for i in its)
        confirmed_msgs = [msg_of(i) for i in its if i.status == Status.confirmed]
        for it in its:
            mi, why = msg_of(it), None
            if slot in SINGLE and confirmed_msgs and mi < max(confirmed_msgs):
                why = "Replaced by a later message"
            elif slot in SINGLE and not confirmed_msgs and mi < newest:
                why = "Replaced by a later message"
            elif slot in ("features", "pages"):
                later = [j for j in its if msg_of(j) > mi and j.value.lower() == it.value.lower()]
                if later:
                    why = "Changed in a later message" if any(j.excluded != it.excluded for j in later) else "Repeated later"
            elif slot not in SINGLE and it.status != Status.confirmed and any(msg_of(j) > mi and j.status == Status.confirmed for j in its):
                why = "Answered in a later message"
            if why:
                dropped.append(Superseded(slot=slot, label=SLOT_BY_KEY[slot].label, value=it.value,
                                          message=mi, reason=why))
            else:
                out.append(it)
    return out, dropped
