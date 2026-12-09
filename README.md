# Leadora

AI-assisted B2B lead generation and outreach platform (Namal University BSCS FYP, with Tkxel).

Documents: SRS (FYP-SRS-01) and SDD (FYP-SDD-01).

## Status: Sprints 1 to 3 done

| Area | Done |
|---|---|
| M01 Auth and Workspace | Register (creates workspace + admin), login with JWT, 5-try lockout, `/me`, tenant isolation |
| M03 ICP Management | ICP CRUD, weights 0-10, exclusions, versioning, templates (ICP-01 UAE healthcare, ICP-02 SaaS) |
| M04 Leads | Add a single lead; CSV/XLSX import (1,000 rows) with preview, column mapping, merge by domain, fuzzy duplicate flags |
| M05 Research agent | LangGraph workflow: find website, read site pages, web + news search, LLM extraction, quote verification; every fact saved with its source; background jobs with retries; manual facts override; agent run log |
| M02 Business Profile | Services, value proposition, proof points, tone, sender (Settings screen) |
| M07 Outreach | LangGraph: needs analysis, email writer, rule-based fact check (every number must come from a fact), human-review interrupt; Approve / Edit / Regenerate / Reject; full version history; Review queue screen |
| L2 gateway | robots.txt check, 1 request/s per domain, LinkedIn blocked, DuckDuckGo search, Ollama model router |
| M06 Scoring | Deterministic FitScore engine, tiers, completeness, "Needs research", top reasons |
| Frontend | Login/sign-up, sidebar layout, Dashboard, ICPs, Leads with scores and reasons |
| Tests | 37 pytest tests (scoring, API, tenancy, import, research agent, outreach approval flow, with fake LLM tools) |

Next sprints: campaigns and sending (M08), replies (M09), dashboard (M10).

## Run with Docker (lab PC)

1. Install Docker Desktop and Git.
2. `copy .env.example .env` (Windows) or `cp .env.example .env`, then change `JWT_SECRET`.
3. `docker compose up --build`
4. Open http://localhost:5173 (app) and http://localhost:8000/docs (API docs).

## Run without Docker (development)

Backend (needs Python 3.11+ and PostgreSQL, or use SQLite for a quick try):

```
cd backend
python -m venv .venv
.venv\Scripts\activate            (Windows)   |   source .venv/bin/activate  (Mac/Linux)
pip install -r requirements-dev.txt
set DATABASE_URL=sqlite:///./dev.db   (Windows)   |   export DATABASE_URL=sqlite:///./dev.db
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend (needs Node 20+):

```
cd frontend
npm install
npm run dev
```

Tests: `cd backend && pytest`

## Project structure

```
backend/app/core/        config, database, security, errors, tenant repository
backend/app/modules/     auth, icp, leads, scoring  (one folder per module)
backend/alembic/         database migrations
backend/tests/           pytest tests
frontend/src/            React pages and components
docker-compose.yml       db (Postgres + pgvector), api, web
```

## Research agent needs Ollama

Install Ollama on the PC, then run `ollama pull qwen2.5:7b` (or `qwen2.5:3b` on the laptop).
Set `MODEL_EXTRACT=qwen2.5:3b` in `.env` to use the smaller model. Without Ollama, research jobs
finish with status Failed and the error "LLM not reachable"; everything else still works.
