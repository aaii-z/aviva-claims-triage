# Phase 5 spec: evaluation and delivery

## Scope

- Two labelled sets in `data/eval/`, and one script, `backend/scripts/evaluate.py`, that scores each approach on them:
  - **sample.json**: the 50 sample claims. They use only 10 different texts, so there are really 10 cases, each repeated 5 times.
  - **heldout.json**: 20 new texts written in different words, including some hard ones. Written after the rules and the prompt were fixed, and never used to change them.
- Compared: the keyword rules (the baseline), `gpt-4.1-nano` and `gpt-4.1-mini`, both run through the full pipeline (with fallback and cross-checks).
- `README.md`, `docs/ARCHITECTURE.md`, `docs/EVALUATION.md`.

Not in this phase: Docker (the run steps are two commands), LLM-as-judge, a bigger labelled set.

## Decisions

- **Why a held-out set.** I wrote the keyword rules while reading the 10 sample texts, so the rules are bound to score near 100% on them. That number proves nothing. New wording shows how each approach copes with text it has not seen.
- **Labels allow more than one answer.** One line of text often fits two cause codes (a parked car hit by a driver who drove off: parked, or hit-and-run?), and the liability is often unclear. Each case has one main label plus `also_ok`. Two scores are reported: *strict* (main label only) and *acceptable* (main label or `also_ok`).
- **Metrics:**
  - accuracy (cause and liability);
  - macro F1 for the cause code, so every class counts the same;
  - the mistakes as a list of `true → predicted` pairs (a confusion matrix without the empty cells).
- **Is "uncertain" useful?** For each model: how many wrong answers were flagged uncertain, and the accuracy on the claims that were *not* flagged. A good flag catches most mistakes while flagging few correct claims.
- **Two modes:**
  - `replay` (default): uses the saved replies; offline, free, same numbers every time.
  - `live --runs 3`: real cost and latency per call, plus how often 3 runs agree with each other (LLM answers vary between runs).
- The script writes `docs/evaluation-results.md`. `docs/EVALUATION.md` explains the method and what the numbers mean.

## Done when

- A unit test for the scoring (strict and acceptable, macro F1, uncertain catch rate).
- A live run with 3 runs is done; its replies are in the cache, so a replay run gives the same accuracy offline.
- The README run steps work from a clean clone.
- ruff and all tests pass.
