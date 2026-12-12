import pytest

from app.domain.models import CauseCode, Liability, Suggestion
from app.triage.checks import cross_checks, data_checks, is_uncertain
from app.triage.rules import rules_suggestion
from tests.helpers import plain_claim

C = CauseCode


@pytest.mark.parametrize(
    "text, cause",
    [
        ("I was stationary in traffic when a car struck my rear bumper.", C.REAR_END),
        ("While turning right at a junction, another vehicle emerged.", C.JUNCTION_TURNING),
        (
            "I was changing lanes when another vehicle in my blind spot made contact.",
            C.LANE_CHANGE_OVERTAKING,
        ),
        ("Two vehicles travelling parallel clipped sides on a narrow road.", C.SIDE_SWIPE),
        ("My car was parked legally when it was hit by an unknown vehicle.", C.PARKED_STATIONARY),
        ("While reversing out of a driveway, contact occurred.", C.REVERSING),
        ("I skidded on ice and hit a barrier.", C.LOSS_OF_CONTROL),
        ("Traffic came to a sudden stop causing a multi-car shunt.", C.MULTI_VEHICLE),
        ("Cyclist entered the carriageway unexpectedly.", C.PEDESTRIAN_CYCLIST),
        ("Vehicle was vandalised overnight and the culprit left.", C.MALICIOUS_HIT_AND_RUN),
    ],
)
def test_rules_cover_every_cause_code(text, cause):
    assert rules_suggestion(text).cause_code is cause


def test_rules_rear_end_liability_depends_on_who_struck():
    assert rules_suggestion("A car hit my rear bumper.").liability is Liability.NON_FAULT
    assert rules_suggestion("I hit the rear of the car in front.").liability is Liability.FAULT


def test_rules_use_word_boundaries():
    # "police" contains "ice" but is not loss of control.
    assert rules_suggestion("The police attended.") is None


def _suggest(cause, liability=Liability.SPLIT, confidence=0.9, evidence=("rear bumper",)):
    return Suggestion(
        cause_code=cause, liability=liability, confidence=confidence, evidence=list(evidence)
    )


def _codes(flags):
    return {f.code for f in flags}


def test_data_checks(records):
    claim = plain_claim(
        records[4],  # CLM-005: "parked ... unknown vehicle" but third party present
        **{"damage.estimated_repair_cost_gbp": None, "attachments": []},
    )
    assert _codes(data_checks(claim)) == {"MISSING_COST", "NO_PHOTOS", "UNKNOWN_TP_CONFLICT"}


def test_rear_damage_mismatch(records):
    claim = plain_claim(records[0], **{"damage.areas": ["offside wing"]})
    flags = cross_checks(claim, _suggest(C.REAR_END, Liability.NON_FAULT), None, from_llm=False)
    assert _codes(flags) == {"REAR_DAMAGE_MISMATCH"}
    claim = plain_claim(records[0], **{"damage.areas": ["rear bumper"]})
    assert cross_checks(claim, _suggest(C.REAR_END, Liability.NON_FAULT), None, False) == []


def test_vehicle_count_mismatch(records):
    claim = plain_claim(records[0], **{"third_party.number_of_vehicles": 1})
    flags = cross_checks(claim, _suggest(C.MULTI_VEHICLE), None, from_llm=False)
    assert _codes(flags) == {"VEHICLE_COUNT_MISMATCH"}


def test_llm_only_checks(records):
    claim = plain_claim(records[0], **{"damage.areas": ["rear bumper"]})
    llm = _suggest(C.SIDE_SWIPE, confidence=0.4, evidence=["made-up quote"])
    rules = _suggest(C.REAR_END)
    flags = cross_checks(claim, llm, rules, from_llm=True)
    assert _codes(flags) == {"EVIDENCE_NOT_IN_TEXT", "RULES_DISAGREE", "LOW_CONFIDENCE"}
    # The same suggestion from the rules themselves is not checked against the rules.
    assert cross_checks(claim, llm, rules, from_llm=False) == []


def test_evidence_match_ignores_case_and_spacing(records):
    claim = plain_claim(records[0], **{"damage.areas": ["rear bumper"]})
    llm = _suggest(C.REAR_END, Liability.NON_FAULT, evidence=["Struck  my REAR bumper."])
    assert cross_checks(claim, llm, _suggest(C.REAR_END), from_llm=True) == []


def test_blank_evidence_is_missing(records):
    claim = plain_claim(records[0], **{"damage.areas": ["rear bumper"]})
    llm = _suggest(C.REAR_END, Liability.NON_FAULT, evidence=["   ", "."])
    flags = cross_checks(claim, llm, _suggest(C.REAR_END), from_llm=True)
    assert _codes(flags) == {"EVIDENCE_NOT_IN_TEXT"}


def test_information_flags_do_not_make_uncertain(records):
    claim = plain_claim(records[0], **{"damage.estimated_repair_cost_gbp": None, "attachments": []})
    assert not is_uncertain(data_checks(claim))
