# Architecture

**TL;DR**
- **Flow:** claim feed → queue → triage → SQLite → dashboard, all in one backend process. Dashboards update live over WebSocket.
- **Triage:** a LangGraph pipeline: validate, rules, LLM suggestion, cross-checks, priority score.
- **Safe by design:** priority is a points table, not the LLM. The LLM only suggests; a handler confirms or overrides with a reason, and every step is in the audit trail.
- **Question box:** the LLM fills a typed query; it never writes SQL.
- **Ready to grow:** the feed, LLM client and WebSocket hub sit behind small interfaces, and all SQL is in one place. Each can be swapped for its production version ([Pilot vs production](#pilot-vs-production)).

## The big picture

![Architecture: feed, queue, services, repository, SQLite, LLM and the React dashboard](architecture.png)

One backend process holds everything, which makes it easy to run and demo. Each part sits behind a small interface, so it can be swapped for the production version without touching the rest (see the table at the end).

## Backend layers (`backend/app/`)

| Folder | Job | Rule |
|---|---|---|
| `api/` | HTTP and WebSocket routes | Parse input, call a service, return a model. No logic, no SQL. |
| `services/` | Business logic: ingest, triage, decisions, questions | No SQL; talks to the repository |
| `db/` | `repository.py`, `claim_query.py`, migrations | **The only place with SQL.** Every query is parameterised. |
| `triage/` | The pipeline: rules, LLM step, checks, priority | Pure functions where possible; easy to unit-test |
| `questions/` | Question box: the `QuerySpec` schema and the prompt | The LLM fills a typed spec; it never writes SQL |
| `llm/` | One client for every LLM call: `live` / `replay` / `fake` | Structured output, cost and latency logging, reply cache |
| `feed/` | `ClaimSource` interface + `ReplaySimulator` | Production: a Kafka or Event Hubs consumer, same interface |
| `realtime/` | `ConnectionHub`: WebSocket fan-out | Production: Redis pub/sub or a managed service when there are several servers |
| `domain/` | Pydantic models shared by all layers | One schema for validation, API and LLM output |

## Life of a claim

```mermaid
sequenceDiagram
    participant F as Claim feed
    participant I as Ingest
    participant T as Triage
    participant S as Decisions
    participant R as Repository + SQLite
    participant H as ConnectionHub
    participant D as Dashboard
    participant U as Handler
    F->>I: record (via asyncio.Queue)
    I->>R: save claim + audit event (one transaction)
    I->>H: claim.received
    H-->>D: new row appears
    I->>T: triage the claim
    T->>R: save assessment + LLM call + audit event
    T->>H: claim.updated
    H-->>D: priority, suggestion and flags appear
    U->>D: confirm or override (with a reason)
    D->>S: POST decision (REST)
    S->>R: save decision + status + audit event (one transaction)
    S->>H: claim.updated
    H-->>D: every open dashboard updates
```

1. **Arrive.** The simulator replays `data/enol_claims.json` in time order (speed adjustable) and puts each record on an `asyncio.Queue`.
2. **Store.** The ingest service validates the record (Pydantic) and saves it with status `new`. It writes the audit event `claim.received` in the same transaction, then pushes `claim.received` to every dashboard. Saving the same claim twice does nothing, so a replayed feed cannot duplicate claims.
3. **Triage** (LangGraph):

   ```mermaid
   flowchart LR
     validate -- ok --> rules --> llm_classify
     llm_classify -- ok --> cross_check
     llm_classify -- failed --> fallback --> cross_check
     cross_check --> score
     validate -- "invalid (empty or too-long text)" --> score
   ```

   - **rules**: a keyword guess for the cause code. Used to check the LLM's answer and as the fallback.
   - **llm_classify**: the model returns a typed `Suggestion`: cause code, liability, confidence, evidence quotes and a short rationale. It sees only five facts: the text, damage areas, whether a third party was there, how many vehicles, and whether police were told. No names, IDs, policy numbers or locations are sent.
   - **fallback**: if the call fails or returns something invalid, the rules' answer is used, labelled as such. The claim is never blocked.
   - **cross_check**: deterministic checks that can mark the suggestion **uncertain**:
     - the evidence is not quoted from the text;
     - the rules disagree;
     - the confidence is below 0.7;
     - "hit from behind" but no rear damage;
     - "multi-vehicle" with fewer than 2 other vehicles;
     - "unknown culprit" but third-party details were given.
   - **score**: the priority (see below).

   The assessment, the LLM call and the audit event are saved in one transaction, then `claim.updated` is pushed.
4. **Decide.** A handler confirms the suggestion or overrides it. An override needs a reason of at least 10 characters. The decision, the new status and the audit event are written together, then `claim.updated` is pushed. Deciding again adds a new row; nothing is edited in place.

## Priority (rules, not the LLM)

Priority must be reproducible and explainable, so it is a plain points table in `triage/priority.py`:

| Indicator | Points |
|---|---|
| Vulnerable customer | 30 (and always P1) |
| Injury / medical attention sought | 20 / +10 |
| Third party has a solicitor | 15 |
| Vehicle not drivable | 15 |
| Pedestrian or cyclist involved | 15 |
| Estimated cost ≥ £10k / £5–10k / unknown | 20 / 10 / 5 |
| Commercial vehicle | 5 |
| Suggestion uncertain | 10 |

Bands: **P1** ≥ 60, **P2** 40–59, **P3** 20–39, **P4** < 20.

The queue is ordered by band, then score, then oldest first. Every claim shows its reasons, for example "Injury +20".

## Data model (SQLite, `db/migrations/`)

| Table | Holds | Note |
|---|---|---|
| `claims` | The full record as JSON, plus copies of the fields we filter on | Status: `new` → `triaged` → `decided` |
| `assessments` | Each triage result: priority, suggestion, flags, trace, model, prompt version | One row per run; never updated |
| `decisions` | Each handler decision: who, what, agreed or overridden, the reason | A new row per decision; the latest counts |
| `audit_events` | Every step for every claim | **Append-only:** database triggers block UPDATE and DELETE |
| `llm_calls` | Every model call: tokens, cost, latency, outcome, error | Feeds the "AI health" numbers on the dashboard |

## The question box

The danger with "ask a question about the data" is letting an LLM write SQL. So it doesn't:

1. The model fills a typed `QuerySpec`. It has filters from fixed lists (band, cause, liability, uncertain, injury, insurer, cost range, time range…). It also has an optional group-by, a metric, a sort, a limit of at most 50, and a one-line "how I read your question".
2. Our code turns that spec into **parameterised SQL** from a whitelist of columns.
3. **Our code writes the answer text from the results**, so the numbers can't be invented.
4. The response shows the spec next to the answer, so the handler can see exactly what was searched.

Questions that ask to change data, or that the spec can't express, are refused with examples of what can be asked. The prompt includes the feed date, so "this morning" becomes a real time range.

## Frontend (`frontend/src/`)

React + TypeScript + Vite with plain CSS. There is no state library and no UI kit: it's one page.

- **REST for state, WebSocket for changes.** `useLiveClaims` (in `hooks.ts`) loads the queue once and merges each event into it. If the socket drops, it reconnects with back-off (1, 2, 4… up to 10 s) and reloads the queue, so no event is lost.
- `queue.ts` keeps the server's order (band, score, oldest) in one pure, unit-tested function.
- `types.ts` mirrors the backend models; `api.ts` is the only place that calls the server.
- Components:
  - `ClaimQueue`
  - `ClaimDetail`: priority reasons, the suggestion with the evidence highlighted in the text, flags, facts, audit trail
  - `DecisionForm`
  - `WorkloadBar`
  - `QuestionBox`
  - `Header`: feed controls, handler name
- Accessibility basics:
  - real buttons and labels;
  - keyboard-selectable rows;
  - colour is never the only signal;
  - new P1 claims are announced to screen readers.

## Observability

- **Per LLM call** (`llm_calls`): model, prompt version, tokens, cost in USD (as OpenRouter reports it), latency and outcome (`ok` / `invalid_output` / `error`).
- **Per claim:**
  - a trace of the pipeline steps;
  - the audit trail of every action.
- **Langfuse traces (optional, on when its keys are set):**
  - one trace per claim, with a span per graph step and the model call inside `llm_classify`;
  - one trace per question;
  - code: `app/llm/tracing.py` (`TracedLLM` wraps any LLM client; LangGraph steps come from Langfuse's LangChain callback);
  - traces include the whole claim, so real data needs a self-hosted Langfuse.
- **On the dashboard:**
  - the number of calls and failures, the fallback share, the total cost and the mean latency;
  - the **agreement rate**: how often handlers confirm the AI. A drop is the first sign the model or the data has drifted.

## Safety and risk

| Risk | What the code does |
|---|---|
| The LLM is wrong | It only suggests; a handler decides. Overrides need a reason. Uncertain claims are flagged and get +10 priority. |
| The LLM is down or slow | 30 s timeout and 1 retry, then the rules fallback. The queue keeps moving. |
| Invalid LLM output | A Pydantic schema plus a second check (evidence max 5, confidence 0–1). If either fails, the fallback runs. |
| Prompt injection in customer text | The text is passed as data in a JSON field; the prompt says to ignore instructions inside it. The output is a fixed schema, so the model can't trigger an action. |
| SQL injection through the question box | The LLM never writes SQL; the columns come from a whitelist and the values are parameters. |
| Personal data sent to a third party | Only five claim facts are sent. No names, IDs, policy numbers or locations. |
| Unfair outcomes for vulnerable customers | A vulnerable customer is always P1, whatever the score. |
| No record of who decided | An append-only audit trail with the actor, the time and the details. |

## Pilot vs production

| Here (pilot) | Production |
|---|---|
| Replay simulator | Kafka / Azure Event Hubs consumer behind the same `ClaimSource` interface |
| `asyncio.Queue`, triage inline | A durable queue and separate workers, with retries and a dead-letter queue |
| SQLite, one connection | Postgres, a connection pool, Alembic migrations |
| In-process WebSocket hub | Redis pub/sub, so several API servers can push the same events |
| Handler name typed in the header | Sign-in through the identity provider (Entra ID), roles for handler and team lead |
| Last decision wins if two handlers act at once | Claim assignment or a version check that returns 409 Conflict |
| Docker Compose on one machine; CI runs the tests and the evaluation and pushes images to ghcr.io | Deployed from the registry to a managed platform (for example Azure Container Apps), with a live-model evaluation before each release |
| OpenRouter | The approved provider (for example Azure OpenAI in a UK region), with a data agreement |
| Cost and latency in a table, optional Langfuse traces | Self-hosted Langfuse inside the company network, plus alerts on failure rate and agreement rate |
