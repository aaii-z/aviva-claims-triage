# Roadmap

Each phase is a small, shippable slice: its own branch, a spec folder (`specs/YYYY-MM-DD-<name>/` with `requirements.md`, `plan.md`, `validation.md`), tests, then merge.

Deadline: submit by **Sun 13 Dec 2026, 11:45**.

---

## Phase 1: Backend skeleton and data
- [ ] FastAPI app, `uv` project, ruff, pytest
- [ ] Pydantic `Claim` model matching `enol_claims.json`
- [ ] SQLite schema and migrations: `claims`, `assessments`, `decisions`, `audit_events`, `llm_calls`
- [ ] Repository class; `GET /api/claims`, `GET /api/claims/{id}`, `GET /api/health`

## Phase 2: Live feed and WebSocket
- [ ] `ClaimSource` interface; `ReplaySimulator` (play, pause, speed)
- [ ] Event bus; ingest worker stores claims and publishes events
- [ ] `/ws` WebSocket hub; `claim.received`, `claim.updated` events
- [ ] Simulator controls: `POST /api/feed/{play|pause|speed}`

## Phase 3: Rule-based priority and checks
- [ ] Priority scorer: weights in a config file, score, band (P1–P4), reasons
- [ ] Floor rule: vulnerable customer is always P1
- [ ] Data-quality checks: text vs damage area, vehicle count, missing cost, no attachments
- [ ] Rules-only cause-code baseline (keywords), used for evaluation and fallback

## Phase 4: LLM triage pipeline (LangGraph)
- [ ] Graph: validate → rules → classify (LLM) → [fallback] → cross-check → score
- [ ] Structured output: cause code, liability, confidence, evidence quotes
- [ ] `live` / `replay` / `fake` LLM modes; every call logged to `llm_calls` (model, tokens, cost, latency, outcome)

## Phase 5: Handler decisions and audit
- [ ] `POST /api/claims/{id}/decision`: confirm or override; override needs a reason
- [ ] Append-only `audit_events` for every step; `GET /api/claims/{id}/audit`
- [ ] Status flow: new → triaged → decided

## Phase 6: Dashboard (React)
- [ ] Live, priority-ordered queue (WebSocket)
- [ ] Claim detail: indicators, priority reasons, suggestion with evidence, flags
- [ ] Decision form; audit timeline
- [ ] Workload panel: counts by status and band, claims per hour; feed controls

## Phase 7: Question box
- [ ] LLM fills a typed `QuerySpec` (filters, group-by, metric); never writes SQL
- [ ] Parameterised SQL built from the spec; answer + matching claims + the spec shown
- [ ] Unsupported or unsafe questions are refused clearly

## Phase 8: Evaluation and observability
- [ ] Hand-labelled set for all 50 claims
- [ ] Report: accuracy, macro F1, confusion matrix; rules baseline vs LLM (vs a second model)
- [ ] Cost and latency per claim; LLM stats panel in the dashboard

## Phase 9: Packaging and docs
- [ ] Docker Compose; one-command run
- [ ] README, ARCHITECTURE, API, EVALUATION, LIMITATIONS docs
- [ ] CI workflow (lint, types, tests)

## Phase 10: Presentation
- [ ] Short deck: approach, architecture, AI and rules, evaluation, risks and limits
- [ ] Demo script and backup recording

---

Later (not planned): authentication and roles, Postgres, Kafka, handler assignment, LLM-as-judge for explanations, feedback loop from overrides into the labelled set.
