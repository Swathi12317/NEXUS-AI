# NEXUS AI — Project structure and code map

This guide describes the packaged v2.5.2 source tree and the intended separation between presentation, domain logic, configuration, persistence, tests and documentation.

```text
support-ticket-agent/
├── app.py                         # Streamlit presentation and 13-module workspace
├── api.py                         # FastAPI endpoints; delegates to the shared pipeline
├── START_NEXUS_AI.bat             # Windows isolated-environment launcher
├── requirements.txt               # Runtime dependencies
├── requirements-dev.txt           # pytest and API development dependencies
├── .env.example                   # Documented optional email settings (no secrets)
├── .gitignore                     # Local-only files excluded from Git
├── .streamlit/config.toml          # Streamlit configuration
├── config/
│   ├── agent_config.json          # Signal, duplicate and classifier thresholds
│   └── sla_config.json            # P1–P4 SLA and escalation configuration
├── support_agent/
│   ├── agent.py                   # Shared ticket-processing orchestration
│   ├── classifier.py              # Context-aware category and priority decisions
│   ├── sentiment.py               # VADER sentiment and fallback behavior
│   ├── duplicates.py              # Exact resubmission and 60-minute similarity logic
│   ├── acknowledgement.py         # Acknowledgement content generation
│   ├── email_delivery.py          # Optional SMTP transport and delivery outcomes
│   ├── email_inbox.py             # Optional on-demand IMAP inbox ingestion
│   ├── ingest.py                  # Web/API/raw-email parsing and normalisation
│   ├── database.py                # SQLite tickets, outbox and idempotency persistence
│   ├── sla.py                     # First-response SLA calculation and status
│   ├── nexus.py                    # Governance, risk, analytics and human-review services
│   ├── models.py                   # Shared data structures
│   ├── config.py                   # Configuration loading and safe defaults
│   └── demo.py                     # Labelled synthetic demonstration cases
├── tests/
│   ├── test_agent.py              # Pipeline, classifier, VIP and duplicate behavior
│   ├── test_api.py                # REST API contract and integration tests
│   ├── test_email_delivery.py     # SMTP behavior (mocked transport)
│   ├── test_email_inbox.py        # IMAP/parser/idempotency behavior (mocked server)
│   ├── test_nexus.py               # Workspace/governance service behavior
│   └── test_app_smoke.py          # Streamlit smoke test (environment guarded)
├── evaluation/benchmark.jsonl     # Curated, hand-labelled regression cases
├── scripts/evaluate_agent.py      # Benchmark runner
├── docs/                           # Release notes, test evidence, demo and setup guides
├── data/.gitkeep                   # Keeps the local database directory in Git
└── logs/.gitkeep                   # Keeps the log directory; generated logs are ignored
```

## Architectural boundaries

- `app.py` owns Streamlit layout, navigation and user interaction; business rules should remain in `support_agent/`.
- `api.py` exposes the same ticket-processing pipeline to external callers rather than implementing a second classifier.
- `support_agent/agent.py` coordinates ingestion, analysis, escalation, duplicate handling, SLA, acknowledgement and persistence.
- `config/` contains editable operational settings; safe defaults are loaded by `support_agent/config.py` if configuration is missing or invalid.
- `data/` and `logs/` are runtime locations. Database files and generated logs are local-only and excluded from version control.
- `tests/` protects expected behavior. `evaluation/benchmark.jsonl` is a small regression benchmark, not a representative production dataset.
- SMTP and IMAP modules are optional integrations. IMAP polling is API-triggered/on-demand, not a continuously running worker.

## Local files that should not be committed

`.env`, `.venv/`, `venv/`, `__pycache__/`, `.pytest_cache/`, generated SQLite databases and generated log files are excluded by `.gitignore`. Commit `.env.example`, never real credentials.
