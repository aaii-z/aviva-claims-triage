import pytest

from app.domain.models import CauseCode, PriorityBand
from app.triage.priority import score_priority
from tests.helpers import plain_claim


def score(record, cause=None, uncertain=False, **changes):
    return score_priority(plain_claim(record, **changes), cause, uncertain)


def test_no_indicators_is_p4(records):
    p = score(records[0])
    assert (p.score, p.band, p.reasons) == (0, PriorityBand.P4, [])


@pytest.mark.parametrize(
    "changes, expected_score, expected_band",
    [
        (
            {
                "bodily_injury.present": True,
                "third_party.represented": True,
                "vehicle.drivable": False,
                "bodily_injury.medical_attention_sought": True,
            },
            60,
            PriorityBand.P1,
        ),
        (
            {
                "bodily_injury.present": True,
                "third_party.represented": True,
                "vehicle.drivable": False,
            },
            50,
            PriorityBand.P2,
        ),
        ({"third_party.injury_indicated": True}, 20, PriorityBand.P3),
        ({"vehicle.commercial_use": True}, 5, PriorityBand.P4),
    ],
)
def test_points_and_band_edges(records, changes, expected_score, expected_band):
    p = score(records[0], **changes)
    assert (p.score, p.band) == (expected_score, expected_band)


@pytest.mark.parametrize(
    "cost, points", [(10_000, 20), (9_999, 10), (5_000, 10), (4_999, 0), (None, 5)]
)
def test_cost_thresholds(records, cost, points):
    assert score(records[0], **{"damage.estimated_repair_cost_gbp": cost}).score == points


def test_vulnerable_customer_floor_is_p1(records):
    p = score(records[0], **{"customer.vulnerability_flag": True})
    assert p.score == 30
    assert p.band is PriorityBand.P1
    assert "Floor rule" in p.reasons[-1]


def test_cyclist_and_uncertain_add_points(records):
    p = score(records[0], cause=CauseCode.PEDESTRIAN_CYCLIST, uncertain=True)
    assert p.score == 25
    assert p.reasons == [
        "Pedestrian or cyclist involved (+15)",
        "Liability suggestion is uncertain (+10)",
    ]
