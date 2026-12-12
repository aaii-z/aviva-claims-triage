import json
import sqlite3
from datetime import UTC, datetime

from app.db import claim_query
from app.domain.models import (
    AIHealth,
    Assessment,
    Claim,
    ClaimStatus,
    ClaimSummary,
    Decision,
    DecisionIn,
    HourCount,
    Workload,
)
from app.llm.client import LLMCall
from app.questions.spec import Group, QueryResult, QuerySpec

# Each claim joined to its latest assessment (if any).
CLAIMS_FROM = (
    " FROM claims c LEFT JOIN assessments a ON a.id = "
    "(SELECT MAX(id) FROM assessments WHERE claim_id = c.claim_id)"
)
SUMMARY_SELECT = (
    "SELECT c.claim_id, c.received_at, c.status, c.location, c.vulnerable, c.injury, "
    "c.represented, c.drivable, c.commercial, c.tp_insurer, c.estimated_cost_gbp, "
    "a.priority_score, a.priority_band, a.cause_code, a.liability, a.uncertain" + CLAIMS_FROM
)
# Band first (the vulnerable floor rule can lift a low score to P1), then score, then oldest.
QUEUE_ORDER = (
    " ORDER BY a.priority_band IS NULL, a.priority_band, a.priority_score DESC, c.received_at"
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


class ClaimRepository:
    """The only class that runs SQL. Everything else works with domain models."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, claim: Claim) -> bool:
        """Store a new claim and its 'claim.received' audit event together.

        Returns False if the claim was already stored (feeds can deliver twice).
        """
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO claims (claim_id, received_at, ingested_at, location, vulnerable, "
                "injury, represented, drivable, commercial, tp_insurer, estimated_cost_gbp, "
                "payload) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (claim_id) DO NOTHING",
                (
                    claim.claim_id,
                    claim.enol_timestamp.isoformat(),
                    _now(),
                    claim.incident.location,
                    claim.customer.vulnerability_flag,
                    # Same rule as the priority score: either side's injury counts.
                    claim.bodily_injury.present or claim.third_party.injury_indicated,
                    claim.third_party.represented,
                    claim.vehicle.drivable,
                    claim.vehicle.commercial_use,
                    claim.third_party.insurer,
                    claim.damage.estimated_repair_cost_gbp,
                    claim.model_dump_json(),
                ),
            )
            if cur.rowcount == 0:
                return False
            self._add_audit_event(
                claim.claim_id,
                "system",
                "claim.received",
                {"ingestion_event_id": claim.metadata.ingestion_event_id},
            )
        return True

    def get(self, claim_id: str) -> Claim | None:
        row = self._conn.execute(
            "SELECT payload FROM claims WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        return Claim.model_validate_json(row["payload"]) if row else None

    def get_summary(self, claim_id: str) -> ClaimSummary | None:
        row = self._conn.execute(SUMMARY_SELECT + " WHERE c.claim_id = ?", (claim_id,)).fetchone()
        return ClaimSummary.model_validate(dict(row)) if row else None

    def list_summaries(self, status: ClaimStatus | None = None) -> list[ClaimSummary]:
        sql = SUMMARY_SELECT
        params: tuple[str, ...] = ()
        if status is not None:
            sql += " WHERE c.status = ?"
            params = (status.value,)
        rows = self._conn.execute(sql + QUEUE_ORDER, params).fetchall()
        return [ClaimSummary.model_validate(dict(r)) for r in rows]

    def save_assessment(self, assessment: Assessment, call: LLMCall | None) -> int:
        """Store the assessment, its LLM call and audit event, and mark the claim triaged:
        all in one transaction, so the record is never half-written."""
        s = assessment.suggestion
        with self._conn:
            if call:
                self._insert_llm_call(call, assessment.claim_id)
            cur = self._conn.execute(
                "INSERT INTO assessments (claim_id, created_at, priority_score, priority_band, "
                "priority_reasons, cause_code, liability, confidence, evidence, rationale, "
                "flags, uncertain, source, model, prompt_version, trace) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    assessment.claim_id,
                    _now(),
                    assessment.priority.score,
                    assessment.priority.band,
                    json.dumps(assessment.priority.reasons),
                    s.cause_code if s else None,
                    s.liability if s else None,
                    s.confidence if s else None,
                    json.dumps(s.evidence) if s else None,
                    s.rationale if s else None,
                    json.dumps([f.model_dump() for f in assessment.flags]),
                    assessment.uncertain,
                    assessment.source,
                    assessment.model,
                    assessment.prompt_version,
                    json.dumps(assessment.trace),
                ),
            )
            assessment_id = cur.lastrowid
            self._conn.execute(
                "UPDATE claims SET status = 'triaged' WHERE claim_id = ? AND status = 'new'",
                (assessment.claim_id,),
            )
            self._add_audit_event(
                assessment.claim_id,
                "system",
                "triage.completed",
                {
                    "assessment_id": assessment_id,
                    "source": assessment.source,
                    "cause_code": s.cause_code if s else None,
                    "liability": s.liability if s else None,
                    "uncertain": assessment.uncertain,
                    "priority": f"{assessment.priority.band} ({assessment.priority.score})",
                    "trace": assessment.trace,
                },
            )
        assert assessment_id is not None
        return assessment_id

    def latest_assessment(self, claim_id: str) -> Assessment | None:
        r = self._conn.execute(
            "SELECT * FROM assessments WHERE claim_id = ? ORDER BY id DESC LIMIT 1", (claim_id,)
        ).fetchone()
        if r is None:
            return None
        suggestion = None
        if r["cause_code"]:
            suggestion = {
                "cause_code": r["cause_code"],
                "liability": r["liability"],
                "confidence": r["confidence"],
                "evidence": json.loads(r["evidence"]),
                "rationale": r["rationale"] or "",
            }
        return Assessment.model_validate(
            {
                "id": r["id"],
                "claim_id": claim_id,
                "suggestion": suggestion,
                "source": r["source"],
                "uncertain": bool(r["uncertain"]),
                "flags": json.loads(r["flags"]),
                "priority": {
                    "score": r["priority_score"],
                    "band": r["priority_band"],
                    "reasons": json.loads(r["priority_reasons"]),
                },
                "model": r["model"],
                "prompt_version": r["prompt_version"],
                "trace": json.loads(r["trace"] or "[]"),
            }
        )

    def log_llm_call(self, call: LLMCall, claim_id: str | None = None) -> None:
        with self._conn:
            self._insert_llm_call(call, claim_id)

    def _insert_llm_call(self, call: LLMCall, claim_id: str | None) -> None:
        self._conn.execute(
            "INSERT INTO llm_calls (claim_id, at, purpose, model, prompt_version, input_tokens, "
            "output_tokens, cost_usd, latency_ms, outcome, error) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                _now(),
                call.purpose,
                call.model,
                call.prompt_version,
                call.input_tokens,
                call.output_tokens,
                call.cost_usd,
                call.latency_ms,
                call.outcome,
                call.error,
            ),
        )

    def add_decision(
        self, claim_id: str, assessment_id: int | None, body: DecisionIn, agreed: bool
    ) -> Decision:
        """Store the decision, mark the claim decided and audit it, in one transaction."""
        decided_at = _now()
        with self._conn:
            cur = self._conn.execute(
                "INSERT INTO decisions (claim_id, assessment_id, decided_at, handler, cause_code, "
                "liability, agreed, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    claim_id,
                    assessment_id,
                    decided_at,
                    body.handler,
                    body.cause_code,
                    body.liability,
                    agreed,
                    body.reason,
                ),
            )
            self._conn.execute(
                "UPDATE claims SET status = 'decided' WHERE claim_id = ?", (claim_id,)
            )
            self._add_audit_event(
                claim_id,
                body.handler,
                "decision.confirmed" if agreed else "decision.overridden",
                {
                    "decision_id": cur.lastrowid,
                    "assessment_id": assessment_id,
                    "cause_code": body.cause_code,
                    "liability": body.liability,
                    "reason": body.reason,
                },
            )
        assert cur.lastrowid is not None
        return Decision(
            id=cur.lastrowid,
            claim_id=claim_id,
            assessment_id=assessment_id,
            decided_at=datetime.fromisoformat(decided_at),
            handler=body.handler,
            cause_code=body.cause_code,
            liability=body.liability,
            agreed=agreed,
            reason=body.reason,
        )

    def decisions(self, claim_id: str) -> list[Decision]:
        rows = self._conn.execute(
            "SELECT * FROM decisions WHERE claim_id = ? ORDER BY id DESC", (claim_id,)
        ).fetchall()
        return [Decision.model_validate(dict(r)) for r in rows]

    def workload(self) -> Workload:
        q = self._conn.execute
        by_status = {r[0]: r[1] for r in q("SELECT status, COUNT(*) FROM claims GROUP BY status")}
        open_by_band = {
            r[0]: r[1]
            for r in q(
                "SELECT a.priority_band, COUNT(*)" + CLAIMS_FROM + " WHERE c.status = 'triaged' "
                "GROUP BY a.priority_band ORDER BY a.priority_band"
            )
        }
        open_uncertain = q(
            "SELECT COUNT(*)" + CLAIMS_FROM + " WHERE c.status = 'triaged' AND a.uncertain = 1"
        ).fetchone()[0]
        per_hour = [
            HourCount(hour=r[0], received=r[1], decided=r[2])
            for r in q(
                "SELECT substr(received_at, 12, 2) AS hour, COUNT(*), "
                "SUM(status = 'decided') FROM claims GROUP BY hour ORDER BY hour"
            )
        ]
        # The latest decision per claim: did the handler confirm the AI?
        n_decided, n_agreed = q(
            "SELECT COUNT(*), SUM(d.agreed) FROM decisions d WHERE d.id = "
            "(SELECT MAX(id) FROM decisions WHERE claim_id = d.claim_id)"
        ).fetchone()
        calls, failed, cost, latency = q(
            "SELECT COUNT(*), SUM(outcome NOT IN ('ok', 'replayed')), SUM(cost_usd), "
            "AVG(latency_ms) FROM llm_calls WHERE purpose = 'classify'"
        ).fetchone()
        n_triaged, n_fallback = q(
            "SELECT COUNT(*), SUM(a.source != 'llm')" + CLAIMS_FROM + " WHERE a.id IS NOT NULL"
        ).fetchone()
        return Workload(
            total=sum(by_status.values()),
            by_status=by_status,
            open_by_band=open_by_band,
            open_uncertain=open_uncertain,
            decisions=n_decided,
            agreement_rate=(n_agreed / n_decided) if n_decided else None,
            per_hour=per_hour,
            ai=AIHealth(
                llm_calls=calls,
                failed_calls=failed or 0,
                fallback_share=(n_fallback / n_triaged) if n_triaged else None,
                total_cost_usd=cost or 0.0,
                mean_latency_ms=latency,
            ),
        )

    def query(self, spec: QuerySpec) -> QueryResult:
        where, params = claim_query.where_clause(spec.filters)
        n, aggregate = self._conn.execute(
            claim_query.aggregate_sql(spec, CLAIMS_FROM, where), params
        ).fetchone()
        groups = []
        if spec.group_by != "none":
            rows = self._conn.execute(claim_query.group_sql(spec, CLAIMS_FROM, where), params)
            groups = [Group(key=r["key"], value=r["value"]) for r in rows]
        order, limit = claim_query.order_and_limit(spec)
        rows = self._conn.execute(SUMMARY_SELECT + where + order, [*params, limit]).fetchall()
        return QueryResult(
            total_matching=n,
            aggregate=aggregate,
            groups=groups,
            claims=[ClaimSummary.model_validate(dict(r)) for r in rows],
        )

    def llm_calls(self) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM llm_calls ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def audit_events(self, claim_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT at, actor, event_type, details FROM audit_events "
            "WHERE claim_id = ? ORDER BY id",
            (claim_id,),
        ).fetchall()
        return [{**dict(r), "details": json.loads(r["details"])} for r in rows]

    def _add_audit_event(self, claim_id: str, actor: str, event_type: str, details: dict) -> None:
        self._conn.execute(
            "INSERT INTO audit_events (claim_id, at, actor, event_type, details) "
            "VALUES (?, ?, ?, ?, ?)",
            (claim_id, _now(), actor, event_type, json.dumps(details)),
        )
