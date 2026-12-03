# NEXUS AI v2.5.0

## Assignment-aligned upgrades
- Optional real inbound Gmail/IMAP mailbox sync via `POST /ingest/email/inbox/sync`.
- MIME-aware plain-text email parsing for incoming messages.
- Persistent Message-ID deduplication to avoid reprocessing the same email.
- Unseen messages are marked read only after successful ingestion; failed messages remain unread for retry.
- Outbound SMTP acknowledgement delivery status is reflected in both the ticket record and SQLite outbox.
- Retry endpoint updates ticket acknowledgement state.
- Corrected dashboard release marker and obsolete mock-only email wording.
- Added IMAP/API/parser regression tests and assignment traceability documentation.

## Verification
- 76 passed, 1 skipped, 0 failed.
- 20/20 curated benchmark priority matches; 20/20 category matches.
- Python compile check passed.
- Owner separately verified actual Gmail acknowledgement delivery.

## Operational note
IMAP is optional and disabled by default. Configure `ENABLE_EMAIL_INGESTION=true` and IMAP settings in `.env`. Inbox sync is on-demand via API, not a continuously running background listener.
