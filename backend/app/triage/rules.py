"""Keyword baseline for cause code and liability.

Deliberately simple. It is the fallback when the LLM fails, a second opinion for the
cross-check, and the baseline the LLM must beat in the evaluation.
"""

import re

from app.domain.models import CauseCode, Liability, Suggestion

# First match wins, so the more specific patterns come first.
KEYWORDS: list[tuple[CauseCode, re.Pattern[str]]] = [
    (CauseCode.MULTI_VEHICLE, re.compile(r"multi[- ]?(car|vehicle)|shunt|pile[- ]?up")),
    (CauseCode.PEDESTRIAN_CYCLIST, re.compile(r"cyclist|pedestrian|bicycle|\bbike\b")),
    (
        CauseCode.MALICIOUS_HIT_AND_RUN,
        re.compile(r"vandal|culprit|malicious|\bkeyed\b|hit[- ]and[- ]run"),
    ),
    (CauseCode.PARKED_STATIONARY, re.compile(r"\bparked\b")),
    (CauseCode.REVERSING, re.compile(r"\brevers")),
    (CauseCode.LOSS_OF_CONTROL, re.compile(r"\bskid|\bice\b|icy|lost control|aquaplan")),
    (CauseCode.LANE_CHANGE_OVERTAKING, re.compile(r"chang\w* lanes?|overtak|blind spot")),
    (CauseCode.JUNCTION_TURNING, re.compile(r"junction|turning|roundabout")),
    (CauseCode.SIDE_SWIPE, re.compile(r"clipped|side[- ]?swipe|parallel")),
    (CauseCode.REAR_END, re.compile(r"\brear\b|from behind|back of")),
]

# The usual outcome for each cause, from the brief's table.
TYPICAL_LIABILITY: dict[CauseCode, Liability] = {
    CauseCode.REAR_END: Liability.NON_FAULT,
    CauseCode.JUNCTION_TURNING: Liability.SPLIT,
    CauseCode.LANE_CHANGE_OVERTAKING: Liability.SPLIT,
    CauseCode.SIDE_SWIPE: Liability.SPLIT,
    CauseCode.PARKED_STATIONARY: Liability.NON_FAULT,
    CauseCode.REVERSING: Liability.FAULT,
    CauseCode.LOSS_OF_CONTROL: Liability.FAULT,
    CauseCode.MULTI_VEHICLE: Liability.SPLIT,
    CauseCode.PEDESTRIAN_CYCLIST: Liability.SPLIT,
    CauseCode.MALICIOUS_HIT_AND_RUN: Liability.NON_FAULT,
}

OUR_DRIVER_STRUCK = re.compile(r"\bi (hit|struck|ran into|drove into|went into)")
RULES_CONFIDENCE = 0.5  # a keyword match is a guess, never a confident answer


def rules_suggestion(text: str) -> Suggestion | None:
    lowered = text.lower()
    for cause, pattern in KEYWORDS:
        match = pattern.search(lowered)
        if match:
            liability = TYPICAL_LIABILITY[cause]
            if cause is CauseCode.REAR_END and OUR_DRIVER_STRUCK.search(lowered):
                liability = Liability.FAULT
            return Suggestion(
                cause_code=cause,
                liability=liability,
                confidence=RULES_CONFIDENCE,
                evidence=[text[match.start() : match.end()]],
                rationale=f"Keyword rule matched '{match.group(0)}'.",
            )
    return None
