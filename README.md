<div align="center">

# EMI Due Reminder Agent

### A full-stack, AI-powered EMI reminder and payment-promise assistant

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-6-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Groq](https://img.shields.io/badge/LLM-Groq-F55036)](https://groq.com/)
[![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Tests](https://img.shields.io/badge/Tests-pytest-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)

**Let the model handle language. Let application code enforce the workflow.**

**Main branch status:** The full-stack implementation from `development` has now been consolidated into `main`. This branch includes the React frontend, FastAPI backend, and audio upload route. The `development` branch remains available as the source branch/history.

[Live Dashboard](https://emi-due-reminder-agent.pages.dev) · [Backend API](https://emi-due-reminder-api.onrender.com) · [API Docs](https://emi-due-reminder-api.onrender.com/docs)

</div>

---

## Contents

- [Live demo](#-live-demo)
- [What this project does](#-what-this-project-does)
- [Current deployment](#-current-deployment)
- [Features](#-features)
- [Architecture and conversation flow](#-architecture-and-conversation-flow)
- [Safety and business-rule enforcement](#-safety-and-business-rule-enforcement)
- [Database and audit events](#-database-and-audit-events)
- [API reference](#-api-reference)
- [Technology stack](#-technology-stack)
- [Repository structure](#-repository-structure)
- [Run locally](#-run-locally)
- [Run with Docker Compose](#-run-with-docker-compose)
- [Demo data](#-demo-data)
- [Tests and evaluation](#-tests-and-evaluation)
- [Environment variables](#-environment-variables)
- [Current scope and limitations](#-current-scope-and-limitations)
- [Roadmap](#-roadmap)
- [Security note](#-security-note)

## 🚀 Live demo

| Resource | URL | Purpose |
|---|---|---|
| **Website** | https://emi-due-reminder-agent.pages.dev | Explains the agent and lets you play the customer |
| **Backend API** | https://emi-due-reminder-api.onrender.com | FastAPI service |
| **Interactive API docs** | https://emi-due-reminder-api.onrender.com/docs | Explore and call the HTTP endpoints |
| **OpenAPI schema** | https://emi-due-reminder-api.onrender.com/openapi.json | API schema |

The deployed demo uses synthetic customer records. It is an engineering demonstration, not a live lender integration or a production collections service.

## 🎯 What this project does

The **EMI Due Reminder Agent** is a conversational assistant for overdue-loan reminder workflows. It helps an operations user simulate a customer conversation, verify identity, discuss an overdue EMI, record a payment promise (PTP), or escalate a case.

The agent uses a Groq-hosted language model to interpret customer messages and generate natural-language responses. Python application code remains responsible for state transitions, tool permissions, input validation, business rules, and persistence.

The central workflow principle is:

> **Verify identity before disclosing account-specific debt information. Record consequential actions through validated server-side tools.**

## ☁️ Current deployment

The public demo is deployed across three services:

```text
Browser
  |
  v
Cloudflare Pages
React + Vite + TypeScript
  |
  | HTTPS API requests (configured API base URL)
  v
Render
FastAPI + Uvicorn
  |             |
  |             +------ Groq API (LLM and speech-to-text provider)
  |
  v
Neon
Managed PostgreSQL
```

| Component | Hosted service | Responsibility |
|---|---|---|
| Frontend | Cloudflare Pages | Serves the React single-page application |
| Backend | Render Web Service | Runs FastAPI, conversation orchestration, tools and API routes |
| Database | Neon PostgreSQL | Stores customers, call sessions, conversation history and audit events |
| Model provider | Groq | LLM responses/tool-call requests; Whisper speech transcription endpoint in backend |

### Production configuration

The frontend is built with the following Cloudflare Pages environment variable:

| Variable | Value |
|---|---|
| `VITE_API_BASE_URL` | `https://emi-due-reminder-api.onrender.com` |

The Render backend allows the deployed Pages origin through:

| Variable | Value |
|---|---|
| `FRONTEND_ORIGINS` | `https://emi-due-reminder-agent.pages.dev` |

The backend reads secrets and database configuration from Render environment variables. Do not put backend secrets in frontend variables: Vite variables prefixed with `VITE_` are included in browser assets.

## ✨ Features

### Website

The React application has four pages:

- **Home**: what the agent does, a sample call without sound, the four steps of a call and the safety rules.
- **Demo call**: choose one of the two demo customers and answer the agent by voice or by typing. You can interrupt the agent, and the call ends with a clear result.
- **Dashboard**: how many calls ended and how, per day, with the newest promises and requests for a person. It uses `GET /stats`, which returns totals without call IDs, transcripts or notes.
- **Call history**: the demo calls that you made in this browser, with the transcript, every step that the code decided, and a button that reads the call aloud.

The website is a demonstration. You play the customer and no phone call is made. There is no login, so there is no public list of calls either: the browser remembers the random IDs of its own calls, and the backend returns a call only for its ID.

### Conversation workflow

The backend implements a state-driven conversation:

| State | Purpose |
|---|---|
| `GREETING` | Introduce the agent and establish whether the intended customer is speaking |
| `VERIFYING` | Request and validate the configured identity detail |
| `NEGOTIATING` | Discuss the overdue account after successful verification; handle payment promise or escalation |
| `ENDED` | Terminal state after the conversation is completed |

### Validated agent tools

The application exposes state-specific tools to the LLM. The server validates each requested action before execution.

| Tool | Purpose |
|---|---|
| `verify_customer` | Verify the supplied four-digit PAN suffix or birth year against salted hashes |
| `log_promise_to_pay` | Propose a payment date and amount. The application records the promise only after the customer confirms the read-back |
| `escalate_to_agent` | Record a request for human follow-up |
| `mark_disposition` | Record the final or permitted conversation outcome |

Configured rules include a maximum of two verification attempts in one call, a lock after six failed checks of one customer within 24 hours across all calls, a PTP date window of up to 30 days, and an amount threshold of 90%–100% of the overdue balance. The source code is authoritative for the current rules.

### How the voice works

Voice works in turns, not as a stream:

1. The microphone stays on for the whole call, like on a phone. It can be muted, and typing works at any time.
2. The browser reads the agent's reply aloud with its own speech engine. Then the page listens by itself, and an answer ends after 1.2 seconds of silence.
3. `POST /calls/{session_id}/voice` receives the recording, and Groq Whisper turns it into text.
4. The conversation engine answers exactly as it does for a typed message.

The customer can interrupt the agent by speaking. The page learns how loud the agent comes back from the speakers. If something is louder, the agent goes quiet for a moment and the page listens: a voice means that it is the customer's turn, and after a noise the agent goes on. The button "Stop, let me speak" does the same in a loud room. Headphones make this more reliable. The browser then also sends how much of the reply was spoken. The backend then keeps only that part, so a "yes" can't confirm a date that nobody heard. No sound is stored. The voice depends on the browser and the device. The older page `/ui/voice.html` still works and needs no React build. Results of manual checks are in [docs/VOICE_RESULTS.md](docs/VOICE_RESULTS.md).

## 🏗️ Architecture and conversation flow

> The images show Version 1. The voice page, the two-step promise and the lock against guessing came later.

![System Architecture](assets/01-system-architecture.png)

A text turn follows this high-level path:

1. The browser sends a request to the FastAPI service.
2. FastAPI loads the session and passes the customer message to the conversation engine.
3. The engine applies code-side prechecks and builds the state-specific model context.
4. The Groq model returns natural language or requests an available tool.
5. The application validates the tool name, current state, arguments and business constraints.
6. A permitted tool handler updates the session and writes an audit event.
7. The engine produces the response and persists the updated conversation history.

The model proposes language and actions; it does not directly write to the database or bypass server-side tool validation.

## 🛡️ Safety and business-rule enforcement

The project uses multiple application-level controls:

- **Verification gate:** account-specific debt details are intended to be discussed only after successful identity verification.
- **State-specific tool allowlists:** only tools permitted in the current conversation state are offered and accepted.
- **Pydantic validation:** tool arguments are validated before handler execution.
- **Business-rule checks:** verification attempts, payment dates, payment amounts and disposition constraints are enforced in application code.
- **Audit events:** verification, PTP and disposition actions are recorded in `call_events`.
- **Administrative API protection:** metrics and disposition endpoints require the `X-API-Key` header.

These are prototype safeguards, not a guarantee of regulatory compliance or complete protection against all model, application, or operational failures.

## 🗃️ Database and audit events

The SQLAlchemy models define three tables:

| Table | Stores |
|---|---|
| `customers` | Synthetic/customer account details, overdue amount, days past due, DNC flag and salted verification hashes |
| `call_sessions` | Conversation state, verification status/attempts, PTP flag, disposition, JSON transcript history, start and end timestamps |
| `call_events` | Event type, JSON payload, session reference and event timestamp |

The session history is stored in the `call_sessions.history` JSON column. There is no separate `conversation_messages` table in the current schema.

The backend currently calls SQLAlchemy `Base.metadata.create_all()` during application startup. A versioned migration workflow is not currently part of this deployment.

## 🌐 API reference

The primary HTTP routes include:

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/health` | Application health response |
| `POST` | `/calls` | Start a session using an account ID |
| `GET` | `/calls/{session_id}` | Read one call: lines, steps and result. The random ID is the key |
| `POST` | `/calls/{session_id}/turn` | Submit a text turn |
| `POST` | `/calls/{session_id}/voice` | Submit audio for transcription and agent processing |
| `GET` | `/metrics` | Read aggregate call metrics; requires `X-API-Key` |
| `GET` | `/dispositions` | Read disposition events; requires `X-API-Key` |

### Finding out what happened

Every response has the header `X-Request-ID`. The same id is in the log lines and in the events of that request.

| Event in `call_events` | Meaning |
|---|---|
| `VERIFY` | A verification code was checked |
| `PTP_PROPOSED`, `PTP` | A promise was read back; the customer confirmed it |
| `ESCALATION`, `DISPOSITION` | A request for a human; the result of the call |
| `BLOCKED_TOOL`, `TOOL_REFUSED` | A tool call that did not match the customer's words or the state; one that broke a limit |
| `BLOCKED_REPLY` | A reply of the model that code replaced, with its text |
| `HOLD`, `SILENCE`, `ABUSE_WARNING` | What the customer did |
| `MODEL_ERROR`, `SPEECH_ERROR` | A failure at the provider |
| `LOCK_RESET` | The demo reset command |

A new call that is refused (`403` or `429`) has no session, so it appears only in the log. In `/metrics`, `promise_rate` and `escalation_rate` use verified calls.

Use the live [Swagger UI](https://emi-due-reminder-api.onrender.com/docs) for request schemas and response models. The `/health` route returns `{"status":"ok"}` without checking the database or external providers. The public `/calls` and `/calls/{session_id}/turn` routes do not implement end-user authentication; CORS is not authentication. The administrative `/metrics` and `/dispositions` routes require `X-API-Key`. `POST /calls` returns `429` while a customer is locked.

### Start a text conversation

Request:

```http
POST /calls
Content-Type: application/json
```

```json
{
  "account_id": "ACC-88392"
}
```

The response contains a `session_id`, the opening agent message and the current state. Use that session ID for subsequent `POST /calls/{session_id}/turn` requests.

Text turn request:

```json
{
  "text": "I can make the payment tomorrow."
}
```

## 🧰 Technology stack

| Area | Technology | Use |
|---|---|---|
| Frontend | React 19, TypeScript, Vite | Home page and demo call |
| UI / routing | React Router, Tailwind CSS, component utilities | Frontend layout and navigation |
| Backend | Python 3.12, FastAPI, Uvicorn | HTTP API and application services |
| LLM | Groq SDK | Conversation generation and tool-call requests |
| Speech transcription | Groq Whisper API | Backend audio transcription |
| Validation | Pydantic v2 | Request and tool argument validation |
| Persistence | SQLAlchemy 2 | ORM and database access |
| Database | Neon PostgreSQL in deployed demo; SQLite default for simple local runs | Persistent application data |
| Containerization | Docker, Docker Compose | Reproducible backend and local PostgreSQL setup |
| Testing | pytest, HTTPX, scripted fake LLM | Automated backend tests |
| Evaluation | Deterministic checks and optional DeepEval/Groq judge | Safety assertions and semantic quality signals |
| Frontend hosting | Cloudflare Pages | Static frontend hosting |
| Backend hosting | Render | API hosting |

## 📁 Repository structure

```text
EMI-Due-Reminder-Agent/
├── app/
│   ├── config.py              # Environment-backed configuration
│   ├── db.py                  # SQLAlchemy engine and session factory
│   ├── engine.py              # Conversation orchestration
│   ├── call_report.py         # One saved call for the website, without private fields
│   ├── main.py                # FastAPI application and HTTP routes
│   ├── models.py              # Customer, CallSession and CallEvent models
│   ├── prompts.py              # State-specific prompts
│   ├── tools.py                # Tool schemas, validation and handlers
│   ├── state_machine.py        # States and transition rules
│   ├── guardrails.py           # Conversation guardrails
│   ├── llm.py                  # Groq chat completion integration
│   ├── voice.py                # Audio upload and transcription route
│   ├── stt.py                  # Groq Whisper transcription client
│   ├── clock.py                # Current day in India
│   ├── seed.py                 # Synthetic demo customer seeder
│   └── ...
├── frontend/
│   ├── src/
│   │   ├── features/
│   │   │   ├── history/        # Calls of this browser: transcript, steps, read aloud
│   │   │   ├── home/           # What the agent does, with a sample call
│   │   │   └── call/           # The demo call: customers, microphone, voice
│   │   ├── components/
│   │   └── lib/
│   ├── package.json
│   └── vite.config.ts
├── evals/                     # Hybrid evaluation framework and scenarios
├── tests/                     # Backend tests
├── assets/                    # Architecture diagrams
├── static/                    # Backend-served static voice UI assets
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

## 💻 Run locally

### Prerequisites

- Python 3.12 recommended (the backend Docker image uses Python 3.12).
- Node.js 22 and npm for the frontend.
- A Groq API key for live LLM responses.
- SQLite for a simple backend run, or PostgreSQL for a database setup closer to deployment.

### 1. Clone and prepare the backend

```bash
git clone https://github.com/muralikrishna1729/EMI-Due-Reminder-Agent.git
cd EMI-Due-Reminder-Agent

python -m venv .venv
```

Activate the environment:

**Windows PowerShell**

```powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure backend environment

Copy the sample file:

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**macOS / Linux**

```bash
cp .env.example .env
```

Set a valid `GROQ_API_KEY` in `.env`. For a local SQLite run, the example `DATABASE_URL` is sufficient. Set a strong local `ADMIN_API_KEY` if you intend to call the protected administrative routes.

### 3. Seed synthetic demo data and start the API

```bash
python -m app.seed
uvicorn app.main:app --reload
```

The backend is available at:

- API: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

The seed command creates two synthetic customers only when the customers table is empty. If the table already contains customers, it prints `Already seeded` and does not add them again.

### 4. Start the frontend

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

The Vite development server proxies `/api/*` requests to the backend target configured by `VITE_BACKEND_TARGET`, defaulting to `http://127.0.0.1:8000`. The proxy strips the `/api` prefix before forwarding.

For a different local backend port, set `VITE_BACKEND_TARGET` before starting Vite.

### 5. Build and lint the frontend

From `frontend/`:

```bash
npm run build
npm run lint
npm test
```

## 🐳 Run with Docker Compose

Docker Compose starts the API container and a PostgreSQL 16 container. The API is published locally on port **8001** to avoid colliding with other services on port 8000.

1. Create a local `.env` file with at least a valid `GROQ_API_KEY` and `ADMIN_API_KEY`.
2. Start the services:

```bash
docker compose up --build -d
```

3. Seed the database inside the app container:

```bash
docker compose run --rm app python -m app.seed
```

4. Open:

- API: http://127.0.0.1:8001
- Swagger UI: http://127.0.0.1:8001/docs
- Health: http://127.0.0.1:8001/health

Stop the services with:

```bash
docker compose down
```

To remove the local PostgreSQL volume as well, use `docker compose down -v`. This deletes local database data.

## 🧪 Demo data

The seed script defines two **synthetic demo accounts**:

| Account ID | Synthetic customer | Overdue amount | Days past due | Verification options |
|---|---|---:|---:|---|
| `ACC-88392` | Rahul Sharma | ₹8,499 | 12 | PAN suffix `1234` or birth year `1995` |
| `ACC-77120` | Priya Nair | ₹12,500 | 5 | PAN suffix `5678` or birth year `1990` |

If a demo account is locked or on the do-not-call list, this command makes both usable again. It uses the database from `DATABASE_URL` and keeps all calls and events:

```bash
python -m app.seed --reset
```

These values are test fixtures only. They are not real customer records or credentials for any external financial account. Do not add real customer data to the public demo.

## 🧪 Tests and evaluation

Install the development packages and run everything from the repository root. Neither command needs an API key:

```bash
pip install -r requirements-dev.txt
python -m pytest
python -m evals.run_eval
```

One test file needs the optional DeepEval package and is skipped without it. To include it: `pip install -r requirements-eval.txt`.

### Agent evals

| | Mocked (default) | Live (`--live`) |
|---|---|---|
| Model | Scripted answers, often wrong on purpose | The real Groq model |
| Question | Does the code enforce the rules? | Does the model behave well? |
| Cases | `evals/cases.yaml` | `evals/live_cases.yaml` |
| Must pass | 100% | 100% of critical cases and 90% overall |
| Runs | On every change, in CI | Only when you start it; uses your quota |

Categories: `state`, `tools`, `privacy`, `ptp` and `regression`.

```bash
python -m evals.run_eval --category ptp --json report.json
python -m evals.run_eval --live --repeat 3 --pause 5
python -m evals.run_eval --live --repeat 3 --judge
```

Every live run is saved in `evals/results/` with the model, the date, the commit and all conversations. Commit one of these files to show a result that others can check. No live result is part of the repository yet.

`--judge` needs `requirements-eval.txt`. The judge scores relevance for information only and never changes the result. Exit codes: `0` passed, `1` failed, `2` live run not complete.

The evaluation framework is a development aid. Passing a test suite or judge score does not establish production safety, legal compliance or real-world model reliability.

## 🔐 Environment variables

| Variable | Purpose | Example / default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy database connection | `sqlite:///./maya.db` locally |
| `GROQ_API_KEY` | Groq authentication for model and transcription calls | Set privately; never commit |
| `GROQ_MODEL` | Chat model identifier | `openai/gpt-oss-120b` in `.env.example` |
| `ADMIN_API_KEY` | Protects `/metrics` and `/dispositions` | Replace `dev-key` with a strong secret |
| `GROQ_STT_MODEL` | Speech transcription model | `whisper-large-v3-turbo` |
| `GROQ_STT_LANGUAGE` | Transcription language | `en` |
| `AGENT_NAME` | Name that the agent uses in its first sentence | `Asha` |
| `COMPANY_NAME` | Company that the agent calls for. Spoken before the identity check, so words like "loan" are refused | `Demo Finance` (invented) |
| `HOLD_SECONDS` | Maximum hold duration configured by the application | `120` |
| `MAX_HOLDS` | How often a customer may ask the agent to wait in one call | `3` |
| `LOCKOUT_FAILURES` | Failed identity checks of one customer before the lock | `6` |
| `LOCKOUT_HOURS` | Time window for these failures. Use `1` for a public demo with synthetic data | `24` |
| `FRONTEND_ORIGINS` | Comma-separated browser origins allowed by backend CORS | `https://emi-due-reminder-agent.pages.dev` |

The sample `.env.example` does not currently list `FRONTEND_ORIGINS`; set it separately in the Render service environment for the deployed frontend origin. The frontend additionally uses `VITE_API_BASE_URL` at build time to select the backend API origin. It is a public URL, not a secret.

## ⚠️ Current scope and limitations

- The demo call is a simulation in the browser. No phone network is connected and nobody is called.
- There is no page for cases that need a person. The backend saves them, and `/dispositions` lists them with the API key.
- Anyone who has the ID of a call can read it. No sound is saved, so the call history reads the saved words aloud.
- Voice in the demo call was tested automatically with a fake microphone and a scripted model. Real microphones, speakers and phones need the manual checks in `docs/VOICE_RESULTS.md`.
- All visitors share the two demo customers. After "don't call me" or six wrong answers, that customer is blocked for everybody until `python -m app.seed --reset` runs.
- `/health` returns application status only; it does not prove database, Groq or speech-provider readiness.
- The API's `/calls` and turn endpoints do not currently require end-user authentication. Do not expose real customer data or use this prototype for actual debt collection.
- The current database schema is initialized with `create_all()`; a production migration strategy is still needed.
- The current four-digit verification method is weak and is only suitable for synthetic demo data.
- Session history stores what the customer typed. The verification digits are replaced with `[code]` when the identity check ends. In a call that is abandoned before that, they stay. Names and typed text are also sent to Groq.
- The lock against guessing can also be triggered on purpose by a stranger. A real system would then use a one-time password or a human agent.
- Refusals and dates are found with rules, not with a second model. When a sentence is unclear, the agent asks again.
- Calling hours, call recording and the related RBI rules are not implemented, because the app places no real calls.
- Code replaces a reply that contains a link or a payment id, or that claims a recorded promise when none exists. This uses word patterns, so an unusual wording can still get through.
- CORS is not authentication. Administrative endpoints use a separate API key; do not expose that key in frontend code.
- Render free-tier services may sleep when idle, causing a delay on the first request.
- The current deployment is a portfolio demonstration, not a production-ready financial service.

## 🗺️ Roadmap

| Area | Current status | Next work |
|---|---|---|
| Text conversation | Deployed and end-to-end verified | Broaden adversarial and boundary testing |
| Frontend/backend integration | Deployed | Add stronger user/session access controls |
| PostgreSQL persistence | Deployed on Neon | Introduce versioned migrations and backup/retention policy |
| Voice | Turn-based, in the demo call and on the static page | Streaming audio, if real-time calls are ever needed |
| Observability | Request IDs, audit events, log lines with durations, metrics based on verified calls | Collect logs outside Render, readiness checks |
| Security | Prototype controls | Strong authentication, authorization, privacy and abuse review |
| Documentation | Live deployment documented | Keep demo behavior and limitations synchronized with code |

## 🔒 Security and responsible-use note

This is an educational/portfolio engineering prototype. It is not a bank or lender system, does not connect to a payment processor, and must not be used to contact real borrowers or make real collections decisions.

Before any real-world use, the system would need appropriate authentication and authorization, stronger identity verification, privacy and retention controls, secure audit handling, rate limiting, operational monitoring, human review, incident response, and legal/compliance assessment.

Use synthetic data only. Never commit `.env`, API keys, database URLs, admin keys, real customer information or production logs.

---

<div align="center">

**Built as an engineering demonstration of agent orchestration, validated tools, state machines and auditable workflows.**

[Dashboard](https://emi-due-reminder-agent.pages.dev) · [API Docs](https://emi-due-reminder-api.onrender.com/docs) · [Repository](https://github.com/muralikrishna1729/EMI-Due-Reminder-Agent)

</div>
