# NEXUS AI implementation notes

## What changed

- Reworked the Streamlit command centre into a premium midnight-navy operations console with cyan/violet accents, a workflow routing map, operational KPIs, priority/sentiment/department charts, review queue and SLA watch.
- Expanded navigation from five destinations to thirteen: Command Centre, Ticket Intake, Ticket Registry, Decision Intelligence, Risk Radar, Duplicate Intelligence, SLA Control Tower, Human Review Centre, Experience & Workload, Analytics & Reports, Workspace & Data, Guided Demo, and System & Governance.
- Added presentation views for existing classifier evidence, SLA states, duplicate relationships, and customer/department signals.
- Added additive human-review records and audit views through the existing `nexus_reviews` and `nexus_audit_log` sidecar tables. Human overrides are kept separately from the original AI ticket record.
- Added data-source labels and synthetic batch management. Guided demo records and generated workspace records are tagged in `nexus_ticket_metadata`.
- Added a Windows launcher that creates an isolated `.venv` and invokes Streamlit as a Python module.

## Data safety

- The uploaded source ZIP was not modified.
- The existing `tickets` schema was not altered.
- NEXUS metadata, reviews and audit events use additive `CREATE TABLE IF NOT EXISTS` sidecar tables.
- Synthetic batch removal deletes only ticket IDs tagged to the selected batch, plus associated NEXUS review/audit metadata for those IDs.
- No email, SMS, external notification, paid API or external AI service is called.

## Verification

- Original archive SHA-256 before implementation: `f42c91a4d0bc7f7e836de449e24151059dd50735046f67372a2bdd97649b3a88`.
- Baseline test suite: `61 passed, 1 skipped`.
- Post-change test suite: `61 passed, 1 skipped`.
- Python compilation: `app.py`, `api.py`, and `support_agent/*.py` compile successfully.
- Isolated synthetic-data integration check: generated 120 tickets over a 30-day timestamp window, verified 120 sidecar labels, recorded a human override/audit event, and removed exactly the 120 tagged tickets while leaving the rest of the test database intact.
- The one skipped test is the Streamlit UI smoke test because Streamlit is not installed in the build environment and package installation could not reach PyPI. Install project dependencies locally and run `python -m pytest -q` to execute it.

## Known scope boundaries

- Risk Radar and customer frustration are transparent heuristic indices, not trained or statistically validated predictions.
- Workload measures ticket volume only; it does not model staff capacity, skill, or effort.
- Human decisions are audited in sidecar tables; they do not rewrite the original ticket row.
- Authentication/authorization, real helpdesk integrations, and real outbound notifications are not implemented.


## v2.5.0 current behavior

The current release supports SMTP acknowledgement delivery and optional on-demand Gmail/IMAP inbox ingestion. See `REAL_INBOUND_EMAIL_v2.5.0.md`; older release notes below describe historical versions.
