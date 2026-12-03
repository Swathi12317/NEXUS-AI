# NEXUS AI v2.5.1 — packaging and release consistency

This is a maintenance release built on the v2.5.0 feature set. No ticket-classification or workflow behavior was intentionally changed.

## Updates
- Corrected the Streamlit sidebar release badge to read the centralized `NEXUS_RELEASE` value.
- Updated the Windows launcher title, banner, and expected release text to v2.5.1.
- Reworked the README's current-release and operating-mode notes so optional SMTP/IMAP behavior is described accurately.
- Clarified the submission note's known limitations and optional email configuration.
- Added a dedicated project structure guide and ensured generated logs, databases, virtual environments, and secrets are excluded from the distributable archive.

## Preserved capabilities
- 13 Streamlit workspace modules.
- FastAPI ticket creation and email ingestion endpoints.
- SQLite ticket persistence and audit sidecar storage.
- Sentiment, context-aware priority, category and department classification.
- VIP escalation, duplicate detection, SLA tracking and human review.
- Optional SMTP acknowledgement delivery and on-demand IMAP inbox synchronization.

## Verification
Run `python -m pytest -q`, `python scripts/evaluate_agent.py`, and `python -m compileall -q support_agent api.py app.py` from the project root. See `docs/TEST_RESULTS.md` for the recorded test outcome.
