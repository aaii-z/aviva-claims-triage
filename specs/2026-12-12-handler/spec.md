# Phase 3 spec: handler actions and questions

## Scope

| Method | Path | Does |
|---|---|---|
| POST | `/api/claims/{id}/decision` | Handler confirms or overrides the suggestion |
| GET | `/api/claims/{id}/decisions` | All decisions for a claim, newest first |
| GET | `/api/claims/{id}/audit` | Every audit event for a claim, in order |
| GET | `/api/workload` | Counts, trends and AI health for the overview |
| POST | `/api/questions` | Free-text question over the claims |

Also: the server starts with a fresh database by default (`RESET_DB_ON_START=true`), because the feed replays from the first claim on every start.

Not in this phase: login, handler assignment, frontend.

## Decisions

### Decisions
- Body: `handler`, `cause_code`, `liability`, optional `reason`. **Agreed** = both match the latest suggestion. **Override needs a reason** (at least 10 characters), so every disagreement with the AI is explained.
- Only a `triaged` or `decided` claim can be decided (409 otherwise). Deciding again adds a new row; the latest counts. Nothing is updated in place.
- Decision row, status `decided` and audit event are written in one transaction; then `claim.updated` is pushed.
- No login yet: `handler` is a name in the body. Production: take it from the identity provider.

### Workload
- Open claims by band and status, uncertain open claims, decided count.
- Received and decided per hour of the feed day (the trend).
- **Agreement rate**: share of decisions that confirmed the AI. A falling rate is the first sign the model or the data has drifted.
- AI health: LLM calls, failures, fallback share, total cost, mean latency.

### Question box
- **The LLM never writes SQL.** It fills a typed `QuerySpec`; our code turns it into parameterised SQL over a fixed list of columns.
- `QuerySpec`: filters (band, status, cause code, liability, uncertain, vulnerable, injury, represented, drivable, commercial, third-party insurer, cost range, received time range), `group_by` (none, band, status, cause code, liability, insurer, hour), `metric` (count, total cost, average cost), `sort`, `limit` (max 50), `interpretation` (one sentence: how the question was read), and `unsupported` + reason.
- The prompt gives the feed date (2026-03-23) so "this morning" can be turned into a time range.
- The answer text is built by our code from the results, not written by the LLM, so numbers cannot be invented. The response shows the question, the `QuerySpec`, the answer and the matching claims, so the handler can see exactly what was searched.
- Unsupported questions (out of scope, or asking to change data) get a clear refusal with examples of what can be asked.
- Same `live` / `replay` / `fake` modes and `llm_calls` logging as triage. Question length max 500 characters.

### Shared LLM client (added while building)
- Triage and the question box need the same things: structured output, cost and latency logging, the replay cache. That moved into one `app/llm/client.py` (`LiveLLM`, `ReplayLLM`, `FakeLLM` behind one `StructuredLLM` interface). Each feature now owns only its prompt and output schema.
- The cache key now includes the whole system prompt, so editing a prompt can never replay a stale answer. The Phase 2 cache was regenerated.

## Done when

- `uv run ruff check . && uv run pytest -q` pass.
- Tests: confirm vs override; override without reason → 422; decide a `new` claim → 409; unknown claim → 404; decision + status + audit in one go; `claim.updated` pushed; audit endpoint order; workload numbers on a known set; `QuerySpec` → SQL for each filter, group-by and metric; unknown insurer matches case-insensitively; a spec cannot inject SQL (values are parameters); unsupported question refused.
- Live: the brief's two example questions ("high-value claims involving Competitor X this morning", "claims where the recommended liability is uncertain") and three more give correct answers; replies cached for replay.
