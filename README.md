# ENOL Liability Triage

**TL;DR**
- **What:** claims ranked P1 to P4 with their reasons, plus an AI-suggested cause code and liability with quoted evidence. The handler decides.
- **Run:** `docker compose up --build`, then open http://localhost:8080. Replay mode by default, so no API key is needed.
- **Stack:** FastAPI, LangGraph, SQLite, React + TypeScript, WebSocket.
- **Result:** gpt-4.1-mini gets cause and liability both acceptable on **19 of 20** new claim texts (95%), for about $0.40 per 1,000 claims.
- **Quality:** 88 backend tests and the evaluation run in CI. Every step is audited, and the LLM never writes SQL.

A live triage dashboard for motor liability handlers. New online claims (ENOL) arrive on a feed. Each one gets:
- a **priority** from transparent rules, with its reasons;
- an **AI-suggested cause code and liability**, with the evidence quoted from the claim;
- **flags** where the data or the suggestion looks doubtful.

The handler confirms or overrides the suggestion, and every step is audited. A question box answers plain-English questions about the claims without ever letting the LLM write SQL.

![Dashboard with an uncertain claim open](docs/screenshots/dashboard-uncertain-claim.png)

## How it works

![Architecture: feed, queue, services, repository, SQLite, LLM and the React dashboard](docs/architecture.png)

Claims flow from the feed through ingest and triage into SQLite. Every change is pushed to the dashboard over a WebSocket, and the handler reads, decides and asks questions over REST. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it

**With Docker** (nothing else to install):

```bash
cp .env.example .env          # optional: replay mode is the default
docker compose up --build
```

Open http://localhost:8080 (API docs at http://localhost:8000/docs).

**Without Docker** you need **Python 3.13+** with [uv](https://docs.astral.sh/uv/), and **Node 22+** with npm.

```bash
cp .env.example .env          # replay mode by default: no API key needed, and offline once installed

# terminal 1: backend on http://localhost:8000 (API docs at /docs)
cd backend
uv sync
uv run uvicorn app.main:app

# terminal 2: frontend on http://localhost:5173
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, type your name in the header and press **Start feed**. Claims appear, get triaged and re-order live. Use the speed menu to replay the whole day in about a minute.

### LLM modes (`LLM_MODE` in `.env`)

| Mode | What it does |
|---|---|
| `replay` (default) | Uses the saved model replies in `data/llm_cache/`. Offline, free, the same every time. Saved: the 50 sample claims and 10 questions, including the three example buttons. Any other question needs `live` mode; in replay it gets "could not interpret". |
| `live` | Calls the model through OpenRouter and saves each reply. Needs `OPENROUTER_API_KEY`. |
| `fake` | A deterministic stub, used by the tests |

The model is set by `LLM_MODEL` (default `openai/gpt-4.1-mini`; see the evaluation for why).

### Tracing with Langfuse (optional)

Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` in `.env` (Langfuse Cloud or a [self-hosted](https://langfuse.com/self-hosting) server). Each claim then appears as one trace: a span per graph step, with the model call (prompt, output, tokens, cost) inside `llm_classify`. Questions appear as their own traces. It works in every LLM mode. With no keys, tracing is off.

## Check it

```bash
cd backend && uv run ruff check . && uv run pytest          # 88 tests
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
cd backend && uv run python -m scripts.evaluate             # accuracy vs labelled sets, offline
```

GitHub Actions runs the same checks on every push (`.github/workflows/ci.yml`) and publishes both Docker images to GitHub's registry (ghcr.io), and to Docker Hub when the repo has `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` secrets.

## What is in it

| Brief | Where |
|---|---|
| 1. Prioritised backlog | Live queue: P1 to P4, then score, then oldest |
| 2. Claim details and indicators | Detail panel: facts, indicator chips, flags |
| 3. Suggested liability and cause code | LangGraph pipeline: keyword rules + LLM + cross-checks, with a rules fallback |
| 4. Priority and reasons | Points table in `backend/app/triage/priority.py`; every claim lists its reasons |
| 5. Update and confirm decisions | Decision form. An override needs a reason. History is kept. |
| 6. Workload overview | Counts by band and status, claims per hour, agreement rate, AI cost and failures |
| 7. Free-text questions | Typed, or spoken with the microphone button (browser speech recognition). The LLM fills a typed query spec; our code runs parameterised SQL and writes the answer |
| Real-time | WebSocket push (`claim.received`, `claim.updated`), reconnect with reload |
| Audit | Append-only `audit_events` table (database triggers block edits) |

## Results in one line

On 20 new texts, labelled by me, the app's model (`gpt-4.1-mini`) gets the cause and liability both acceptable for **19 of 20 (95%)**. That compares with 12 of 20 (60%) for `gpt-4.1-nano` and 5 of 20 (25%) for keyword rules. It costs about **$0.40 per 1,000 claims** and takes **1.6 s** per claim. See [docs/EVALUATION.md](docs/EVALUATION.md).

## Docs

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): layers, the life of a claim, data model, safety, pilot vs production
- [docs/EVALUATION.md](docs/EVALUATION.md): method, results, limits, next steps
- [docs/problem-statement.md](docs/problem-statement.md): the brief
- [specs/](specs/): how it was built. I used spec-driven development with Claude Code. Each phase has a short spec (scope, decisions, done-when) written before the code; see `roadmap.md`.

## Layout

```
backend/
  app/
    api/         HTTP + WebSocket routes (no logic, no SQL)
    services/    ingest, triage, decisions, questions
    db/          repository (the only SQL), query builder, migrations
    triage/      rules, LLM step, checks, priority, LangGraph graph
    questions/   QuerySpec schema and prompt
    llm/         one client: live / replay / fake, cost + latency logging, optional Langfuse tracing
    feed/        claim source interface + replay simulator
    realtime/    WebSocket hub
    domain/      Pydantic models
  scripts/       triage_all.py, evaluate.py
  tests/
frontend/src/    React + TypeScript: hooks.ts (live data), queue.ts, components/
data/            sample claims, labelled eval sets, saved LLM replies
docs/  specs/
```

## Before production

This is a pilot. The main changes for production:

- **Sign-in and roles** through the company identity provider (for example Entra ID), and claim locking so two handlers can't decide the same claim at once.
- **Durable infrastructure:** Postgres instead of SQLite, and a message queue with separate triage workers instead of the in-process queue.
- **Data protection:** PII redaction before text reaches the model or the traces, an approved model in a UK region, and Langfuse self-hosted inside the company network.
- **A bigger evaluation set** labelled by claims experts, run in CI on every prompt or model change.

More detail in [ARCHITECTURE.md](docs/ARCHITECTURE.md#pilot-vs-production).
