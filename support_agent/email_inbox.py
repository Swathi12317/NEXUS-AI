"""Optional IMAP inbox ingestion for real incoming support emails."""
from __future__ import annotations

import imaplib
import os
import ssl
from email import message_from_bytes
from email.policy import default
from typing import Any

from .ingest import parse_raw_email


def imap_configured() -> bool:
    required = ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD")
    return (
        os.getenv("ENABLE_EMAIL_INGESTION", "false").strip().lower() in {"1", "true", "yes", "on"}
        and all(os.getenv(key, "").strip() for key in required)
    )


def sync_inbox(agent, max_messages: int = 20) -> dict[str, Any]:
    """Fetch unseen messages, ingest each once, and mark Seen only after persistence."""
    if not imap_configured():
        raise RuntimeError("IMAP ingestion is disabled or incomplete; configure IMAP_* and ENABLE_EMAIL_INGESTION.")
    max_messages = max(1, min(int(max_messages), 100))
    host = os.environ["IMAP_HOST"].strip()
    port = int(os.getenv("IMAP_PORT", "993"))
    username = os.environ["IMAP_USER"].strip()
    password = os.environ["IMAP_PASSWORD"]
    mailbox = os.getenv("IMAP_MAILBOX", "INBOX")
    timeout = float(os.getenv("IMAP_TIMEOUT_SECONDS", "20"))
    client = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=timeout)
    results = {"fetched": 0, "ingested": 0, "skipped": 0, "failed": 0, "tickets": [], "errors": []}
    try:
        client.login(username, password)
        typ, _ = client.select(mailbox)
        if typ != "OK":
            raise RuntimeError(f"Could not select IMAP mailbox {mailbox!r}")
        typ, data = client.search(None, "UNSEEN")
        if typ != "OK":
            raise RuntimeError("IMAP search for unseen messages failed")
        ids = (data[0] or b"").split()[-max_messages:]
        results["fetched"] = len(ids)
        for msg_num in ids:
            try:
                typ, parts = client.fetch(msg_num, "(RFC822)")
                if typ != "OK" or not parts or not isinstance(parts[0], tuple):
                    raise RuntimeError("Could not fetch message content")
                raw = parts[0][1]
                msg = message_from_bytes(raw, policy=default)
                message_id = str(msg.get("Message-ID", "")).strip()
                if not message_id:
                    # Stable fallback based on message bytes if a sender omitted Message-ID.
                    import hashlib
                    message_id = "sha256:" + hashlib.sha256(raw).hexdigest()
                if agent.db.email_message_seen(message_id):
                    client.store(msg_num, "+FLAGS", "\\Seen")
                    results["skipped"] += 1
                    continue
                payload = parse_raw_email(raw.decode("utf-8", errors="replace"))
                payload["customer_tier"] = "Standard"  # Replace with CRM lookup in production.
                ticket = agent.process(payload)
                agent.db.record_email_message(message_id, ticket["ticket_id"])
                client.store(msg_num, "+FLAGS", "\\Seen")
                results["ingested"] += 1
                results["tickets"].append({"message_id": message_id, "ticket_id": ticket["ticket_id"],
                                           "exact_resubmission": ticket.get("exact_resubmission", False)})
            except Exception as exc:
                results["failed"] += 1
                results["errors"].append(f"{type(exc).__name__}: {str(exc)[:180]}")
                # Leave failed messages UNSEEN for a later retry.
        return results
    finally:
        try:
            client.logout()
        except Exception:
            pass
