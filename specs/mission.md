# Mission

ENOL Liability Triage helps motor liability handlers deal with new online claims (ENOL) **in the right order and with the reasoning visible**.

## The problem

Claims arrive all day through the online journey. A handler has to read each one, judge early liability, pick a cause code and spot the urgent ones: injured people, vulnerable customers, solicitors already involved, cars that cannot be driven, high costs. Done by hand, urgent claims can wait behind routine ones, and the reasons behind early decisions are not recorded in one place.

## What we do

1. **Receive** claims from a live feed as they arrive.
2. **Prioritise** each claim with transparent, rule-based scoring. Every score lists its reasons.
3. **Suggest** a cause code and liability outcome from the claim text, with a confidence level and the evidence behind it.
4. **Flag** conflicts and gaps (text that disagrees with the data, missing cost, missing evidence).
5. **Let the handler decide.** They confirm or change the suggestion; a change needs a reason. Every step is audited.
6. **Show the workload**: counts by status and priority, and trends through the day.
7. **Answer questions** about the claims in plain English, safely.

## Who we serve

- **Liability handlers**: work the queue, review suggestions, submit decisions.
- **Team leads**: watch workload, backlog and how often handlers disagree with the AI.
- **Risk and audit**: see who decided what, when, and on what evidence.

## Principles

- **Human in the loop.** The system suggests; a handler decides. Nothing is auto-decided.
- **Deterministic where possible.** Priority is rules, not an LLM, so it is reproducible and explainable.
- **Transparent.** Every priority, suggestion and decision shows its reasons.
- **Fail safe.** If the LLM fails or is unsure, the claim falls back to "needs review"; it never blocks the queue.
- **Treat customers fairly** (FCA Consumer Duty). Vulnerable customers are always top priority.
- **Data minimisation.** Only the fields needed for the task are sent to the LLM; no names or IDs.

## What success looks like

- Urgent claims reach the top of the queue within seconds of arriving.
- A handler can see *why* a claim is urgent and *why* the AI suggests a liability, in one view.
- Measured suggestion accuracy against a hand-labelled set, reported alongside a rules-only baseline.
- A complete audit trail for every claim.
