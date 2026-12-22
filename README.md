# RevOps AI — Human-Approved Churn Recovery

RevOps AI is a learning-oriented, production-minded CRM workflow. It turns account-risk signals into AI-assisted email drafts, but keeps a person in control: a draft must be explicitly approved before the separate delivery action can send it.

It is suitable for a college demonstration and local development. Do **not** expose it publicly until authentication, authorization, rate limiting, and production secret management are added.

## What is implemented

- FastAPI backend with SQLAlchemy, Alembic migrations, SQLite/PostgreSQL support, and a React dashboard.
- Manual account import and a one-page HubSpot Companies sync using a HubSpot private-app token.
- Local spaCy PII masking before zero-shot NLI classification of free-text webhook signals.
- HuggingFace zero-shot NLI signal classification and Groq/LiteLLM-backed recovery-email drafts, with a safe template fallback.
- Append-only human review decisions: approve, revise, or reject.
- Explicit Resend delivery endpoint with `disabled` as the default and an idempotency key per draft.
- LangGraph recovery workflow with persisted run traces, step summaries, and policy-gated action proposals.
- Dynamic, curated knowledge sources with retrieval citations and instruction-override filtering before LLM prompting.
- Docker Compose, frontend build checks, and GitHub Actions for linting, type checking, and tests.

## Safety model

1. An event or imported account is saved in the database.
2. The backend can create a draft with status `pending`.
3. A reviewer must approve it. The approval is recorded in `hitl_decisions`.
4. Only then can the client call the delivery endpoint.
5. Delivery remains blocked unless `EMAIL_DELIVERY_MODE` is deliberately set to `test` or `live`.

Recipient email addresses are used only for a delivery request and are not stored in the database. Raw email text submitted to the webhook is anonymized in memory; the persisted event payload contains only safe metadata.

## Architecture

```mermaid
flowchart LR
  UI["React dashboard"] --> API["FastAPI API"]
  CRM["HubSpot or manual import"] --> API
  Events["Webhook events"] --> PII["spaCy PII masking"] --> NLI["NLI intent classifier"] --> API
  API <--> DB[("SQLite locally / PostgreSQL in Docker")]
  KB["Curated knowledge base"] --> Retrieve["Trusted retrieval + injection filter"] --> Graph
  API --> Graph["LangGraph\n(triage → research → plan → write → critic → policy)"]
  API --> LLM["LiteLLM → Groq\n(template fallback)"]
  Graph --> Trace["Agent run + steps + action proposal"]
  LLM --> Draft["Pending draft"] --> HITL["Human review"]
  HITL -->|"approved"| Delivery["Explicit delivery call"] --> Resend["Resend API"]
```

Webhook processing uses a deterministic LangGraph state machine. It prioritizes
the signal, gathers only known account context in Phase 1, plans, drafts,
performs basic claim checks, and records a proposed action. The policy gate can
only create a `pending` draft; FastAPI owns the persisted Human-in-the-Loop
decision and the separate, explicit delivery action.

## LLM choices and keys

No LLM key is required for installation, tests, or the fallback demo. For a
live draft, choose one provider in `.env`:

- **Groq (hosted):** set `GROQ_API_KEY` and leave `LLM_PROVIDER=groq`.
- **Ollama (local, no API key):** install Ollama, run `ollama pull llama3.2:3b`,
  start `ollama serve`, then set `LLM_PROVIDER=ollama`.

Do not paste keys into chat or commit them. MongoDB Atlas is not required in
this phase: the knowledge base runs on the application database for local use.
Atlas Vector Search is the next scale-up option for semantic retrieval.

## Quick start — local development

### 1. Create a clean Python environment

Use Python 3.12 if available. Do not mix the project's pinned dependencies with globally installed AI packages.

```bash
cd /Users/tishyajha/Developer/projects/RevOps/intelligent-revops-agent
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m spacy download en_core_web_sm
```

The NLI classifier is offline-first and uses its deterministic keyword fallback
by default. To enable the full locally cached `facebook/bart-large-mnli` model
before a demo, download it once and set `ENABLE_HUGGINGFACE_NLI=true`:

```bash
python -c "from transformers import pipeline; pipeline('zero-shot-classification', model='facebook/bart-large-mnli')"
```

### 2. Configure local settings

```bash
cp .env.example .env
```

For a Docker-free local run, set this in `.env`:

```dotenv
DATABASE_URL=sqlite+aiosqlite:///./revops_dev.sqlite3
GROQ_API_KEY=your_groq_key
```

Then initialize the database:

```bash
alembic upgrade head
python seed_demo.py
```

### 3. Start the application

In one terminal:

```bash
source .venv/bin/activate
uvicorn api.main:app --reload --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the dashboard at <http://localhost:5173>, the API documentation at <http://localhost:8000/docs>, and the health check at <http://localhost:8000/health>.

## Common workflows

### Feed account data manually

`POST /api/accounts/import` accepts a JSON list of accounts. This is the safest way to demonstrate the system without connecting a CRM:

```json
[
  {
    "name": "Example Labs",
    "cmrr": 12000,
    "risk_score": 0.82,
    "signal": "usage_drop",
    "days_since_login": 21
  }
]
```

### Connect HubSpot

1. Create a HubSpot private app with permission to read companies.
2. Put its token in `HUBSPOT_ACCESS_TOKEN` in `.env`.
3. Call `POST /api/accounts/sync/hubspot` from Swagger or the dashboard.

The initial integration imports one page (up to 100) of company properties: name, domain, annual revenue, and industry. Annual revenue is intentionally not treated as monthly recurring revenue. Webhook support validates HubSpot HMAC signatures when `HUBSPOT_CLIENT_SECRET` is configured.

### Send a real email safely

1. Create and approve a draft in the dashboard.
2. Create a Resend account and verify a sending domain.
3. First use `EMAIL_DELIVERY_MODE=test`, `RESEND_API_KEY`, `EMAIL_FROM`, and `EMAIL_TEST_RECIPIENTS` in `.env`.
4. Call `POST /api/drafts/{draft_id}/deliver` with `recipient_email`.
5. Only after testing, change the mode to `live`.

There is no automatic “approve and send” path. An already sent draft cannot be sent again through this API.

## Environment variables

Copy [`.env.example`](.env.example) to `.env`; never commit `.env`.

| Variable | Required for | Default / notes |
|---|---|---|
| `DATABASE_URL` | Database | PostgreSQL default; use SQLite URL for Docker-free local work |
| `GROQ_API_KEY` | LLM drafts | A template fallback is used if unavailable |
| `LLM_PROVIDER`, `OLLAMA_MODEL` | LLM selection | `groq`; switch to local Ollama without a key |
| `ALLOWED_ORIGINS` | Browser access | `http://localhost:5173` |
| `HUBSPOT_ACCESS_TOKEN` | HubSpot company sync | Optional |
| `HUBSPOT_CLIENT_SECRET` | Signed HubSpot webhooks | Optional |
| `EMAIL_DELIVERY_MODE` | Email delivery | `disabled`, `test`, or `live`; defaults to `disabled` |
| `RESEND_API_KEY`, `EMAIL_FROM` | Resend delivery | Required in `test` or `live` mode |
| `EMAIL_TEST_RECIPIENTS` | Test email delivery | Comma-separated allow-list |
| `AUTONOMY_MODE` | Agent behavior label | `recommend`; sending still always requires human approval |

## Docker / PostgreSQL

Once Docker Desktop is installed and running:

```bash
docker compose up --build
```

If another local project already uses ports `8000` or `5432`, run RevOps next
to it without stopping either project:

```bash
APP_HOST_PORT=8001 POSTGRES_HOST_PORT=5433 docker compose up --build
```

For a host-run API connecting to that Docker database, use
`DATABASE_URL=postgresql+asyncpg://revops:revops@localhost:5433/revops`.

The API is then at <http://localhost:8000> by default, or the configured
`APP_HOST_PORT` (for example <http://localhost:8001>). Compose starts PostgreSQL
and runs Alembic migrations before starting Uvicorn. Docker is optional for the
local SQLite walkthrough above.

## Quality checks

```bash
source .venv/bin/activate
pip check
ruff check .
mypy api/ models/
pytest tests/ -v

cd frontend
npm run lint
npm run build
```

GitHub Actions runs the equivalent Python and frontend checks on pushes and pull requests. Mypy is currently advisory in CI while type coverage is improved.

## Important project locations

| Location | Responsibility |
|---|---|
| `api/main.py` | FastAPI application and static frontend hosting |
| `api/frontend_handler.py` | Account, draft, HITL, HubSpot sync, and delivery routes |
| `api/webhook_handler.py` | Generic and HubSpot webhook ingestion |
| `api/services/` | Focused account, LLM, HubSpot, email, and signature services |
| `api/core/` | Settings, database connection, models, and enums |
| `models/` | PII, NLI, and churn-risk components |
| `api/agents/` | LangGraph workflow, critic, and policy gate |
| `agents/prompts/` | Versioned prompt templates used by the LLM service |
| `frontend/src/` | React UI, API client, components, hooks, and utilities |
| `alembic/` | Database schema migration history |
| `tests/` | API and service tests |

## Current limits and next steps

- Single-organization prototype; add user accounts and role-based access before real deployment.
- HubSpot sync is intentionally small and manual; add pagination, scheduled syncs, OAuth, and field mapping only when needed.
- There is no background job queue or webhook retry mechanism yet.
- Phase 2 adds trusted RAG retrieval (MongoDB Atlas Vector Search is the planned option); it will not replace the operational database.
- Add an error tracker and a managed PostgreSQL service before hosting for other people.
- Keep real API keys in a secret manager in production; `.env` is only for local development.
