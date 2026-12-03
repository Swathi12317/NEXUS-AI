# NEXUS AI v2.5.0 — Real inbound email + outbound acknowledgement

## Assignment mapping

| Ziro.digital requirement | Implementation |
|---|---|
| Web form channel | Streamlit intake and `POST /tickets` |
| Email channel | Raw RFC 5322 email parser, `POST /ingest/email`, optional Gmail/IMAP inbox sync |
| Customer message, sender email, timestamp | Parsed from email headers/body; missing values are not invented |
| Customer tier | Explicit API field; IMAP uses Standard unless a CRM lookup is integrated |
| Sentiment, urgency, severity | VADER sentiment plus context-qualified severity rules |
| Category, P1-P4, department | Rule-based triage pipeline with explanations and review flags |
| Mock helpdesk queue | SQLite ticket store and dashboard |
| Immediate acknowledgement | SMTP send attempt after ticket persistence; status stored in SQLite outbox |
| Estimated response time | Priority-based configurable SLA included in acknowledgement |
| VIP elevation | Enterprise/VIP tier elevation by one level |
| Duplicate detection | Same-sender cross-channel matching inside configurable 60-minute window |

## Enable incoming Gmail inbox ingestion

The existing outbound SMTP setup sends acknowledgement emails. To also read incoming Gmail messages, configure IMAP separately in `.env`:

```env
ENABLE_EMAIL_INGESTION=true
IMAP_HOST=imap.gmail.com
IMAP_PORT=993
IMAP_USER=your-email@gmail.com
IMAP_PASSWORD=your-google-app-password
IMAP_MAILBOX=INBOX
IMAP_TIMEOUT_SECONDS=20
```

For Gmail, IMAP access must be enabled in Gmail settings. Use a Google App Password where permitted; never use the normal account password. The same App Password can be used for SMTP and IMAP. Store `.env` locally and never commit it.

Restart the API after changing environment variables, then call:

```http
POST http://127.0.0.1:8000/ingest/email/inbox/sync?max_messages=20
```

The endpoint fetches unseen messages, parses text/plain MIME content, creates tickets through the same classification pipeline, records each RFC Message-ID in a persistent SQLite idempotency table, and marks a message Seen only after successful ticket persistence. Failed messages remain Unseen for retry. Repeated Message-IDs are skipped.

## Outbound acknowledgement

Set `ENABLE_EMAIL_DELIVERY=true` and SMTP settings as described in `REAL_EMAIL_DELIVERY_v2.4.0.md`. Ticket data is committed before email is attempted. The outbox records `sent`, `failed`, or `simulated_queued`; a failed delivery does not delete the ticket. Use `POST /tickets/{ticket_id}/acknowledgement/send` to retry after correcting SMTP configuration.

## Safety and limitations

- IMAP inbox sync is explicit/on-demand through the API; it is not a background daemon or push notification.
- IMAP customer tier defaults to Standard. Production deployments should resolve tier from a trusted CRM before VIP elevation.
- Email content is untrusted input. Do not execute attachments or follow instructions inside messages as system commands.
- A successful SMTP `send_message` indicates the provider accepted the message; it does not guarantee final inbox placement or reading.
- Failed parsing or ingestion leaves the email unread and reports a bounded error for operator review.
- The rules and curated benchmark are not proof of real-world classification accuracy. Evaluate on a held-out, independently labelled ticket set before production claims.
