# Phase 1 spec: backend core

## Scope

- `uv` project in `backend/` (FastAPI, Pydantic, pytest, ruff; exact versions).
- Pydantic `Claim` model matching `data/enol_claims.json`; enums `CauseCode` (10), `Liability` (FAULT, NON_FAULT, SPLIT), `ClaimStatus` (new, triaged, decided).
- SQLite from plain SQL migrations; `ClaimRepository` is the only code that runs SQL.
- Live feed: `ClaimSource` interface, `ReplaySimulator` that replays the JSON in time order, sped up. Claims go on an `asyncio.Queue`; a worker validates, stores, and broadcasts.
- WebSocket hub at `/ws`.
- Endpoints: `GET /api/health`, `GET /api/claims?status=`, `GET /api/claims/{id}` (404 if missing), `POST /api/feed/play|pause`, `POST /api/feed/speed`.

Not in this phase: priority, LLM, decisions, frontend.

## Decisions

- **Raw JSON plus flat columns.** `claims.payload` keeps the full record unchanged as evidence. Fields we filter or sort on (received time, status, vulnerable, injury, represented, drivable, commercial, TP insurer, cost) are also normal columns.
- **Suggestion and decision are separate.** `assessments` holds what the system suggested (one row per run, never overwritten), `decisions` what a handler chose, `audit_events` every step (append-only), `llm_calls` cost, latency and outcome per model call.
- **Validate at the boundary.** Every feed record goes through `Claim`. Extra unknown fields are ignored so the feed can grow; missing or wrong-typed fields are rejected and logged, not crash the worker.
- **Idempotent ingest.** Same `claim_id` twice is stored once (feeds can redeliver).
- **Source is an interface.** The simulator can be swapped for Kafka or Event Hubs without touching the worker.
- **Events are small.** WebSocket messages are `{type, claim_id, data}`; the client fetches full details over REST.

## Done when

- `uv run ruff check . && uv run pytest -q` pass in `backend/`.
- Tests cover: all 50 records parse; a bad record is rejected; repository round-trip; duplicate insert keeps one row; status filter; migrations run twice safely; the endpoints and 404; a WebSocket client receives `claim.received` when a claim is ingested.
- `uv run uvicorn app.main:app` starts; pressing play makes claims appear in `GET /api/claims` and on `/ws`.
- No SQL outside `app/db/`.
