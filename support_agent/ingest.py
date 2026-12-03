"""Input validation / normalisation and the email-style ticket parser."""
from __future__ import annotations

import re
from email import message_from_string
from email.policy import default as email_policy
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Optional

from .config import DEFAULT_AGENT, display_tz

VALID_TIERS = ("Standard", "Premium", "Enterprise", "VIP")
VALID_CHANNELS = ("Email", "Web Form")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_HEADER_RE = re.compile(r"^[A-Za-z-]+:\s", re.M)


class ValidationError(ValueError):
    """Raised when a ticket cannot be accepted. ``errors`` lists every problem."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _parse_timestamp(value: Any, now: datetime, tz: timezone) -> tuple[Optional[datetime], Optional[str]]:
    if value in (None, ""):
        return None, None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return None, f"timestamp '{value}' is not a valid ISO-8601 date/time"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    dt = dt.astimezone(timezone.utc)
    if dt > now + timedelta(minutes=10):
        return None, "timestamp is in the future"
    return dt, None


def normalize_ticket(raw: dict, now: datetime, cfg: Optional[dict] = None) -> dict:
    """Validate raw input and return a clean dict. Never invents customer details."""
    cfg = cfg or DEFAULT_AGENT
    errors: list[str] = []
    notes: list[str] = []

    message = (raw.get("message") or "").strip()
    if not message:
        errors.append("message is required")
    elif len(message) > cfg["limits"]["max_message_chars"]:
        errors.append(f"message exceeds {cfg['limits']['max_message_chars']} characters")

    name = (raw.get("customer_name") or "").strip() or None
    if not name:
        notes.append("Customer name not provided")

    email = (raw.get("customer_email") or "").strip().lower() or None
    if email and not _EMAIL_RE.match(email):
        errors.append(f"customer_email '{email}' is not a valid email address")
        email = None
    elif not email:
        notes.append("Customer email not provided - customer cannot be contacted or matched for duplicates")

    tier_raw = (raw.get("customer_tier") or "").strip()
    tier = "Standard"
    if tier_raw:
        match = next((t for t in VALID_TIERS if t.lower() == tier_raw.lower()), None)
        if match:
            tier = match
        else:
            errors.append(f"customer_tier '{tier_raw}' must be one of {', '.join(VALID_TIERS)}")
    else:
        notes.append("Customer tier not provided - treated as Standard (no VIP escalation)")

    channel_raw = (raw.get("channel") or "").strip()
    channel = "Web Form"
    if channel_raw:
        match = next((c for c in VALID_CHANNELS if c.lower().replace(" ", "") == channel_raw.lower().replace(" ", "")), None)
        if match:
            channel = match
        else:
            errors.append(f"channel '{channel_raw}' must be one of {', '.join(VALID_CHANNELS)}")
    else:
        notes.append("Channel not provided - recorded as Web Form")

    ts, ts_err = _parse_timestamp(raw.get("timestamp"), now, display_tz(cfg))
    if ts_err:
        errors.append(ts_err)
    if ts is None and not ts_err:
        ts = now
        notes.append("Timestamp not provided - ingestion time used")

    if errors:
        raise ValidationError(errors)
    return {
        "customer_name": name, "customer_email": email, "customer_tier": tier, "channel": channel,
        "message": message, "created_at": ts, "data_notes": notes,
        "contact_missing": email is None,
    }


def parse_raw_email(raw_text: str) -> dict:
    """Parse RFC 5322 email, including MIME text/plain parts, into ticket fields."""
    text = (raw_text or "").replace("\\r\\n", "\\n").strip()
    out: dict[str, Any] = {"channel": "Email", "customer_name": None, "customer_email": None,
                           "timestamp": None, "message": text}
    if not text or not _HEADER_RE.match(text):
        return out
    try:
        msg = message_from_string(text, policy=email_policy)
        from_header = str(msg.get("From", ""))
        name, addr = parseaddr(from_header)
        out["customer_name"] = name.strip() or None
        out["customer_email"] = addr.strip() or None
        if msg.get("Date"):
            try:
                out["timestamp"] = parsedate_to_datetime(str(msg.get("Date")))
            except (TypeError, ValueError):
                out["timestamp"] = str(msg.get("Date"))
        subject = str(msg.get("Subject", "")).strip()
        body_parts = []
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_maintype() == "multipart" or part.get_content_disposition() == "attachment":
                    continue
                if part.get_content_type() == "text/plain":
                    try:
                        body_parts.append(part.get_content())
                    except (LookupError, UnicodeDecodeError):
                        payload = part.get_payload(decode=True) or b""
                        body_parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
        else:
            try:
                body_parts.append(msg.get_content())
            except (LookupError, UnicodeDecodeError):
                payload = msg.get_payload(decode=True) or b""
                body_parts.append(payload.decode(msg.get_content_charset() or "utf-8", errors="replace"))
        body = "\\n".join(str(x).strip() for x in body_parts if str(x).strip()).strip()
        out["message"] = f"{subject}. {body}".strip(". ").strip() if subject and body else (body or subject or text)
        return out
    except Exception:
        # Keep malformed email available for safe human review rather than crashing parser.
        return out
