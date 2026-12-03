"""Optional REST API (mock Zendesk/Freshdesk-style) over the same agent.

Run:  uvicorn api:app --reload --port 8000     (needs requirements-dev.txt)
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from support_agent import SupportTicketAgent, ValidationError
from support_agent.ingest import parse_raw_email
from support_agent.email_delivery import smtp_configured, send_acknowledgement
from support_agent.email_inbox import imap_configured, sync_inbox

app = FastAPI(title="NEXUS AI Support Operations API", version="2.5.6")
agent = SupportTicketAgent()


class RawEmailIn(BaseModel):
    raw_email: str = Field(..., min_length=1, description="Raw email including From, Subject, Date headers and body")
    customer_tier: Optional[str] = Field("Standard", description="CRM-supplied tier: Standard | Premium | Enterprise | VIP")


class TicketIn(BaseModel):
    customer_name: Optional[str] = Field(None, examples=["Asha Verma"])
    customer_email: Optional[str] = Field(None, examples=["asha@example.com"])
    message: Optional[str] = Field(None, examples=["I was charged twice for order #123."])
    customer_tier: Optional[str] = Field(None, description="Standard | Premium | Enterprise | VIP")
    channel: Optional[str] = Field(None, description="Email | Web Form")
    timestamp: Optional[str] = Field(None, description="ISO-8601; defaults to now")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "sentiment_engine": agent.sentiment.method, "tickets": len(agent.list_tickets())}


@app.post("/tickets", status_code=201)
def create_ticket(body: TicketIn) -> dict:
    try:
        return agent.process(body.model_dump())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors)


@app.get("/tickets")
def list_tickets(limit: int = 100) -> list:
    return agent.list_tickets(limit=max(1, min(limit, 1000)))


@app.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: str) -> dict:
    ticket = agent.get_ticket(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="ticket not found")
    return ticket


@app.get("/email-delivery/status")
def email_delivery_status() -> dict:
    """Report outbound SMTP and inbound IMAP configuration without exposing credentials."""
    return {
        "outbound_enabled": smtp_configured(),
        "outbound_provider": "SMTP" if smtp_configured() else "mock_outbox",
        "inbound_enabled": imap_configured(),
        "inbound_provider": "IMAP" if imap_configured() else "manual_email_ingestion",
    }


@app.post("/ingest/email/inbox/sync")
def sync_email_inbox(max_messages: int = 20) -> dict:
    """Fetch unseen emails from the configured IMAP inbox and create tickets once."""
    if not imap_configured():
        raise HTTPException(status_code=503, detail="IMAP ingestion is not configured; see .env.example")
    try:
        return sync_inbox(agent, max_messages=max_messages)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Inbox sync failed: {type(exc).__name__}: {str(exc)[:180]}")


@app.get("/acknowledgements")
def list_acknowledgements(limit: int = 100) -> list:
    """Return acknowledgement delivery attempts and their status."""
    return agent.db.list_acknowledgements(limit=max(1, min(limit, 1000)))


@app.get("/tickets/{ticket_id}/acknowledgement")
def get_acknowledgement(ticket_id: str) -> dict:
    """Return the acknowledgement delivery record for a ticket."""
    if agent.get_ticket(ticket_id) is None:
        raise HTTPException(status_code=404, detail="ticket not found")
    record = agent.db.get_acknowledgement(ticket_id)
    if record is None:
        raise HTTPException(status_code=404, detail="acknowledgement record not found")
    return record


@app.post("/ingest/email", status_code=201)
def ingest_raw_email(body: RawEmailIn) -> dict:
    """Parse a raw email message and send it through the same classification pipeline."""
    try:
        payload = parse_raw_email(body.raw_email)
        payload["customer_tier"] = body.customer_tier or "Standard"
        return agent.process(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors)


@app.post("/tickets/{ticket_id}/acknowledgement/send")
def retry_acknowledgement(ticket_id: str) -> dict:
    """Attempt delivery now (requires ENABLE_EMAIL_DELIVERY and SMTP credentials)."""
    ticket = agent.get_ticket(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="ticket not found")
    if not smtp_configured():
        raise HTTPException(status_code=503, detail="SMTP delivery is not configured; see .env.example")
    result = send_acknowledgement(
        recipient=ticket.get("customer_email") or "",
        subject=f"[NEXUS AI] We received your support request {ticket_id}",
        body=ticket.get("acknowledgement", ""),
    )
    record = agent.db.update_acknowledgement_delivery(ticket_id, result)
    ack_status = "Sent by SMTP" if result["delivery_status"] == "sent" else "SMTP delivery failed - retry required"
    agent.db.update_ack_status(ticket_id, ack_status)
    return {"ticket_id": ticket_id, "delivery": record}
