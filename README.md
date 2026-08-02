# RevOps AI — Human-Approved Churn Recovery Workflow

A Revenue Operations AI system that turns HubSpot churn signals into auditable email drafts, with a mandatory human approval step before anything is sent.

> **Status:** Active development. See [What's Implemented](#whats-implemented) for an honest breakdown of what works vs. what's planned.

---

## What's Implemented

| Feature | Status |
|---|---|
| FastAPI backend — health, accounts, draft generation | ✅ Working |
| Random Forest churn scorer (scikit-learn, trained on synthetic data) | ✅ Working |
| Local PII anonymization via spaCy NER (or regex fallback) | ✅ Working |
| Zero-shot intent classification (HuggingFace BART-MNLI or keyword fallback) | ✅ Working |
| React/Vite dashboard — account monitor, draft panel, pipeline view | ✅ Working |
| CrewAI-based draft generation path (requires GROQ_API_KEY) | ✅ Working |
| Config layer — all settings from env vars, no hardcoded values | ✅ Working |
| Docker Compose — local Postgres + Redis | ✅ Setup |
| GitHub Actions CI — ruff, mypy, pytest | ✅ Setup |
| Test suite — NER, signal classifier, API endpoints | ✅ Scaffold |

| Feature | Status |
|---|---|
| PostgreSQL persistence (accounts, events, drafts, decisions) | 🔧 Phase 2 |
| LiteLLM multi-provider routing (Groq → OpenAI fallback) | 🔧 Phase 3 |
| Prompt templates as files (not inline Python strings) | 🔧 Phase 3 |
| HubSpot webhook signature verification | 🔧 Phase 4 |
| HITL approval/rejection persisted to database | 🔧 Phase 4 |
| Real-time draft push via WebSocket | 🔧 Phase 4 |
| Frontend component split (App.jsx refactor) | 🔧 Phase 4 |
| AWS deployment | 🔧 Phase 5 |

---

## Architecture

```
HubSpot webhook (or demo event)
        │
        ▼
FastAPI API ──► PostgreSQL
        │        accounts, events, drafts, decisions
        ▼
Background worker
        │
   ┌────┴────────────────────┐
   │                         │
spaCy NER              Random Forest
(PII masking)          (churn score)
   │                         │
   └────────┬────────────────┘
            ▼
     LiteLLM (Groq → OpenAI)
     Draft generation
            │
            ▼
   Postgres: draft saved, status=pending
            │
            ▼
   React dashboard — AE reviews
            │
   Approve / Reject / Revise
            │
            ▼
   Decision persisted — (stub) HubSpot email staging
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI + Uvicorn |
| Database | PostgreSQL (SQLAlchemy async + Alembic) |
| Task queue | Redis |
| LLM routing | LiteLLM (Groq, OpenAI) |
| Agent orchestration | CrewAI Flows |
| ML | scikit-learn RandomForestClassifier |
| NLP — PII | spaCy `en_core_web_sm` (regex fallback) |
| NLP — Intent | HuggingFace `facebook/bart-large-mnli` (keyword fallback) |
| Frontend | React 19 + Vite |
| CI | GitHub Actions |
| Local dev | Docker Compose |

---

## Quick Start (Local Development)

### Prerequisites
- Python 3.10+
- Node.js 20+
- Docker + Docker Compose
- A [Groq API key](https://console.groq.com) (free)

### 1 — Clone and configure

```bash
git clone <your-repo-url>
cd intelligent-revops-agent

cp .env.example .env
# Edit .env — add your GROQ_API_KEY at minimum
```

### 2 — Start the database

```bash
docker compose up -d
# Starts PostgreSQL on :5432 and Redis on :6379
```

### 3 — Python backend

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -e ".[dev]"

# Generate synthetic training data (first time only)
python data/generate_mock.py

uvicorn api.main:app --reload --port 8000
```

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

### 4 — React frontend

```bash
cd frontend
npm install
npm run dev
```

- Dashboard: http://localhost:5173

---

## Running Tests

```bash
# From repo root, with .venv active
pytest tests/ -v
```

---

## Running CI Locally

```bash
ruff check .          # Lint
mypy api/ agents/ models/  # Type check
pytest tests/ -v      # Tests
```

---

## Data Privacy Design

All NER inference runs **locally** (in-process, CPU-only, no network call) before any data is sent to a cloud LLM. The anonymized text — not the raw text — is what reaches Groq/OpenAI.

| Step | Where it runs | What it receives |
|---|---|---|
| spaCy NER | Local CPU | Raw text with PII |
| Random Forest | Local (in-process) | Structured features, no PII |
| Groq/LiteLLM | Cloud | Anonymized text only |

---

## What This Is Not (Yet)

- **Not multi-tenant** — single organization deployment
- **Not fine-tuned** — using base LLMs
- **Not sending real emails** — CRM dispatch is stubbed
- **Not Kubernetes** — Docker Compose for local, plain EC2 for deployment

---

## Contributing

1. Create a feature branch: `git checkout -b feat/your-feature`
2. Make changes, write tests
3. `ruff check . && pytest tests/` must pass
4. Open a PR against `main`
