# Leadora

AI-assisted B2B lead generation and outreach platform (Namal University BSCS FYP, with Tkxel).

Documents: SRS (FYP-SRS-01) and SDD (FYP-SDD-01).

## Status: Sprint 1 skeleton

| Area | Done |
|---|---|
| M01 Auth and Workspace | Register (creates workspace + admin), login with JWT, 5-try lockout, `/me`, tenant isolation |
| M03 ICP Management | ICP CRUD, weights 0-10, exclusions, versioning, templates (ICP-01 UAE healthcare, ICP-02 SaaS) |
| M04 Leads (basic) | Add a single lead, domain normalisation, duplicate check, list and detail |
| M06 Scoring | Deterministic FitScore engine, tiers, completeness, "Needs research", top reasons |
| Frontend | Login/sign-up, sidebar layout, Dashboard, ICPs, Leads with scores and reasons |
| Tests | 20 pytest tests (scoring engine + API + tenant isolation) |

Next sprints: CSV import (M04), research agent with LangGraph/Deep Agents (M05), outreach with human approval (M07), campaigns and sending (M08), replies (M09), dashboard (M10).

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
