# NEXUS AI v2.4.0 — Real SMTP acknowledgement delivery

- Added opt-in SMTP acknowledgement delivery (disabled by default).
- Added `.env.example` and local `.env` loading; secrets remain outside source control.
- Outbox now tracks `sent`, `failed`, or `simulated_queued`, plus attempts and safe error details.
- Added delivery status endpoint and manual retry endpoint.
- Ticket persistence is independent of email delivery success.
- Existing v2.3.0 SQLite databases are upgraded additively on startup.
- Verified: 71 tests passed, 1 skipped; compile check passed.
