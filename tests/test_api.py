import importlib

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TICKETS_DB_PATH", str(tmp_path / "api.db"))
    import api
    importlib.reload(api)
    return TestClient(api.app)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_create_and_fetch_ticket(client):
    body = {"customer_name": "Asha", "customer_email": "asha@example.com", "customer_tier": "Enterprise",
            "channel": "Email", "message": "I was billed twice for order #55. Please refund Rs 999."}
    r = client.post("/tickets", json=body)
    assert r.status_code == 201
    t = r.json()
    assert t["original_priority"] == "P2" and t["final_priority"] == "P1" and t["vip_elevated"] is True
    assert client.get(f"/tickets/{t['ticket_id']}").json()["ticket_id"] == t["ticket_id"]
    assert len(client.get("/tickets").json()) == 1


def test_validation_error_is_422(client):
    r = client.post("/tickets", json={"customer_email": "bad", "message": ""})
    assert r.status_code == 422
    assert len(r.json()["detail"]) == 2


def test_unknown_ticket_is_404(client):
    assert client.get("/tickets/TKT-NOPE").status_code == 404



def test_acknowledgement_outbox_endpoints(client):
    body = {"customer_name": "Asha", "customer_email": "asha@example.com", "customer_tier": "Standard",
            "channel": "Email", "message": "Could you send my invoice?"}
    created = client.post("/tickets", json=body).json()
    listing = client.get("/acknowledgements")
    assert listing.status_code == 200
    assert listing.json()[0]["ticket_id"] == created["ticket_id"]
    detail = client.get(f"/tickets/{created['ticket_id']}/acknowledgement")
    assert detail.status_code == 200
    assert detail.json()["delivery_mode"] == "mock"
    assert detail.json()["delivery_status"] == "simulated_queued"



def test_raw_email_ingestion_endpoint(client):
    raw = """From: Asha Verma <asha@example.com>
Subject: Double charge on my order
Date: Wed, 02 Dec 2026 10:00:00 +0000

I was charged twice for order #441. Please refund the extra payment."""
    response = client.post("/ingest/email", json={"raw_email": raw, "customer_tier": "Enterprise"})
    assert response.status_code == 201
    ticket = response.json()
    assert ticket["channel"] == "Email"
    assert ticket["customer_email"] == "asha@example.com"
    assert ticket["vip_elevated"] is True
    assert ticket["acknowledgement"]


def test_email_delivery_status_is_safe(client, monkeypatch):
    monkeypatch.setenv("ENABLE_EMAIL_DELIVERY", "false")
    response = client.get("/email-delivery/status")
    assert response.status_code == 200
    assert response.json() == {
        "outbound_enabled": False, "outbound_provider": "mock_outbox",
        "inbound_enabled": False, "inbound_provider": "manual_email_ingestion",
    }


def test_manual_email_send_requires_smtp_configuration(client, monkeypatch):
    monkeypatch.setenv("ENABLE_EMAIL_DELIVERY", "false")
    created = client.post("/tickets", json={"customer_name": "Asha", "customer_email": "asha@example.com",
        "channel": "Email", "message": "Please share my invoice."}).json()
    response = client.post(f"/tickets/{created['ticket_id']}/acknowledgement/send")
    assert response.status_code == 503


def test_inbox_sync_requires_imap_configuration(client, monkeypatch):
    monkeypatch.setenv("ENABLE_EMAIL_INGESTION", "false")
    response = client.post("/ingest/email/inbox/sync")
    assert response.status_code == 503
