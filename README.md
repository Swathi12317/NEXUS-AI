# NEXUS AI — Support Intelligence Command Centre

An explainable support-ticket triage application. NEXUS AI analyses incoming customer messages, evaluates sentiment and contextual urgency, assigns a P1–P4 priority, categorises the issue, routes it to a department, applies VIP escalation and duplicate handling, calculates a first-response SLA, and generates a customer acknowledgement. Tickets are stored in a local SQLite mock-helpdesk queue and managed through a 13-module Streamlit workspace.

**Release:** Enterprise build **v2.5.6**

## Overview

- **Ticket intake:** Streamlit web form, raw-email parser/API, and optional on-demand Gmail/IMAP inbox sync.
- **Sentiment analysis:** VADER with a support-domain lexicon and a keyword fallback. Scores are sentiment intensity, not probabilities.
- **Context-aware analysis:** Detects legal threats, regulatory complaints, data breaches, account compromise, unauthorised transactions, double charges, payment failures, outages, access issues and churn risk. Handles negation, hedging, hypotheticals and conditional ultimatums.
- **Priority classification:** Assigns P1 Critical, P2 High, P3 Medium or P4 Low with a plain-English explanation. Tone alone cannot create a P1.
- **Department routing:** Billing, Technical Support, Customer Success, Legal and Compliance, and General Support.
- **SLA management:** Configurable first-response targets in `config/sla_config.json` (P1 15 minutes, P2 1 hour, P3 4 hours, P4 24 hours).
- **VIP escalation:** Enterprise/VIP customers move up one priority tier; P1 remains P1. Original and final priorities are retained.
- **Duplicate handling:** Similar complaints from the same email within 60 minutes can be linked across channels. More severe follow-ups remain separate related tickets. Exact resubmissions are idempotent.
- **Acknowledgements:** Personalised acknowledgement text includes the estimated response time. SMTP delivery is optional; without configuration, delivery is marked simulated.
- **Human review:** Uncertain cases can be severity-capped and flagged for human review. Review and override history is retained.
- **Operational workspace:** 13 modules for command operations, ticket intake and exploration, decision explanations, risk and duplicate review, SLA monitoring, human review, workload, analytics, workspace data and governance.
- **Resilience:** Classification failures retain the ticket at a safe P3 fallback and flag it for human triage. Configuration errors use built-in defaults.

## Operating model

The core application runs locally without paid APIs or API keys. The queue is a mock helpdesk, not a live Zendesk/Freshdesk connection. SMTP acknowledgement delivery and Gmail/IMAP inbox synchronisation are optional integrations and remain disabled until configured. IMAP synchronisation is initiated on demand through the API; it is not a background worker. Demo records are fictional.

## Architecture Diagram

The image below is the visual architecture of NEXUS AI. It is stored at `docs/architecture.png` in this repository.

<p align="center">
  <img src="docs/architecture.png" alt="NEXUS AI system architecture" width="100%">
</p>

## Architecture Flow

The Mermaid flowchart below describes the same workflow step by step.

```mermaid
flowchart TD
    WEB[Web form] --> VALIDATE[Validate and normalise]
    RAW[Raw email / API] --> VALIDATE
    IMAP[Optional on-demand IMAP sync] --> VALIDATE
    VALIDATE --> IDEMPOTENT{Exact resubmission?}
    IDEMPOTENT -->|Yes| EXISTING[Return existing ticket]
    IDEMPOTENT -->|No| SENTIMENT[Sentiment analysis / fallback]
    SENTIMENT --> CLASSIFY[Context-aware signals and qualifiers]
    CLASSIFY --> PRIORITY[P1–P4 priority and explanation]
    PRIORITY --> VIP[VIP escalation]
    VIP --> DUPLICATE[Duplicate and related-ticket check]
    DUPLICATE --> SLA[Configured SLA calculation]
    SLA --> ACK[Generate acknowledgement]
    ACK --> SMTP[Optional SMTP delivery]
    ACK --> DB[(SQLite ticket and outbox records)]
    SMTP --> DB
    DB --> UI[Streamlit workspace]
    DB --> API[FastAPI endpoints]
```

## Project structure

```text
support-ticket-agent/
├── app.py                       # Streamlit UI and 13-module workspace
├── api.py                       # FastAPI REST API
├── START_NEXUS_AI.bat            # Windows setup and launcher
├── requirements.txt              # Runtime dependencies
├── requirements-dev.txt          # API and test dependencies
├── .env.example                  # Credential-free configuration template
├── .gitignore                    # Excludes secrets, databases, environments and caches
├── .streamlit/config.toml        # Streamlit configuration
├── config/                       # Agent and SLA configuration
├── support_agent/                # Backend domain logic
│   ├── agent.py                  # Ticket pipeline orchestration
│   ├── classifier.py             # Context-aware classification and priority
│   ├── sentiment.py              # Sentiment scoring and fallback
│   ├── duplicates.py              # Duplicate detection
│   ├── acknowledgement.py        # Acknowledgement generation
│   ├── email_delivery.py         # Optional SMTP delivery
│   ├── email_inbox.py             # Optional IMAP ingestion
│   ├── ingest.py                 # Input validation and email parsing
│   ├── database.py               # SQLite persistence and outbox
│   ├── sla.py                    # SLA calculations
│   ├── nexus.py                  # Governance, risk, analytics and review
│   ├── models.py                 # Shared data models
│   ├── config.py                 # Configuration loading and defaults
│   └── demo.py                   # Synthetic example tickets
├── evaluation/benchmark.jsonl    # Curated regression cases
├── scripts/evaluate_agent.py     # Evaluation runner
├── tests/                        # Unit and integration tests
├── docs/                         # Technical and configuration documentation
├── data/                         # Local SQLite database location (runtime)
└── logs/                         # Local runtime logs (runtime)
```

## Requirements

- Windows 10/11, macOS or Linux
- Python 3.12 or 3.13 recommended
- Internet connection for initial dependency installation
- No paid API key required for core features

## Run on Windows

1. Extract the ZIP into a normal folder; do not run it from the ZIP preview.
2. Open the extracted `support-ticket-agent` folder.
3. Double-click `START_NEXUS_AI.bat`.
4. Wait while the launcher creates `.venv` and installs runtime dependencies.
5. The browser opens at `http://localhost:8501`.
6. Confirm the sidebar displays **Enterprise build · v2.5.6** and **Workspace · 13 modules**.

If the launcher reports that Python is missing, install Python 3.12/3.13 and enable the Python PATH option.

## Run manually (Command Prompt)

Run from the project root:

```cmd
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open `http://localhost:8501` if the browser does not open automatically.

## REST API

Install development dependencies in the activated environment:

```cmd
python -m pip install -r requirements-dev.txt
```

Start the API in a second terminal from the project root:

```cmd
.venv\Scripts\activate
uvicorn api:app --reload --port 8000
```

Interactive API documentation: `http://127.0.0.1:8000/docs`.

Example `POST /tickets` request:

```json
{
  "customer_name": "Asha Verma",
  "customer_email": "asha@example.com",
  "customer_tier": "Enterprise",
  "channel": "Web Form",
  "message": "I was charged twice for my annual subscription. Please refund the extra payment immediately."
}
```

A successful creation returns HTTP `201` and a ticket object. Exact response fields are defined by the API schema.

## Optional email configuration

Email integrations are optional and are not required to run the dashboard or API.

1. Copy `.env.example` to `.env` in the project root.
2. For outbound email, set `ENABLE_EMAIL_DELIVERY=true` and configure the SMTP host, port, sender, username and app password.
3. For incoming mailbox sync, enable Gmail IMAP and set `ENABLE_EMAIL_INGESTION=true` with the `IMAP_*` settings.
4. Restart the API after changing `.env`.
5. Check `GET /email-delivery/status`; request an on-demand sync with `POST /ingest/email/inbox/sync?max_messages=20`.

Use a provider app password where supported, not your normal account password. Never share credentials or commit `.env`. IMAP-ingested customers default to Standard tier unless a trusted CRM tier lookup is added. See `docs/REAL_EMAIL_DELIVERY_v2.4.0.md` and `docs/REAL_INBOUND_EMAIL_v2.5.0.md`.

## Using the workspace

- Open **Guided Demo** to submit fictional examples through the real ticket pipeline.
- Open **Workspace & Data** to generate a synthetic workspace (approximately 120 tickets across 30 days).
- Inspect outcomes in Command Centre, Decision Intelligence, Duplicate Intelligence, SLA Control Tower and Human Review Centre.
- Remove only the tagged synthetic batch using Workspace & Data controls; avoid deleting real test tickets unintentionally.

Expected behaviours include a legal ultimatum routed as P1 to Legal and Compliance, VIP escalation by one tier, a routine order-status request at P4, a duplicate linked to its original, and a hedged double-charge report retained at P3 and flagged for human review.

## Testing and evaluation

From the activated development environment:

```cmd
python -m pytest -q
python scripts/evaluate_agent.py
python -m compileall -q support_agent api.py app.py
```

Latest packaged verification: **76 passed, 1 skipped, 0 failed**. The skipped test is the Streamlit smoke test when Streamlit is unavailable in the test runner; run the application locally to verify the UI. The curated hand-labelled regression benchmark recorded **20/20 priority matches** and **20/20 category matches**. This small benchmark is not an independent real-world accuracy study and must not be presented as production accuracy. Automated SMTP tests use a mock server; live delivery must be verified with a configured mailbox. See `docs/TEST_RESULTS.md` and `docs/EVALUATION_RESULTS.md`.

## Deployment

The dashboard can be hosted on Streamlit Community Cloud. Its local filesystem may be ephemeral, so SQLite records can be lost when the app restarts or redeploys. Use managed persistent storage for production. Do not expose email credentials or private customer data in a public deployment.

## Safety, limitations and data handling

- English-language rules and VADER sentiment; unusual phrasing, sarcasm and multilingual tickets may be misclassified.
- Decision certainty is qualitative (High/Medium/Low), not a calibrated probability. Risk Radar is an operational heuristic, not a validated prediction.
- Duplicate matching uses token similarity; substantially different wording of the same issue can be missed. A missed duplicate is treated as a new ticket rather than silently suppressed.
- Static currency thresholds are used; there is no FX conversion.
- SQLite is a local, single-node mock-helpdesk store. Production authentication, role-based access control and live Zendesk/Freshdesk integration are not included.
- Without SMTP configuration, acknowledgement delivery is simulated. SMTP acceptance does not guarantee inbox placement or that the recipient reads the message.
- Do not use this prototype as the sole decision-maker for legal, regulatory, financial or safety-critical cases. Human review is required for uncertain/high-impact cases.
- `.env`, local databases, logs, virtual environments and Python caches should not be committed to source control.

## Technical documentation

- `docs/PROJECT_STRUCTURE.md` — module boundaries and source tree
- `docs/TEST_RESULTS.md` — automated test evidence
- `docs/EVALUATION_RESULTS.md` — regression benchmark methodology and results
- `docs/RELEASE_NOTES_v2.5.6.md` — current release notes
- `docs/REAL_EMAIL_DELIVERY_v2.4.0.md` — SMTP setup
- `docs/REAL_INBOUND_EMAIL_v2.5.0.md` — IMAP ingestion and delivery status
