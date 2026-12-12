# Working agreement for AI coding agents

This project uses spec-driven development.

1. Read `specs/mission.md`, `specs/tech-stack.md` and `specs/roadmap.md` before any work.
2. Work one roadmap phase at a time, on its own branch `phase-N-<name>`.
3. Before writing code for a phase, create `specs/YYYY-MM-DD-<name>/` with:
   - `requirements.md`: scope, out of scope, decisions, context
   - `plan.md`: numbered task groups
   - `validation.md`: commands and checks that define "done"
4. Implement the plan. Every task group with logic gets tests.
5. Run the validation checks. Tick the phase in `roadmap.md` only when they pass.

## Conventions

- Backend layers: `api/` (HTTP only) → `services/` (logic) → `repository` (SQL only). No SQL outside the repository.
- No new dependency without a note in `tech-stack.md`.
- Keep code small and plain. Comment only the *why*.
- Never send customer names or IDs to the LLM.
