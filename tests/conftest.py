import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from support_agent import SupportTicketAgent  # noqa: E402

T0 = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def agent(tmp_path):
    return SupportTicketAgent(db_path=str(tmp_path / "tickets.db"))


@pytest.fixture
def submit(agent):
    """submit(message, minutes=0, email=..., tier=..., channel=...) -> ticket dict."""
    counter = {"n": 0}

    def _submit(message, minutes=0, email=None, tier="Standard", channel="Web Form", name="Test User"):
        counter["n"] += 1
        email = email if email is not None else f"user{counter['n']}@example.com"
        raw = {"customer_name": name, "customer_email": email, "customer_tier": tier, "channel": channel,
               "message": message, "timestamp": (T0 + timedelta(minutes=minutes)).isoformat()}
        return agent.process(raw, now=T0 + timedelta(minutes=minutes + 1))

    return _submit
