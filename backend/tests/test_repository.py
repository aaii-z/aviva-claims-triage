import sqlite3

import pytest

from app.db.connection import migrate
from app.domain.models import Claim, ClaimStatus
from tests.helpers import plain_claim


def test_add_then_get_round_trip(repo, records):
    claim = Claim.model_validate(records[0])
    assert repo.add(claim) is True
    assert repo.get(claim.claim_id) == claim


def test_flat_columns_match_the_record(repo, records):
    claim = Claim.model_validate(records[0])
    repo.add(claim)
    summary = repo.get_summary(claim.claim_id)
    assert summary.vulnerable == claim.customer.vulnerability_flag
    assert summary.tp_insurer == claim.third_party.insurer
    assert summary.status == ClaimStatus.NEW


def test_injury_column_counts_third_party_injury(repo, records):
    # The question box filters on this column; it must match the priority score's rule.
    claim = plain_claim(records[0], **{"third_party.injury_indicated": True})
    repo.add(claim)
    assert repo.get_summary(claim.claim_id).injury is True


def test_duplicate_insert_keeps_one_row_and_one_audit_event(repo, records):
    claim = Claim.model_validate(records[0])
    assert repo.add(claim) is True
    assert repo.add(claim) is False
    assert len(repo.list_summaries()) == 1
    assert [e["event_type"] for e in repo.audit_events(claim.claim_id)] == ["claim.received"]


def test_list_filters_by_status_and_orders_by_time(repo, records):
    for r in reversed(records[:5]):
        repo.add(Claim.model_validate(r))
    listed = repo.list_summaries(ClaimStatus.NEW)
    assert [c.claim_id for c in listed] == [r["claim_id"] for r in records[:5]]
    assert repo.list_summaries(ClaimStatus.DECIDED) == []


def test_get_unknown_returns_none(repo):
    assert repo.get("NOPE") is None


def test_migrations_can_run_twice(repo):
    migrate(repo._conn)
    versions = repo._conn.execute("SELECT version FROM schema_migrations").fetchall()
    assert [v[0] for v in versions] == ["001_init", "002_assessment_details"]


def test_audit_events_are_append_only(repo, records):
    repo.add(Claim.model_validate(records[0]))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        repo._conn.execute("UPDATE audit_events SET actor = 'someone'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        repo._conn.execute("DELETE FROM audit_events")
