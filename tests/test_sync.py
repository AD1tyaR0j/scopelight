"""Conversation sync: registration, encrypted inbound mail, fetch/ack, email cleanup."""
import base64
import hashlib
import json

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient

from app.engine import sync

PID = "abcdefghijklmnopqrstuvwxyz"
KEY = "s" * 40


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("INBOUND_ADDRESS", "hook123@inbound.postmarkapp.com")
    monkeypatch.setenv("INBOUND_SECRET", "topsecret")
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = base64.b64encode(priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
    from app.main import app
    return TestClient(app), priv, pub


def open_env(priv, e):
    aes = priv.decrypt(base64.b64decode(e["k"]), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    return json.loads(AESGCM(aes).decrypt(base64.b64decode(e["iv"]), base64.b64decode(e["ct"]), None))


def postmark(to, text, frm="Meera Shah <meera@client.in>", mid="<m1@x>"):
    return {"From": frm, "FromFull": {"Email": "meera@client.in"}, "ToFull": [{"Email": to}], "OriginalRecipient": to,
            "Subject": "Website", "TextBody": text, "Date": "Thu, 04 Dec 2026 10:15:00 +0530", "MessageID": mid,
            "MailboxHash": to.split("+")[1].split("@")[0] if "+" in to else ""}


def register(c, pub):
    r = c.post("/api/sync/projects", json={"id": PID, "public_key": pub, "key_hash": hashlib.sha256(KEY.encode()).hexdigest()})
    assert r.status_code == 200
    return r.json()["address"]


def test_full_flow_is_encrypted_and_deleted_after_ack(env):
    c, priv, pub = env
    addr = register(c, pub)
    assert addr == f"hook123+{PID}@inbound.postmarkapp.com"
    body = "Budget is Rs. 40,000.\n\nOn Wed, Dec 3, 2026 at 9:00 AM You <me@x.in> wrote:\n> old quoted text\n"
    assert c.post("/api/inbound/topsecret", json=postmark(addr, body)).json()["status"] == "stored"
    # what the server keeps is ciphertext only
    raw = (sync._db().execute("SELECT blob FROM mail").fetchone()[0])
    assert "40,000" not in raw and "Meera" not in raw
    msgs = c.post(f"/api/sync/projects/{PID}/fetch", json={"sync_key": KEY}).json()["messages"]
    mail = open_env(priv, msgs[0]["envelope"])
    assert mail["messages"][0]["text"] == "Budget is Rs. 40,000." and mail["from"] == "Meera Shah"
    assert c.post(f"/api/sync/projects/{PID}/ack", json={"sync_key": KEY, "ids": [msgs[0]["id"]]}).json()["deleted"] == 1
    assert c.post(f"/api/sync/projects/{PID}/fetch", json={"sync_key": KEY}).json()["messages"] == []


def test_only_project_mail_is_accepted(env):
    c, _, pub = env
    register(c, pub)
    assert c.post("/api/inbound/wrong", json=postmark("x@y.z", "hi")).status_code == 404
    assert c.post("/api/inbound/topsecret", json=postmark("hook123@inbound.postmarkapp.com", "hi")).json()["status"] == "ignored"
    # unknown project: ask the email service to retry (the browser re-registers on its next sync)
    r = c.post("/api/inbound/topsecret", json=postmark("hook123+zzzzzzzzzzzzzzzzzzzzzzzz@inbound.postmarkapp.com", "hi"))
    assert r.status_code == 503 and r.headers["retry-after"]


def test_keys_and_auth(env):
    c, _, pub = env
    register(c, pub)
    assert c.post(f"/api/sync/projects/{PID}/fetch", json={"sync_key": "x" * 40}).status_code == 403
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
    pub2 = base64.b64encode(other.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
    r = c.post("/api/sync/projects", json={"id": PID, "public_key": pub2, "key_hash": hashlib.sha256(KEY.encode()).hexdigest()})
    assert r.status_code == 409  # nobody can take over a project id
    assert c.post(f"/api/sync/projects/{PID}/delete", json={"sync_key": KEY}).json()["ok"]


def test_forwarded_thread_is_split_by_sender():
    body = ("FYI, see below\n\n---------- Forwarded message ---------\nFrom: Meera Shah <meera@client.in>\n"
            "Date: Thu, Dec 4, 2026 at 10:15 AM\nSubject: Website\nTo: Me <me@x.in>\n\nWe need 5 pages and online booking.\n")
    msgs = sync.split_forwarded("Me", "me@x.in", "2026-12-04T11:00:00", body)
    assert msgs[0]["forwarder"] and msgs[1]["sender"] == "Meera Shah" and msgs[1]["email"] == "meera@client.in"
    assert msgs[1]["iso"] == "2026-12-04T10:15:00" and msgs[1]["text"] == "We need 5 pages and online booking."


def test_clean_body_drops_quotes_and_signature():
    assert sync.clean_body("Yes, launch by 15 March.\n\n-- \nMeera\nCEO") == "Yes, launch by 15 March."
    assert sync.clean_body("Ok\n> earlier\n>> older") == "Ok"


def test_cloudmailin_format(env, monkeypatch):
    monkeypatch.setenv("INBOUND_ADDRESS", "abc@cloudmailin.net")
    m = sync.normalize({"envelope": {"to": f"abc+{PID}@cloudmailin.net"}, "headers": {"From": "A <a@b.c>", "Subject": "s"}, "plain": "hi"})
    assert sync.project_of(m) == PID


def test_conversation_review_merges_channels(env):
    c, _, _ = env
    msgs = [
        {"sender": "Meera", "iso": "2026-12-04T10:00:00", "text": "Need a website. Budget Rs. 30,000.", "channel": "whatsapp"},
        {"sender": "Me", "iso": "2026-12-04T10:05:00", "text": "Sure, what is the deadline?", "channel": "whatsapp"},
        {"sender": "Meera", "iso": "2026-12-05T09:00:00", "text": "Budget is now Rs. 35,000. Launch by 20 January 2027.", "channel": "email"},
    ]
    r = c.post("/api/conversation", json={"messages": msgs, "client": "Meera"}).json()
    vals = {(i["slot"], i["value"]) for i in r["review"]["items"]}
    assert ("budget", "Rs. 35,000") in vals and ("budget", "Rs. 30,000") not in vals
    assert {m["channel"] for m in r["messages"]} == {"whatsapp", "email"}


def test_cloudmailin_bcc_and_forwarded_headers(env, monkeypatch):
    monkeypatch.setenv("INBOUND_ADDRESS", "abc@cloudmailin.net")
    m = sync.normalize({
        "envelope": {"recipients": [f"abc+{PID}@cloudmailin.net"]},
        "headers": {"From": "Client <c@example.com>", "To": "me@studio.in", "Delivered-To": [f"abc+{PID}@cloudmailin.net"]},
        "plain": "Budget Rs. 60,000",
    })
    assert sync.project_of(m) == PID
