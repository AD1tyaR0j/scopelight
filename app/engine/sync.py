"""Conversation sync: one private email address per project, end-to-end encrypted mailbox.

How it works
- The browser creates a project: a random id, an RSA-OAEP key pair (the private key never leaves
  the browser) and a sync key. It registers the public key and a hash of the sync key here.
- Each project gets the address  <local>+<project id>@<domain>  (an inbound email service such as
  Postmark or CloudMailin POSTs mail sent there to /api/inbound/<secret>).
- Only mail sent to that address is accepted. It is cleaned (quoted history removed, forwarded
  threads split into messages), encrypted with the project's public key at once (AES-256-GCM,
  key wrapped with RSA-OAEP-SHA256), and stored as ciphertext. The server cannot read it back.
- The browser fetches, decrypts, saves locally and acknowledges; acknowledged mail is deleted.
- If the server restarted and forgot a project, inbound mail gets a "try again later" status so
  the email service retries; the browser re-registers its project every time it syncs.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PROJECT_ID = re.compile(r"^[a-z0-9]{20,40}$")
MAX_MESSAGES = 500            # waiting in one project's mailbox
MAX_TEXT = 50_000             # characters kept from one email
_lock = threading.Lock()


# ---- configuration ---------------------------------------------------------------
def inbound_address() -> str:
    return os.getenv("INBOUND_ADDRESS", "").strip().lower()   # e.g. 1a2b3c@inbound.postmarkapp.com


def enabled() -> bool:
    return bool(inbound_address() and os.getenv("INBOUND_SECRET"))


def project_address(pid: str) -> str | None:
    base = inbound_address()
    if "@" not in base:
        return None
    local, domain = base.split("@", 1)
    return f"{local.split('+')[0]}+{pid}@{domain}"


def secret_ok(given: str) -> bool:
    want = os.getenv("INBOUND_SECRET", "")
    return bool(want) and hmac.compare_digest(given.encode(), want.encode())


# ---- storage (SQLite; only public keys, key hashes and ciphertext) -------------------------
def _db() -> sqlite3.Connection:
    path = Path(os.getenv("DATA_DIR", "data")) / "sync.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, pubkey TEXT NOT NULL, keyhash TEXT NOT NULL, created REAL)")
    con.execute("CREATE TABLE IF NOT EXISTS mail (id TEXT, project TEXT, received REAL, blob TEXT, PRIMARY KEY (project, id))")
    return con


def register(pid: str, pubkey_b64: str, keyhash: str) -> None:
    if not PROJECT_ID.match(pid):
        raise ValueError("bad project id")
    try:
        key = serialization.load_der_public_key(base64.b64decode(pubkey_b64))
    except Exception as e:  # malformed key
        raise ValueError("bad public key") from e
    if not isinstance(key, rsa.RSAPublicKey) or key.key_size < 2048:
        raise ValueError("public key must be RSA, 2048 bits or more")
    if not re.fullmatch(r"[0-9a-f]{64}", keyhash):
        raise ValueError("bad key hash")
    with _lock, _db() as con:
        row = con.execute("SELECT keyhash, pubkey FROM projects WHERE id=?", (pid,)).fetchone()
        if row and (row[0] != keyhash or row[1] != pubkey_b64):
            raise PermissionError("this project id belongs to another key")
        if not row:
            con.execute("INSERT INTO projects VALUES (?,?,?,?)", (pid, pubkey_b64, keyhash, time.time()))


def _auth(con: sqlite3.Connection, pid: str, sync_key: str) -> None:
    row = con.execute("SELECT keyhash FROM projects WHERE id=?", (pid,)).fetchone()
    if not row:
        raise LookupError("unknown project")
    if not hmac.compare_digest(row[0], hashlib.sha256(sync_key.encode()).hexdigest()):
        raise PermissionError("wrong sync key")


def fetch(pid: str, sync_key: str) -> list[dict]:
    with _lock, _db() as con:
        _auth(con, pid, sync_key)
        rows = con.execute("SELECT id, received, blob FROM mail WHERE project=? ORDER BY received", (pid,)).fetchall()
    return [{"id": i, "received": r, "envelope": json.loads(b)} for i, r, b in rows]


def ack(pid: str, sync_key: str, ids: list[str]) -> int:
    with _lock, _db() as con:
        _auth(con, pid, sync_key)
        cur = con.executemany("DELETE FROM mail WHERE project=? AND id=?", [(pid, i) for i in ids[:MAX_MESSAGES]])
        return cur.rowcount


def delete_project(pid: str, sync_key: str) -> None:
    with _lock, _db() as con:
        _auth(con, pid, sync_key)
        con.execute("DELETE FROM mail WHERE project=?", (pid,))
        con.execute("DELETE FROM projects WHERE id=?", (pid,))


# ---- encryption --------------------------------------------------------------------
def seal(pubkey_b64: str, payload: dict) -> dict:
    """AES-256-GCM for the message, RSA-OAEP-SHA256 for the AES key (Web Crypto compatible)."""
    key = serialization.load_der_public_key(base64.b64decode(pubkey_b64))
    aes, iv = AESGCM.generate_key(bit_length=256), secrets.token_bytes(12)
    ct = AESGCM(aes).encrypt(iv, json.dumps(payload, ensure_ascii=False).encode(), None)
    wrapped = key.encrypt(aes, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    b = lambda x: base64.b64encode(x).decode()  # noqa: E731
    return {"v": 1, "k": b(wrapped), "iv": b(iv), "ct": b(ct)}


# ---- inbound email -----------------------------------------------------------------
QUOTE_START = re.compile(
    r"^(?:On .{4,200}wrote:\s*$|-{2,}\s*Original Message\s*-{2,}|_{10,}\s*$|From: .+\n(?:Sent|Date): .+\n(?:To|Subject): )",
    re.M | re.I)
FWD = re.compile(r"^-{4,}\s*Forwarded message\s*-{4,}\s*$|^Begin forwarded message:\s*$", re.M | re.I)
FWD_HEAD = re.compile(r"^(From|Date|Sent|Subject|To|Cc):\s*(.*)$", re.I)
SIGNATURE = re.compile(r"^(?:-- ?|Sent from my \w+.*)$", re.M)


def clean_body(text: str) -> str:
    """Keep what this email says; drop quoted history and signatures."""
    text = text.replace("\r\n", "\n")
    m = QUOTE_START.search(text)
    if m:
        text = text[: m.start()]
    text = "\n".join(l for l in text.split("\n") if not l.lstrip().startswith(">"))
    m = SIGNATURE.search(text)
    if m:
        text = text[: m.start()]
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:MAX_TEXT]


def _who(raw: str) -> tuple[str, str]:
    name, addr = parseaddr(raw or "")
    return (name or addr.split("@")[0] or "Unknown").strip().strip('"'), addr.lower()


def _iso(raw: str | None) -> str | None:
    try:
        return parsedate_to_datetime(raw).isoformat() if raw else None
    except (TypeError, ValueError):
        return None


def split_forwarded(sender: str, email: str, date: str | None, body: str) -> list[dict]:
    """A forwarded email (or 'forward all') becomes one message per original sender."""
    body = body.replace("\r\n", "\n")
    parts = FWD.split(body)
    out = []
    own = clean_body(parts[0])
    if own:
        out.append({"sender": sender, "email": email, "iso": date, "text": own, "forwarder": len(parts) > 1})
    for chunk in parts[1:]:
        lines, head = chunk.strip("\n").split("\n"), {}
        i = 0
        while i < len(lines) and (FWD_HEAD.match(lines[i]) or not lines[i].strip()) and i < 12:
            m = FWD_HEAD.match(lines[i])
            if m:
                head[m[1].lower()] = m[2].strip()
            i += 1
        name, addr = _who(head.get("from", ""))
        when = head.get("date") or head.get("sent")
        iso = _iso(when) or _loose_date(when)
        text = clean_body("\n".join(lines[i:]))
        if text:
            out.append({"sender": name, "email": addr, "iso": iso, "text": text, "forwarded": True})
    return out


def _loose_date(s: str | None) -> str | None:
    """'Thu, Dec 4, 2026 at 10:15 AM' (Gmail forward header) -> ISO."""
    if not s:
        return None
    from datetime import datetime
    t = re.sub(r"\s+at\s+", " ", s.replace(" ", " ")).strip()
    for fmt in ("%a, %b %d, %Y %I:%M %p", "%A, %B %d, %Y %I:%M %p", "%d %B %Y %H:%M", "%b %d, %Y %I:%M %p"):
        try:
            return datetime.strptime(t, fmt).isoformat()
        except ValueError:
            continue
    return None


def _hdr(headers: dict, key: str) -> str:
    v = headers.get(key, "")
    if isinstance(v, list):
        return ", ".join(str(x) for x in v if x)
    return str(v or "")


def normalize(payload: dict) -> dict:
    """Postmark, CloudMailin (JSON) or a simple {from, to, subject, text, date} payload."""
    if "FromFull" in payload or "TextBody" in payload:                       # Postmark
        hdr_vals = [str(x.get("Value", "")) for x in payload.get("Headers", [])
                    if isinstance(x, dict) and str(x.get("Name", "")).lower() in ("delivered-to", "x-original-to", "x-forwarded-to")]
        to = ([payload.get("OriginalRecipient", "")]
              + [r.get("Email", "") for r in payload.get("ToFull", []) + payload.get("CcFull", []) + payload.get("BccFull", [])]
              + [a for _, a in getaddresses(hdr_vals)])
        return {"from": payload.get("From", ""), "to": to, "subject": payload.get("Subject", ""),
                "text": payload.get("TextBody") or _strip_html(payload.get("HtmlBody", "")),
                "date": payload.get("Date"), "message_id": payload.get("MessageID", ""),
                "tag": payload.get("MailboxHash", ""),
                "attachments": [a.get("Name", "") for a in payload.get("Attachments", [])]}
    if "envelope" in payload and "headers" in payload:                          # CloudMailin JSON
        h = {k.lower(): v for k, v in payload["headers"].items()}
        env = payload.get("envelope") or {}
        recips = env.get("recipients") or []
        if isinstance(recips, str):
            recips = [recips]
        addr_headers = [_hdr(h, k) for k in ("to", "cc", "delivered-to", "x-original-to", "x-forwarded-to", "resent-to")]
        to = [env.get("to", "")] + list(recips) + [a for _, a in getaddresses(addr_headers)]
        return {"from": _hdr(h, "from"), "to": to, "subject": _hdr(h, "subject"),
                "text": payload.get("plain") or _strip_html(payload.get("html") or ""),
                "date": _hdr(h, "date") or None, "message_id": _hdr(h, "message_id") or _hdr(h, "message-id"), "tag": "",
                "attachments": [a.get("file_name", "") for a in payload.get("attachments", [])]}
    to = payload.get("to", [])
    return {"from": payload.get("from", ""), "to": to if isinstance(to, list) else [to], "subject": payload.get("subject", ""),
            "text": payload.get("text", ""), "date": payload.get("date"), "message_id": payload.get("message_id", ""),
            "tag": "", "attachments": []}


def _strip_html(html: str) -> str:
    html = re.sub(r"(?is)<(script|style).*?</\1>", "", html)
    html = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", html)
    return re.sub(r"<[^>]+>", "", html)


def project_of(mail: dict) -> str | None:
    """The project id from the plus tag of the address the mail was sent to."""
    base = inbound_address()
    local, _, domain = base.partition("@")
    local = local.split("+")[0]
    cands = [mail.get("tag", "")] + [
        a.lower().split("@")[0].split("+", 1)[1] for a in mail.get("to", [])
        if a and "+" in a.split("@")[0] and a.lower().endswith("@" + domain) and a.lower().startswith(local + "+")]
    return next((c for c in cands if c and PROJECT_ID.match(c)), None)


def receive(payload: dict) -> tuple[str, str | None]:
    """Store an inbound email for its project. Returns (status, project id)."""
    mail = normalize(payload)
    pid = project_of(mail)
    if not pid:
        return "ignored", None
    with _lock, _db() as con:
        row = con.execute("SELECT pubkey FROM projects WHERE id=?", (pid,)).fetchone()
        if not row:
            return "unknown", pid      # the caller answers "try later": the browser re-registers on its next sync
        if con.execute("SELECT COUNT(*) FROM mail WHERE project=?", (pid,)).fetchone()[0] >= MAX_MESSAGES:
            return "full", pid
        name, addr = _who(mail["from"])
        date = _iso(mail.get("date")) or time.strftime("%Y-%m-%dT%H:%M:%S")
        body = {"subject": mail.get("subject", "")[:300], "from": name, "email": addr, "date": date,
                "messages": split_forwarded(name, addr, date, mail.get("text") or ""),
                "attachments": [a for a in mail.get("attachments", []) if a][:20]}
        mid = hashlib.sha256((mail.get("message_id") or json.dumps(body, sort_keys=True)).encode()).hexdigest()[:32]
        con.execute("INSERT OR IGNORE INTO mail VALUES (?,?,?,?)", (mid, pid, time.time(), json.dumps(seal(row[0], body))))
    return "stored", pid
