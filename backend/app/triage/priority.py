"""Rule-based priority: the same claim always gets the same score, with its reasons."""

from app.domain.models import CauseCode, Claim, Priority, PriorityBand

# Business-owned weights. Change them here; the logic below does not change.
WEIGHTS = {
    "vulnerable": 30,
    "injury": 20,
    "medical_attention": 10,
    "represented": 15,
    "not_drivable": 15,
    "vulnerable_road_user": 15,
    "cost_high": 20,  # >= HIGH_COST_GBP
    "cost_medium": 10,  # >= MEDIUM_COST_GBP
    "cost_unknown": 5,
    "commercial": 5,
    "uncertain": 10,
}
HIGH_COST_GBP = 10_000
MEDIUM_COST_GBP = 5_000

BAND_THRESHOLDS = [(60, PriorityBand.P1), (40, PriorityBand.P2), (20, PriorityBand.P3)]


def score_priority(claim: Claim, cause_code: CauseCode | None, uncertain: bool) -> Priority:
    points: list[tuple[str, int]] = []

    def add(rule: str, reason: str) -> None:
        points.append((reason, WEIGHTS[rule]))

    if claim.customer.vulnerability_flag:
        add("vulnerable", "Vulnerable customer")
    if claim.bodily_injury.present or claim.third_party.injury_indicated:
        add("injury", "Injury reported")
    if claim.bodily_injury.medical_attention_sought:
        add("medical_attention", "Medical attention sought")
    if claim.third_party.represented:
        add("represented", "Third party has legal representation")
    if not claim.vehicle.drivable:
        add("not_drivable", "Vehicle not drivable")
    if cause_code is CauseCode.PEDESTRIAN_CYCLIST:
        add("vulnerable_road_user", "Pedestrian or cyclist involved")
    cost = claim.damage.estimated_repair_cost_gbp
    if cost is None:
        add("cost_unknown", "Repair cost not yet known")
    elif cost >= HIGH_COST_GBP:
        add("cost_high", f"High repair cost (£{cost:,})")
    elif cost >= MEDIUM_COST_GBP:
        add("cost_medium", f"Medium repair cost (£{cost:,})")
    if claim.vehicle.commercial_use:
        add("commercial", "Commercial vehicle")
    if uncertain:
        add("uncertain", "Liability suggestion is uncertain")

    score = sum(p for _, p in points)
    band = next((b for limit, b in BAND_THRESHOLDS if score >= limit), PriorityBand.P4)
    reasons = [f"{reason} (+{p})" for reason, p in points]
    if claim.customer.vulnerability_flag and band is not PriorityBand.P1:
        band = PriorityBand.P1
        reasons.append("Floor rule: vulnerable customers are always P1")
    return Priority(score=score, band=band, reasons=reasons)
