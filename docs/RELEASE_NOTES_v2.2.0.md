# NEXUS AI v2.2.0 — evaluation and security-signal hardening

## Changes
- Added recognition for direct phrasing such as “Someone hacked my account”, routing confirmed account-compromise reports to Technical Support at P1.
- Added a curated, hand-labelled 20-case regression benchmark covering legal/regulatory, data privacy, account compromise, billing, technical, account access, retention, general enquiries, negation and safe-failure wording.
- Added `scripts/evaluate_agent.py`, which reports priority precision/recall/F1 and category agreement and exits non-zero when any labelled expectation fails.
- Clarified that benchmark scores are regression results on a small curated dataset, not independent real-world accuracy claims.
- Updated application, launcher and README release markers to v2.2.0.

## Verification
- Backend and API tests: run with `python -m pytest -q` after installing `requirements-dev.txt`.
- Curated benchmark: `python scripts/evaluate_agent.py`.
- Streamlit UI smoke tests require Streamlit to be installed; the test suite will explicitly skip them if the optional UI dependency is absent.
