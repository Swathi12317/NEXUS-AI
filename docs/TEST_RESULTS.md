# NEXUS AI v2.5.2 — automated test results

**Packaged-source verification:** `python -m pytest -q`

- **76 passed**
- **1 skipped**
- **0 failed**

The skipped case is the Streamlit smoke test when Streamlit is unavailable in the test runner. The dashboard should also be launched locally to verify its visual behavior in the target environment.

Additional checks:

- `python scripts/evaluate_agent.py`: 20/20 curated priority matches and 20/20 curated category matches.
- `python -m compileall -q support_agent api.py app.py`: passed.
- ZIP archive integrity and clean extraction: verified for this release package.

The benchmark is a small, hand-labelled regression set. Its exact-match result is not an independent estimate of production accuracy. Validate on a representative, independently labelled holdout dataset before making real-world accuracy claims.

SMTP automated tests use a mocked transport and do not send external email. Live SMTP delivery and real Gmail/IMAP inbox ingestion require the user's own credentials and configuration; do not treat mocked tests as proof of a live provider connection.
