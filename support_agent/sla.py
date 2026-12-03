"""SLA helpers: human-readable durations, due times and live SLA status."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional


def humanize_minutes(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour{'s' if hours != 1 else ''}"
    return f"{minutes // 60}h {minutes % 60}m"


def parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def due_at(created: datetime, minutes: int) -> datetime:
    return created + timedelta(minutes=minutes)


def sla_status(ticket: dict, now: Optional[datetime] = None) -> dict:
    """Return {state, label, remaining_minutes}. state: met|met_late|breached|at_risk|on_track|linked|n/a."""
    now = now or datetime.now(timezone.utc)
    if ticket.get("duplicate_of"):
        return {"state": "linked", "label": f"Tracked on {ticket['duplicate_of']}", "remaining_minutes": None}
    due = parse_iso(ticket.get("sla_due_at"))
    if due is None:
        return {"state": "n/a", "label": "No SLA", "remaining_minutes": None}
    responded = parse_iso(ticket.get("first_response_at"))
    if responded:
        if responded <= due:
            return {"state": "met", "label": "SLA met", "remaining_minutes": None}
        late = int((responded - due).total_seconds() // 60)
        return {"state": "met_late", "label": f"Responded {late} min late", "remaining_minutes": None}
    remaining = (due - now).total_seconds() / 60
    if remaining <= 0:
        return {"state": "breached", "label": f"BREACHED {humanize_minutes(int(-remaining) or 1)} ago",
                "remaining_minutes": remaining}
    window = ticket.get("sla_minutes") or 1
    state = "at_risk" if remaining <= 0.25 * window else "on_track"
    return {"state": state, "label": f"{humanize_minutes(max(1, int(remaining)))} left", "remaining_minutes": remaining}
