# Brainstorm

My rough ideas before writing the spec.

## Goal
Handlers get lots of ENOL claims. They need to see the urgent ones first, get a suggestion for liability and cause code, and then decide themselves.

## Stack
- FastAPI for the backend
- SQLite, because it's a pilot. Postgres later
- React for the dashboard
- LangGraph for the AI steps
- WebSocket so new claims show up live
- A simulator that plays the JSON like a live feed. In real life it's a queue (Kafka or similar)

## Priority
- Fixed rules with points, not the LLM. We need the same result every time and we must be able to explain it
- Points for injury, vulnerable customer, solicitor (represented TP), car not drivable, high cost...
- Show the reasons next to the score
- Vulnerable customer should always be at the top

## LLM
- Read the circumstances text and suggest the cause code + liability
- Question box: the LLM gives the filter conditions, my code makes the SQL. The LLM never writes SQL
- If the LLM fails or is not sure, mark the claim "needs review"

## Handler
- Confirm or change the suggestion. If changed, write why
- Save everything in an audit log

## Questions I have
- Text says "hit from behind" but no rear damage? Flag it
- How to test? Label the claims by hand and check accuracy
- Which model? A cheap one is ok for a pilot. Maybe compare two
- RAG? I don't think so, it's only 50 structured claims. Filtering is enough
- Log cost, time and errors for every LLM call
