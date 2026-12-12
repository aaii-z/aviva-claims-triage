# Tech stack

## System design

```
 Claim feed (simulator)  ──►  Event bus (asyncio.Queue)  ──►  Triage pipeline (LangGraph)
                                                                │  rules + LLM + checks
                                                                ▼
 React dashboard  ◄── WebSocket push ──  FastAPI  ◄──►  Repository  ◄──►  SQLite
        │                                  ▲
        └──────────── REST (read, decide, ask) ┘
```

- **One backend process** holds the API, the WebSocket hub, the feed simulator and the pipeline. Easy to run and demo.
- **Each layer has one job**: routers (HTTP only) → services (business logic) → repository (SQL only). The pipeline and the feed talk to the rest through interfaces, so each can be swapped.

## Core

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.13 (backend), TypeScript (frontend) | Types end to end |
| Packaging | `uv` with `pyproject.toml`, exact versions | Fast, reproducible installs |
| API | **FastAPI** | Async, typed, OpenAPI docs for free |
| Models | **Pydantic v2** | One schema for validation, API and LLM output |
| Database | **SQLite** via stdlib `sqlite3`, plain SQL migrations | Zero setup for a pilot. Postgres in production; SQL kept portable |
| Real-time | **WebSocket** (FastAPI native) | Push new claims and updates to every open dashboard |
| Event bus | `asyncio.Queue` behind an interface | Kafka / Azure Event Hubs in production, same interface |
| AI workflow | **LangGraph** | Explicit, testable steps; conditional fallback; matches the team's direction |
| LLM access | `openai` SDK pointed at **OpenRouter** (OpenAI-compatible), `chat.completions.parse` with a Pydantic schema | One key, any model; model is a config value; direct access to token usage and cost |
| Frontend | **React + TypeScript + Vite**, plain CSS | Dedicated app, fast dev loop, no UI framework needed |

## LLM modes

Set by `LLM_MODE`:

- `live`: call the model.
- `replay`: use saved responses from `data/llm_cache/`. The demo works with no network.
- `fake`: deterministic stub. Used by tests.

## Configuration (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `OPENROUTER_API_KEY` | none | Needed for `live` mode only |
| `LLM_MODEL` | `openai/gpt-4.1-mini` | Model id on OpenRouter |
| `LLM_MODE` | `replay` | `live`, `replay` or `fake` |
| `DATABASE_PATH` | `data/triage.db` | SQLite file |
| `FEED_SPEED` | `60` | Simulator speed-up (60 = 1 real second per claim minute) |
| `RESET_DB_ON_START` | `true` | Start with an empty database, since the feed replays from the first claim |

## Testing and quality

- `pytest` (+ FastAPI `TestClient`) for unit, integration and WebSocket tests.
- `ruff` for lint and format.
- Frontend: `tsc --noEmit`, `oxlint` (the current Vite template's linter) and `vitest` for pure logic.
- An evaluation script (`backend/scripts/evaluate.py`) with hand-labelled sets in `data/eval/`, separate from tests.

## Not using (and why)

- **No ORM**: a handful of tables; plain SQL is clearer to review.
- **No RAG / vector DB**: 50 structured records; questions need filters and counts, not semantic search.
- **No auth**: out of scope for the pilot; noted as a production gap.
- **No Streamlit**: the brief asks for a dedicated frontend.
- **No Kafka yet**: the in-process queue sits behind an interface; Kafka is a production swap.
