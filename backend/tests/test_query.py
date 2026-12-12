from datetime import datetime

import pytest

from app.questions.spec import QueryFilters, QuerySpec

NO_FILTERS = {f: None for f in QueryFilters.model_fields}


def spec(group_by="none", metric="count", sort="priority", limit=20, **filters) -> QuerySpec:
    return QuerySpec(
        interpretation="test",
        unsupported=False,
        unsupported_reason=None,
        filters=QueryFilters(**{**NO_FILTERS, **filters}),
        group_by=group_by,
        metric=metric,
        sort=sort,
        limit=limit,
    )


def test_no_filters_returns_all(triaged_repo):
    result = triaged_repo.query(spec(limit=50))
    assert result.total_matching == 50 and len(result.claims) == 50


def test_limit_is_capped(triaged_repo):
    assert len(triaged_repo.query(spec(limit=500)).claims) == 50
    result = triaged_repo.query(spec(limit=5))
    assert result.total_matching == 50 and len(result.claims) == 5


def test_insurer_is_case_insensitive_prefix(triaged_repo, records):
    expected = sum(r["third_party"]["insurer"] == "LV=" for r in records)
    assert triaged_repo.query(spec(tp_insurer=["lv"])).total_matching == expected == 5
    assert triaged_repo.query(spec(tp_insurer=["AXA", "lv"])).total_matching == 8


@pytest.mark.parametrize("evil", ["x' OR 1=1 --", "%", "_", "'); DROP TABLE claims; --"])
def test_values_cannot_inject_sql(triaged_repo, evil):
    assert triaged_repo.query(spec(tp_insurer=[evil])).total_matching == 0
    assert triaged_repo.query(spec()).total_matching == 50  # table still there


def test_bool_cost_and_list_filters(triaged_repo, records):
    expected = sum(
        r["customer"]["vulnerability_flag"] is False
        and (r["damage"]["estimated_repair_cost_gbp"] or 0) >= 10_000
        for r in records
    )
    result = triaged_repo.query(spec(vulnerable=False, min_cost_gbp=10_000, limit=50))
    assert result.total_matching == expected
    assert all(c.estimated_cost_gbp >= 10_000 and not c.vulnerable for c in result.claims)
    p1 = triaged_repo.query(spec(band=["P1"], limit=50))
    assert {c.priority_band for c in p1.claims} == {"P1"}


def test_time_range(triaged_repo, records):
    morning = spec(
        received_from=datetime(2026, 3, 23, 8, 0), received_to=datetime(2026, 3, 23, 12, 0)
    )
    expected = sum(r["enol_timestamp"] < "2026-03-23T12:00" for r in records)
    assert triaged_repo.query(morning).total_matching == expected


def test_group_by_and_metrics(triaged_repo, records):
    by_band = triaged_repo.query(spec(group_by="band"))
    assert sum(g.value for g in by_band.groups) == 50
    total = sum(r["damage"]["estimated_repair_cost_gbp"] or 0 for r in records)
    assert triaged_repo.query(spec(metric="total_cost")).aggregate == total
    by_hour = triaged_repo.query(spec(group_by="hour"))
    assert {g.key for g in by_hour.groups} == {f"{h:02d}" for h in range(8, 17)}


def test_sorts(triaged_repo):
    costs = [c.estimated_cost_gbp for c in triaged_repo.query(spec(sort="cost_desc")).claims]
    assert costs == sorted(costs, reverse=True)
    newest = triaged_repo.query(spec(sort="newest", limit=1)).claims[0]
    assert newest.claim_id == "CLM-2026-000050"
