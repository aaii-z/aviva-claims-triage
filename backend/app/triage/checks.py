"""Deterministic checks on the claim data and on the suggestion.

Flags in UNCERTAIN_FLAGS mark the suggestion as uncertain; the others are information
for the handler (missing evidence) and do not question the suggestion itself.
"""

import re

from app.domain.models import CauseCode, Claim, Flag, Liability, Suggestion

LOW_CONFIDENCE_THRESHOLD = 0.7
MAX_TEXT_CHARS = 2000

UNKNOWN_THIRD_PARTY = re.compile(r"unknown|culprit|vandal|hit[- ]and[- ]run|drove off")
REAR_AREAS = ("rear", "boot")

UNCERTAIN_FLAGS = {
    "UNKNOWN_TP_CONFLICT",
    "INVALID_TEXT",
    "LLM_FAILED",
    "REAR_DAMAGE_MISMATCH",
    "VEHICLE_COUNT_MISMATCH",
    "EVIDENCE_NOT_IN_TEXT",
    "RULES_DISAGREE",
    "LOW_CONFIDENCE",
}


def text_problem(claim: Claim) -> Flag | None:
    text = claim.incident.circumstances_text.strip()
    if not text:
        return Flag(code="INVALID_TEXT", message="No circumstances text: needs manual review.")
    if len(text) > MAX_TEXT_CHARS:
        return Flag(
            code="INVALID_TEXT", message=f"Circumstances text over {MAX_TEXT_CHARS} characters."
        )
    return None


def data_checks(claim: Claim) -> list[Flag]:
    flags = []
    if claim.damage.estimated_repair_cost_gbp is None:
        flags.append(Flag(code="MISSING_COST", message="No repair cost estimate yet."))
    if not claim.attachments:
        flags.append(Flag(code="NO_PHOTOS", message="No photos or documents attached."))
    if claim.third_party.present and UNKNOWN_THIRD_PARTY.search(
        claim.incident.circumstances_text.lower()
    ):
        flags.append(
            Flag(
                code="UNKNOWN_TP_CONFLICT",
                message="Text says the other party is unknown, but third-party details are given.",
            )
        )
    return flags


def cross_checks(
    claim: Claim, suggestion: Suggestion, rules_guess: Suggestion | None, from_llm: bool
) -> list[Flag]:
    flags = []
    areas = " ".join(claim.damage.areas).lower()
    if (
        suggestion.cause_code is CauseCode.REAR_END
        and suggestion.liability is Liability.NON_FAULT
        and not any(a in areas for a in REAR_AREAS)
    ):
        flags.append(
            Flag(
                code="REAR_DAMAGE_MISMATCH",
                message=f"Hit from behind, but damage is to: {', '.join(claim.damage.areas)}.",
            )
        )
    if (
        suggestion.cause_code is CauseCode.MULTI_VEHICLE
        and claim.third_party.number_of_vehicles < 2
    ):
        flags.append(
            Flag(
                code="VEHICLE_COUNT_MISMATCH",
                message="Multi-vehicle collision, but fewer than 2 third-party vehicles recorded.",
            )
        )
    if from_llm:
        text = _normalise(claim.incident.circumstances_text)
        # An empty quote is a substring of any text, so it must count as missing.
        missing = [q for q in suggestion.evidence if not _normalise(q) or _normalise(q) not in text]
        if missing or not suggestion.evidence:
            flags.append(
                Flag(
                    code="EVIDENCE_NOT_IN_TEXT",
                    message="The model's evidence is missing or not quoted from the claim text.",
                )
            )
        if rules_guess and rules_guess.cause_code is not suggestion.cause_code:
            flags.append(
                Flag(
                    code="RULES_DISAGREE",
                    message=f"Keyword rules suggest {rules_guess.cause_code}.",
                )
            )
        if suggestion.confidence < LOW_CONFIDENCE_THRESHOLD:
            flags.append(
                Flag(
                    code="LOW_CONFIDENCE",
                    message=f"Model confidence {suggestion.confidence:.2f} is below "
                    f"{LOW_CONFIDENCE_THRESHOLD}.",
                )
            )
    return flags


def is_uncertain(flags: list[Flag]) -> bool:
    return any(f.code in UNCERTAIN_FLAGS for f in flags)


def _normalise(text: str) -> str:
    return " ".join(text.lower().split()).strip(" .,'\"")
