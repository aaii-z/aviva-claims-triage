# Phase 4 spec: dashboard (React)

## Scope

One page for a liability handler, in `frontend/` (React + TypeScript + Vite, plain CSS):

```
┌ Header: title, live status, feed controls (play / pause / speed), handler name ┐
├ Workload: open, P1, uncertain, decided, agreement rate, AI cost, claims per hour ┤
├ Question box: ask in plain English, see the answer, how it was read, the claims ┤
├ Queue (priority order, live) ─────────────┬ Claim detail ─────────────────────┤
│ band, score, claim, cause, liability,     │ indicators, priority reasons,      │
│ flags (vulnerable, injury, uncertain),    │ suggestion + evidence + rationale, │
│ status                                    │ flags, decision form, audit trail  │
└───────────────────────────────────────────┴────────────────────────────────────┘
```

Not in this phase: login, routing, charts library, mobile layout.

## Decisions

- **REST for state, WebSocket for change.** On load the queue is fetched once; after that, `claim.received` / `claim.updated` events are merged into it. The open claim's detail is re-fetched when its event arrives. If the socket drops it reconnects with back-off and re-fetches the queue, so nothing is missed.
- **Same order as the server:** band, then score, then oldest. One small pure function (`queue.ts`), unit-tested.
- **No state library, no UI kit.** `useState` / custom hooks are enough for one page; fewer dependencies to explain and patch.
- **Types mirror the API models** in one file (`types.ts`).
- **The handler stays in charge.** The form starts with the AI suggestion filled in; changing it shows the reason box, and Submit stays disabled until a reason of 10+ characters is given (the server checks too).
- **Uncertain is loud.** Uncertain claims and conflict flags are shown in amber with text, never by colour alone.
- **Accessibility basics:** real buttons and labels, keyboard-selectable rows, visible focus, a polite live region announcing new P1 claims.
- **Dev proxy:** Vite forwards `/api` and `/ws` to the backend on port 8000, so no CORS setup.

## Done when

- `npm run lint`, `npm run typecheck`, `npm test` and `npm run build` pass in `frontend/`.
- Test: queue ordering and merging an event (new claim, updated claim).
- Manual, with the backend in replay mode: play the feed, claims appear and re-order live; open a claim, confirm one decision and override another (reason required); the audit trail and workload update; ask the three example questions; pause and change speed.
