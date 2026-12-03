"""Configurable SMTP acknowledgement delivery.

Delivery is disabled by default. Set ENABLE_EMAIL_DELIVERY=true and SMTP_* environment
variables to send real messages. Credentials are never stored in SQLite or logged.
"""
from __future__ import annotations

import os
import smtplib

from dotenv import load_dotenv

load_dotenv()
import ssl
from email.message import EmailMessage
from typing import Any


def smtp_configured() -> bool:
    required = ("SMTP_HOST", "SMTP_FROM", "SMTP_USER", "SMTP_PASSWORD")
    return (
        os.getenv("ENABLE_EMAIL_DELIVERY", "false").strip().lower() in {"1", "true", "yes", "on"}
        and all(os.getenv(key, "").strip() for key in required)
    )


def delivery_mode() -> str:
    return "smtp" if smtp_configured() else "mock"


def send_acknowledgement(recipient: str, subject: str, body: str) -> dict[str, Any]:
    """Send one acknowledgement; return a safe status without leaking SMTP credentials."""
    if not smtp_configured():
        return {"delivery_mode": "mock", "delivery_status": "simulated_queued",
                "error": "Email delivery is disabled or SMTP configuration is incomplete."}
    if not recipient or "@" not in recipient:
        return {"delivery_mode": "smtp", "delivery_status": "failed",
                "error": "A valid customer email address is required."}

    host = os.environ["SMTP_HOST"].strip()
    port = int(os.getenv("SMTP_PORT", "587"))
    sender = os.environ["SMTP_FROM"].strip()
    username = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    use_ssl = os.getenv("SMTP_USE_SSL", "false").strip().lower() in {"1", "true", "yes", "on"}
    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() in {"1", "true", "yes", "on"}
    timeout = float(os.getenv("SMTP_TIMEOUT_SECONDS", "15"))

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl.create_default_context()) as server:
                server.login(username, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=timeout) as server:
                server.ehlo()
                if use_tls:
                    server.starttls(context=ssl.create_default_context())
                    server.ehlo()
                server.login(username, password)
                server.send_message(msg)
        return {"delivery_mode": "smtp", "delivery_status": "sent", "error": None}
    except Exception as exc:
        # Keep the error useful but never include config values or message contents.
        return {"delivery_mode": "smtp", "delivery_status": "failed",
                "error": f"{type(exc).__name__}: {str(exc)[:240]}"}
