import json
import sqlite3
from datetime import UTC, datetime

from app.domain.models import Claim, ClaimStatus, ClaimSummary

SUMMARY_COLUMNS = (
    "claim_id, received_at, status, location, vulnerable, injury, represented, drivable, "
    "commercial, tp_insurer, estimated_cost_gbp"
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
                    claim.bodily_injury.present,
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
        row = self._conn.execute(
            f"SELECT {SUMMARY_COLUMNS} FROM claims WHERE claim_id = ?", (claim_id,)
        ).fetchone()
        return ClaimSummary.model_validate(dict(row)) if row else None

    def list_summaries(self, status: ClaimStatus | None = None) -> list[ClaimSummary]:
        sql = f"SELECT {SUMMARY_COLUMNS} FROM claims"
        params: tuple[str, ...] = ()
        if status is not None:
            sql += " WHERE status = ?"
            params = (status.value,)
        rows = self._conn.execute(sql + " ORDER BY received_at", params).fetchall()
        return [ClaimSummary.model_validate(dict(r)) for r in rows]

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
