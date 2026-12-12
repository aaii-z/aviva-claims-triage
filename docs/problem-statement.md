# Problem statement (copied from the Round 2 brief)

## Context

Every day, a high volume of motor claims are logged via Aviva's online journey (Electronic Notification of Loss, ENOL). These claims flow into the Liability team, where handlers review claim information, make early liability decisions (e.g. FAULT / NON-FAULT / SPLIT), select a cause code (e.g. rear-end collision, sideswipe) and determine which claims require urgent attention.

Claims may be prioritised based on factors such as estimated claim value, injury indicators, vulnerable customers, vehicle drivability, represented third parties or other operational risk factors. A sample dataset of ENOL records has been provided (`data/enol_claims.json`).

## Goal

Design a solution that continuously receives ENOL records via a live claim feed and surfaces them through a priority-ordered dashboard for liability handlers. Claims should be prioritised based on relevant business indicators and enriched with recommended liability outcomes and cause codes. Handlers must be able to review claim details, update recommendations where required and submit final decisions.

The application should present:

1. A prioritised backlog of claims requiring review
2. Per-claim details and relevant claim indicators
3. Suggested liability outcome and/or cause code
4. Appropriate priority and reasons for prioritisation
5. Ability to update and confirm decisions
6. Workload and operational overview (counts, trends, statuses)
7. A simple free-text question interface (e.g. "Show high-value claims involving Competitor X this morning", "Show claims where the recommended liability outcome is uncertain") that supports filtering, aggregation and reasoning across claims.

## Cause codes and fault indicators

| Cause code | Description | Common liability outcome |
|---|---|---|
| Rear-End Collision | Vehicle strikes or is struck from behind | FAULT (striking) / NON-FAULT (struck) |
| Junction or Turning Collision | Collision at a junction or during a turn | FAULT or SPLIT |
| Lane Change / Overtaking | Collision during lane change or overtaking | Often SPLIT |
| Side-Swipe Collision | Lateral contact between moving vehicles | Often SPLIT |
| Parked or Stationary Vehicle Hit | Parked or legally stopped vehicle struck | Usually NON-FAULT |
| Reversing Incident | Collision occurs while reversing | FAULT or SPLIT |
| Loss of Control (Weather / Speed) | Driver loses control due to conditions | Typically FAULT |
| Multi-Vehicle Collision | Three or more vehicles involved | Mixed / SPLIT common |
| Pedestrian or Cyclist Involved | Vulnerable road user impacted | Often FAULT or SPLIT |
| Malicious Damage / Hit-and-Run | Intentional damage or unknown third party | Usually NON-FAULT |

## Constraints

Any stack, but the solution must show a dedicated frontend application, a backend API layer and real-time communication, not mainly a dashboarding or data-science tool (e.g. not Streamlit).

## Assessed competencies

- Solution design
- LLM reasoning and methodology for classification and decision support
- Backend API design and implementation
- Real-time event-driven architecture
- Code quality, maintainability and modularity
- Auditability, transparency and risk awareness

## Expected outputs

1. Completed code with clear documentation (dependencies, how to run). Shared at least 24 hours before the interview.
2. A presentation of the solution (approach, architecture, assumptions, limitations, evaluation criteria).
