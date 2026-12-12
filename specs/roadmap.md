# Roadmap

Five phases. Each phase gets its own branch and one short spec (`specs/YYYY-MM-DD-<name>/spec.md`: scope, decisions, done-when), then code and tests, then merge.

Deadline: submit by **Sun 13 Dec 2026, 11:45**.

---

## Phase 1: Backend core
- [x] FastAPI app, `uv` project, ruff, pytest
- [x] Pydantic `Claim` model; SQLite schema: `claims`, `assessments`, `decisions`, `audit_events`, `llm_calls`
- [x] Repository (the only place with SQL); `GET /api/claims`, `GET /api/claims/{id}`, `GET /api/health`
- [x] `ClaimSource` interface + replay simulator (play, pause, speed); `asyncio.Queue` event bus
- [x] `/ws` WebSocket hub pushing `claim.received` events (`claim.updated` arrives with triage in Phase 2)

## Phase 2: Triage (rules + LLM)
- [x] Priority scorer: weights in config, score, band P1–P4, reasons; vulnerable customer is always P1
- [x] Data checks: text vs damage area, vehicle count, missing cost, no photos
- [x] Rules-only cause-code baseline (keywords), used for fallback and evaluation
- [x] LangGraph pipeline: validate → rules → classify (LLM) → [fallback] → cross-check → score
- [x] Structured LLM output (cause code, liability, confidence, evidence); `live` / `replay` / `fake` modes; every call logged

## Phase 3: Handler actions and questions
- [x] Confirm or override a suggestion (override needs a reason); status new → triaged → decided
- [x] Append-only audit trail per claim
- [x] Question box: LLM fills a typed `QuerySpec`, code runs parameterised SQL; never LLM-written SQL
- [x] Workload endpoint: counts by status and band, claims per hour

## Phase 4: Dashboard (React)
- [x] Live priority queue over WebSocket
- [x] Claim detail: indicators, priority reasons, suggestion with evidence, flags, audit timeline
- [x] Decision form, workload panel, question box, feed controls

## Phase 5: Evaluation and delivery
- [ ] Hand-labelled set for all 50 claims; accuracy, macro F1, confusion matrix; rules baseline vs LLM
- [ ] Cost and latency per claim
- [ ] README, `docs/ARCHITECTURE.md`, `docs/EVALUATION.md`
- [ ] Docker Compose (if time)

---

Later (not planned): authentication and roles, Postgres, Kafka, second-model comparison, LLM-as-judge, feeding overrides back into the labelled set.
