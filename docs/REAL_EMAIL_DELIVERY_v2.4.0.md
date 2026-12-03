# NEXUS AI v2.4.0 — Real acknowledgement email delivery

NEXUS AI can now send customer acknowledgement emails through SMTP. Delivery is
**disabled by default**; without explicit configuration, acknowledgements continue
to be recorded as `mock / simulated_queued`.

## Configure Gmail SMTP

1. Enable 2-Step Verification on the sending Google account.
2. Create a Google App Password. Do not use your normal Gmail password.
3. Copy `.env.example` to `.env` and set:
   - `ENABLE_EMAIL_DELIVERY=true`
   - `SMTP_HOST=smtp.gmail.com`
   - `SMTP_PORT=587`
   - `SMTP_USE_TLS=true`
   - `SMTP_USER` and `SMTP_FROM` to the sending Gmail address
   - `SMTP_PASSWORD` to the Google App Password
4. Keep `.env` private. It is ignored by Git and must never be committed.
5. Restart the API/Streamlit process after changing environment variables.

For other providers, use the SMTP host, port, TLS mode and credentials supplied
by that provider. Port 465 generally uses `SMTP_USE_SSL=true` and
`SMTP_USE_TLS=false`; port 587 generally uses STARTTLS.

## What happens

- Ticket is saved first.
- If SMTP is enabled and configured, NEXUS AI attempts to email the generated
  acknowledgement to the customer's `customer_email`.
- The SQLite outbox records `sent` or `failed`, delivery mode, attempt count,
  timestamp and a safe error summary.
- If SMTP is not configured, the outbox records `simulated_queued`.
- A failed email does not delete or roll back the ticket.
- `POST /tickets/{ticket_id}/acknowledgement/send` retries a failed/pending
  acknowledgement after SMTP has been configured.
- `GET /email-delivery/status` reports whether SMTP is enabled without exposing secrets.

## Verify

1. Start the app with `.env` values loaded in the shell (or your deployment's
   environment-variable settings).
2. Submit a ticket with a real customer email address.
3. Check `GET /tickets/{ticket_id}/acknowledgement` or `GET /acknowledgements`.
4. Confirm `delivery_mode=smtp` and `delivery_status=sent`; then check the recipient inbox.

This repository does not contain SMTP credentials. A real inbox delivery cannot
be verified until the owner supplies valid provider credentials and tests with
an email address they control.
