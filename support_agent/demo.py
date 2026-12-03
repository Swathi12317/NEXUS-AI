"""Synthetic demo tickets. All names/emails are fictional (example.com) sample data."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

# offset_min is minutes before "now" so SLA countdowns look live in the dashboard.
DEMO_TICKETS = [
    {
        "title": "1. Angry customer threatening legal action",
        "expect": "P1 - Legal and Compliance (legal threat + repeated contact)",
        "offset_min": 13,
        "ticket": {
            "customer_name": "Arjun Rao", "customer_email": "arjun.rao@example.com",
            "customer_tier": "Standard", "channel": "Email",
            "message": (
                "This is the THIRD time I am writing about the same problem. Your company deducted money from my "
                "account and nobody has fixed it. This is completely unacceptable. If I do not get a response "
                "today I will take legal action and contact my lawyer."
            ),
        },
    },
    {
        "title": "2. Enterprise customer reporting a payment failure",
        "expect": "P3 base -> P2 final (Enterprise VIP escalation) - Billing",
        "offset_min": 11,
        "ticket": {
            "customer_name": "Priya Nair", "customer_email": "priya.nair@example.com",
            "customer_tier": "Enterprise", "channel": "Web Form",
            "message": (
                "Our renewal payment failed on the billing portal this morning. The team needs the workspace "
                "active before Monday's product launch, so please look into it."
            ),
        },
    },
    {
        "title": "3. Standard customer asking about an order status",
        "expect": "P4 - General Support (routine status enquiry)",
        "offset_min": 9,
        "ticket": {
            "customer_name": "Meera Iyer", "customer_email": "meera.iyer@example.com",
            "customer_tier": "Standard", "channel": "Web Form",
            "message": "Hi, could you tell me the status of my order #55821? It was supposed to arrive earlier this week.",
        },
    },
    {
        "title": "4. Customer reporting a double charge",
        "expect": "P2 - Billing (double billing, modest amount)",
        "offset_min": 7,
        "ticket": {
            "customer_name": "Karan Shah", "customer_email": "karan.shah@example.com",
            "customer_tier": "Premium", "channel": "Email",
            "message": (
                "Hi team, I was charged twice for my subscription renewal (order #77310). Rs 1,499 was debited two "
                "times from my card. Please refund the extra amount."
            ),
        },
    },
    {
        "title": "5. Same customer, duplicate complaint via another channel",
        "expect": "Linked to ticket 4 as a duplicate - no separate escalation",
        "offset_min": 3,
        "ticket": {
            "customer_name": "Karan Shah", "customer_email": "karan.shah@example.com",
            "customer_tier": "Premium", "channel": "Web Form",
            "message": (
                "Double charge on my renewal order #77310 - Rs 1,499 got deducted two times. I emailed earlier "
                "but have not heard back. Please refund."
            ),
        },
    },
    {
        "title": "6. Ambiguous complaint (safe failure)",
        "expect": "NOT P1/P2 - capped at P3 and flagged for human review",
        "offset_min": 1,
        "ticket": {
            "customer_name": "Sana Khan", "customer_email": "sana.khan@example.com",
            "customer_tier": "Standard", "channel": "Email",
            "message": "I think maybe I was charged twice, not sure - my statement looks odd. Could someone check?",
        },
    },
]


def run_demo(agent, now: Optional[datetime] = None) -> list[dict]:
    """Submit every demo ticket in order and return the processed tickets."""
    now = now or datetime.now(timezone.utc)
    results = []
    for item in DEMO_TICKETS:
        raw = dict(item["ticket"], timestamp=(now - timedelta(minutes=item["offset_min"])).isoformat())
        results.append(agent.process(raw, now=now))
    return results
