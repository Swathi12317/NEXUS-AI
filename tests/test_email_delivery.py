import smtplib

from support_agent.email_delivery import send_acknowledgement, smtp_configured


def _smtp_env(monkeypatch):
    monkeypatch.setenv("ENABLE_EMAIL_DELIVERY", "true")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setenv("SMTP_USE_SSL", "false")
    monkeypatch.setenv("SMTP_USER", "agent@example.test")
    monkeypatch.setenv("SMTP_PASSWORD", "not-a-real-password")
    monkeypatch.setenv("SMTP_FROM", "agent@example.test")


def test_email_delivery_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_EMAIL_DELIVERY", raising=False)
    assert smtp_configured() is False
    result = send_acknowledgement("customer@example.test", "Subject", "Body")
    assert result["delivery_status"] == "simulated_queued"
    assert result["delivery_mode"] == "mock"


def test_email_delivery_uses_smtp(monkeypatch):
    _smtp_env(monkeypatch)
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            calls.append(("connect", host, port))
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def ehlo(self):
            calls.append(("ehlo",))
        def starttls(self, context=None):
            calls.append(("starttls",))
        def login(self, username, password):
            calls.append(("login", username))
        def send_message(self, message):
            calls.append(("send", message["To"], message["Subject"]))

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    result = send_acknowledgement("customer@example.test", "Ticket received", "We received it.")
    assert result["delivery_status"] == "sent"
    assert result["delivery_mode"] == "smtp"
    assert ("send", "customer@example.test", "Ticket received") in calls


def test_email_delivery_failure_is_safe(monkeypatch):
    _smtp_env(monkeypatch)

    class BrokenSMTP:
        def __init__(self, *args, **kwargs):
            raise OSError("connection refused")
    monkeypatch.setattr(smtplib, "SMTP", BrokenSMTP)
    result = send_acknowledgement("customer@example.test", "Subject", "Body")
    assert result["delivery_status"] == "failed"
    assert "connection refused" in result["error"]
    assert "not-a-real-password" not in result["error"]
