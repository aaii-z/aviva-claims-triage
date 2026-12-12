# Phase 2 spec: triage (rules + LLM)

## Scope

When a claim is stored, a LangGraph pipeline turns it into an **assessment**: cause code, liability, confidence, evidence, flags, priority score, band and reasons. The assessment is saved, the claim becomes `triaged`, and the dashboard gets a `claim.updated` event. The queue (`GET /api/claims`) is now sorted by priority.

```
START → validate ─ok→ rules → llm_classify ─ok→ cross_check → score → END
            │                     └─failed→ fallback ─┘          ▲
            └─invalid (no usable text) ─────────────────────────┘
```

| Node | Job |
|---|---|
| `validate` | Data checks (missing cost, no photos, "unknown"/"culprit" text but third-party details given). Builds the minimised LLM input. Empty or huge text → `invalid`. |
| `rules` | Keyword baseline: cause code + typical liability from the brief's table. |
| `llm_classify` | One structured-output call: cause code, liability, confidence 0–1, evidence quotes, short rationale. |
| `fallback` | LLM failed or gave invalid output → use the rules baseline, `source = rules_fallback`. |
| `cross_check` | Suggestion vs data: rear-end not-at-fault but no rear damage; multi-vehicle but < 2 third-party vehicles; evidence quote not in the text; LLM and rules disagree. Sets `uncertain`. |
| `score` | Priority points, band, reasons; floor rule. |

Not in this phase: handler decisions, question box, frontend, evaluation set.

## Decisions

- **Workflow, not agent.** Fixed path, so every claim is processed the same, auditable way. The LLM does one job inside one node.
- **Priority is rules, not LLM.** Same input, same score. Points (one table at the top of `priority.py`):

  | Indicator | Points |
  |---|---|
  | Vulnerable customer | 30 |
  | Injury (policyholder or third party) | 20 |
  | Medical attention sought | 10 |
  | Third party represented (solicitor) | 15 |
  | Vehicle not drivable | 15 |
  | Pedestrian or cyclist involved | 15 |
  | Cost ≥ £10k / £5k–10k / unknown | 20 / 10 / 5 |
  | Commercial vehicle | 5 |
  | Suggestion uncertain | 10 |

  Bands: P1 ≥ 60, P2 40–59, P3 20–39, P4 < 20. **Floor rule: a vulnerable customer is always P1** (FCA Consumer Duty). Every point added is listed as a reason.
- **Uncertain** if any: confidence < 0.7, a cross-check conflict, LLM ≠ rules on cause code, or fallback used. Self-reported confidence is weak on its own, so it is only one of four signals.
- **Data minimisation.** The LLM gets only the circumstances text, damage areas, third-party present, number of vehicles, police reported. No names, IDs or policy numbers.
- **Prompt injection.** The prompt says the claim text is data, not instructions; output is forced into the schema, so the model cannot do anything except fill those fields.
- **LLM client:** the `openai` SDK pointed at OpenRouter, `chat.completions.parse` with the Pydantic output model. Gives direct access to token usage and cost. No LangChain wrapper needed.
- **Model:** `openai/gpt-4.1-mini`. Changed from `gpt-4.1-nano` after the first live run: nano got 10/50 cause codes plainly wrong (all "skidded on ice" claims as PARKED, all cyclist claims as MULTI_VEHICLE or SIDE_SWIPE); mini got them right. Cost for 50 claims: nano $0.005, mini $0.020. The cross-check flagged all 10 nano errors as uncertain. Nano stays as the comparison model for Phase 5. The prompt has a version string saved with every assessment.
- **Modes:** `live` calls the model and saves each response to `data/llm_cache/`; `replay` reads that cache (demo works offline; a cache miss goes to fallback); `fake` is deterministic for tests.
- **Every call logged** in `llm_calls`: model, prompt version, tokens, cost, latency, outcome.
- **Triage runs in the ingest consumer** after the claim is stored. Shortcut: one worker; at scale, a separate triage queue with several workers.

## Done when

- `uv run ruff check . && uv run pytest -q` pass (no network in tests: `fake` mode).
- Tests: priority points and bands on hand-made claims; floor rule; each data check and cross-check fires on a crafted case; graph takes the fallback path when the LLM raises; `invalid` path skips the LLM; an assessment row, status `triaged`, audit events and a `claim.updated` event appear after ingest; the queue is sorted by score.
- A live run over all 50 claims completes; cost and latency are in `llm_calls`; the cache is saved; a replay run gives the same assessments with no network.
