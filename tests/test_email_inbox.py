import os
from email.message import EmailMessage

import pytest

from support_agent.email_inbox import imap_configured, sync_inbox
from support_agent.ingest import parse_raw_email


def test_mime_email_parser_extracts_plain_text():
    msg = EmailMessage()
    msg["From"] = "Asha Verma <asha@example.com>"
    msg["Subject"] = "Double charge"
    msg["Date"] = "Wed, 02 Dec 2026 10:00:00 +0000"
    msg.set_content("I was charged twice for order #55.")
    parsed = parse_raw_email(msg.as_string())
    assert parsed["channel"] == "Email"
    assert parsed["customer_name"] == "Asha Verma"
    assert parsed["customer_email"] == "asha@example.com"
    assert "Double charge" in parsed["message"]
    assert "charged twice" in parsed["message"]


def test_imap_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_EMAIL_INGESTION", raising=False)
    assert imap_configured() is False


def test_sync_inbox_ingests_unseen_once_and_marks_seen(monkeypatch):
    from support_agent import SupportTicketAgent
    import support_agent.email_inbox as inbox

    msg = EmailMessage()
    msg["From"] = "Asha Verma <asha@example.com>"
    msg["Subject"] = "Invoice copy"
    msg["Message-ID"] = "<message-123@example.com>"
    msg.set_content("Please send me a copy of my latest invoice.")
    raw = msg.as_bytes()

    class FakeIMAP:
        def __init__(self, *args, **kwargs):
            self.seen = []
        def login(self, *args):
            return "OK", []
        def select(self, mailbox):
            return "OK", []
        def search(self, *args):
            return "OK", [b"1"]
        def fetch(self, msg_num, query):
            return "OK", [(b"1 (RFC822)", raw), b")"]
        def store(self, msg_num, op, flag):
            self.seen.append((msg_num, op, flag))
            return "OK", []
        def logout(self):
            return "BYE", []

    fake = FakeIMAP()
    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", lambda *a, **k: fake)
    monkeypatch.setenv("ENABLE_EMAIL_INGESTION", "true")
    monkeypatch.setenv("IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("IMAP_USER", "agent@example.test")
    monkeypatch.setenv("IMAP_PASSWORD", "not-a-real-secret")

    agent = SupportTicketAgent(db_path=":memory:")
    result = sync_inbox(agent)
    assert result["ingested"] == 1
    assert result["failed"] == 0
    assert result["tickets"][0]["ticket_id"]
    assert fake.seen == [(b"1", "+FLAGS", "\\Seen")]
    assert agent.db.email_message_seen("<message-123@example.com>") is True


def test_sync_inbox_leaves_failed_message_unseen(monkeypatch):
    import support_agent.email_inbox as inbox

    class FakeIMAP:
        def __init__(self, *args, **kwargs):
            self.seen = []
        def login(self, *args): return "OK", []
        def select(self, mailbox): return "OK", []
        def search(self, *args): return "OK", [b"2"]
        def fetch(self, *args): return "NO", []
        def store(self, *args):
            self.seen.append(args)
            return "OK", []
        def logout(self): return "BYE", []

    fake = FakeIMAP()
    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", lambda *a, **k: fake)
    monkeypatch.setenv("ENABLE_EMAIL_INGESTION", "true")
    monkeypatch.setenv("IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("IMAP_USER", "agent@example.test")
    monkeypatch.setenv("IMAP_PASSWORD", "not-a-real-secret")
    result = sync_inbox(object())
    assert result["failed"] == 1
    assert fake.seen == []
