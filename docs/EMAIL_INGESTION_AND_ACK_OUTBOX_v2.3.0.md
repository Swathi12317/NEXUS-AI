# NEXUS AI v2.3.0 — Email ingestion and acknowledgement outbox

## What this release adds

### Raw email ingestion
`POST /ingest/email` accepts a raw email containing standard `From`, `Subject`, and `Date` headers plus a body. The parser extracts the sender and message, labels the channel `Email`, accepts a CRM-supplied customer tier, and sends the normalized ticket through the same classifier, VIP, duplicate, SLA, and persistence pipeline used by web-form tickets.

Example:

```bash
curl -X POST http://localhost:8000/ingest/email \
  -H "Content-Type: application/json" \
  -d '{"raw_email":"From: Asha Verma <asha@example.com>\\nSubject: Double charge\\nDate: Wed, 02 Dec 2026 10:00:00 +0000\\n\\nI was charged twice for order 441.","customer_tier":"Enterprise"}'
```

### Acknowledgement outbox
Every successfully stored ticket now receives a durable row in the SQLite `acknowledgement_outbox` sidecar table. The outbox records recipient, source channel, generated acknowledgement body, delivery mode, status, and timestamp.

- `delivery_mode=mock`
- `delivery_status=simulated_queued`

This is an auditable local simulation. It does **not** send real email or SMS and does not claim customer delivery. A real provider can be integrated later behind explicit credentials and configuration.

Endpoints:
- `GET /acknowledgements`
- `GET /tickets/{ticket_id}/acknowledgement`

### Data safety
The existing `tickets` table and its columns are unchanged. The outbox is created with `CREATE TABLE IF NOT EXISTS` as a separate additive table. Resetting the demo workspace clears both demo tickets and their related outbox entries.

## Verification
- Raw email API endpoint tested.
- Acknowledgement outbox creation and persistence tested.
- Existing classifier, VIP, duplicate, SLA, and safe-failure tests retained.
- Current test run: 66 passed, 1 skipped.
