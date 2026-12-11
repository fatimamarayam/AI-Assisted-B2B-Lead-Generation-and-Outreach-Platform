# Leadora

AI-assisted B2B lead generation and outreach platform (Namal University BSCS FYP, with Tkxel).

Documents: SRS (FYP-SRS-01) and SDD (FYP-SDD-01).

## Status: Sprints 1 to 4 done (all 10 modules have a working MVP)

| Area | Done |
|---|---|
| M01 Auth and Workspace | Register (creates workspace + admin), login with JWT, 5-try lockout, `/me`, tenant isolation |
| M03 ICP Management | ICP CRUD, weights 0-10, exclusions, versioning, templates (ICP-01 UAE healthcare, ICP-02 SaaS) |
| M04 Leads | Add a single lead; CSV/XLSX import (1,000 rows) with preview, column mapping, merge by domain, fuzzy duplicate flags |
| M05 Research agent | LangGraph workflow: find website, read site pages, web + news search, LLM extraction, quote verification; every fact saved with its source; background jobs with retries; manual facts override; agent run log |
| M02 Business Profile | Services, value proposition, proof points, tone, sender (Settings screen) |
| M07 Outreach | LangGraph: needs analysis, email writer, rule-based fact check (every number must come from a fact), human-review interrupt; Approve / Edit / Regenerate / Reject; full version history; Review queue screen |
| M08 Campaigns and Delivery | Campaigns, SMTP settings (password encrypted), test email, send queue (approved only, opt-out check, footer with unsubscribe link, daily limit, 60 s gap, retries, never sends twice), scheduler every minute |
| M09 Replies and Follow-ups | Paste a reply; rules + LLM label it (Interested, Not now, Objection, Referral, Unsubscribe, Out of office); user override; follow-up reminders after 4 days, max 2, stopped by any reply |
| M10 Dashboard | Funnel per campaign, reply rates, tier split, top trigger events, follow-ups due, CSV export |
| L2 gateway | robots.txt check, 1 request/s per domain, LinkedIn blocked, DuckDuckGo search, Ollama model router |
| M06 Scoring | Deterministic FitScore engine, tiers, completeness, "Needs research", top reasons |
| Frontend | Login/sign-up, sidebar layout, Dashboard, ICPs, Leads with scores and reasons |
| Tests | 51 pytest tests (scoring, API, tenancy, import, research agent, outreach approval flow, with fake LLM tools) |

Next: real-company evaluation against the manual baseline, usability test, IMAP inbox fetch (optional).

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
frontend/src/            React pages and components (components/ui.jsx: shared UI kit; components/live.jsx: live jobs and auto-refresh)
scripts/                 helper scripts (fetch-ollama-model.ps1)
start-leadora.ps1        one-command start on Windows without Docker
docker-compose.yml       db (Postgres + pgvector), api, web
```

## Research agent needs Ollama

Install Ollama on the PC, then run `ollama pull qwen2.5:7b` (or `qwen2.5:3b` on the laptop).
Set `MODEL_EXTRACT=qwen2.5:3b` in `.env` to use the smaller model. Without Ollama, research jobs
finish with status Failed and the error "LLM not reachable"; everything else still works.

## Lab PC notes (Windows, no Docker)

Tested on the Namal lab PC: Intel i5-12400, 16 GB RAM, NVIDIA GTX 1050 Ti (4 GB), Python 3.11, Node 26 LTS.

**Start everything with one command** (after the setup in "Run without Docker"):

```
powershell -ExecutionPolicy Bypass -File .\start-leadora.ps1
```

It starts Ollama if needed, runs the migrations, opens the backend and the frontend in their own windows,
and opens http://localhost:5173 when both are up.

**GPU: use Vulkan on older NVIDIA drivers.** With driver 560.94 the CUDA build in Ollama 0.40 crashes
("the provided PTX was compiled with an unsupported toolchain"). Either update the NVIDIA driver, or set
these two user environment variables and restart Ollama:

```
[Environment]::SetEnvironmentVariable('OLLAMA_VULKAN','1','User')
[Environment]::SetEnvironmentVariable('CUDA_VISIBLE_DEVICES','-1','User')
```

`ollama ps` should then show `100% GPU` for qwen2.5:3b. qwen2.5:7b needs 5.4 GB, so on a 4 GB card it
runs about half on the CPU.

**If `ollama pull` fails with "EOF"** (the campus network cuts off big downloads), download the model in
small pieces instead. Re-running resumes where it stopped:

```
powershell -ExecutionPolicy Bypass -File scripts\fetch-ollama-model.ps1 -Name qwen2.5 -Tag 7b
```

**Measured on this PC** (RAK Hospital, one lead, Sprint 4.16):

| Model | Research | Email draft | Runs on |
|---|---|---|---|
| qwen2.5:3b | about 100 s | about 14 s | 100% GPU |
| qwen2.5:7b | about 170 s | 25 to 40 s | 52% CPU / 48% GPU |

7B finds more facts and writes more honest emails; use it for the demo and the evaluation, and 3b for quick tests.

**Pushing to GitHub from the lab network:** the browser sign-in returns a GitHub error 500 here. Use a
personal access token instead (github.com/settings/tokens, classic, "repo" scope) and paste it yourself at the
`Token:` prompt of:

```
git -c credential.gitHubAuthModes=pat -c credential.guiPrompt=false push origin main
```

## Sending email safely while testing

Create a free account at mailtrap.io, open Email Testing > Inboxes > SMTP settings, and copy host,
port, username and password into Settings > Email sending. Mailtrap catches every email, so nothing
reaches a real hospital while you test.


## Real email and automatic replies

Mailtrap's sandbox is only for testing: nothing reaches real people. For real sending, put a real mailbox in
Settings > Email sending, for example Gmail: turn on 2-Step Verification, create an App password, then use
`smtp.gmail.com`, port 587, TLS on, your Gmail address as username and the 16-letter app password.

Tick **Read replies automatically (IMAP)** and fill `imap.gmail.com`, port 993 (username and password may stay
empty: the SMTP login is used). Leadora then reads the mailbox every 5 minutes (read-only), matches each answer
to the email it replies to (by the email headers, else by the sender's address), labels it and stops the
follow-ups. **Check for new replies** on the Inbox page reads it at once. Mailtrap's sandbox has no IMAP.

## Speed tips for the research agent

On a laptop without a graphics card, research of one company with qwen2.5:7b can take several minutes.
For faster development put `MODEL_EXTRACT=qwen2.5:3b` in `backend/.env` (run `ollama pull qwen2.5:3b` first)
and keep the 7B model for the demo on the lab PC. Websites that block bots (HTTP 403, e.g. Cloudflare)
are respected: the agent logs "website blocks bots" and uses search and news results instead.

## Evaluating the research agent against manual research

The supervisors asked us to compare the agent with research done by hand. With Ollama running:

```
cd backend
.venv\Scripts\activate
python -m evaluation.evaluate path\to\ICP_Company_Data_Sheet.xlsx --limit 10 --out eval_results.xlsx
```

The result file has a Summary sheet (precision and recall per field: industry, country, city, employees,
decision maker) and a Per company sheet coloured green (correct), red (different), yellow (missed by the
agent) and blue (found only by the agent, to be checked by hand).
