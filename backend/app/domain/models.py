from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CauseCode(StrEnum):
    REAR_END = "REAR_END"
    JUNCTION_TURNING = "JUNCTION_TURNING"
    LANE_CHANGE_OVERTAKING = "LANE_CHANGE_OVERTAKING"
    SIDE_SWIPE = "SIDE_SWIPE"
    PARKED_STATIONARY = "PARKED_STATIONARY"
    REVERSING = "REVERSING"
    LOSS_OF_CONTROL = "LOSS_OF_CONTROL"
    MULTI_VEHICLE = "MULTI_VEHICLE"
    PEDESTRIAN_CYCLIST = "PEDESTRIAN_CYCLIST"
    MALICIOUS_HIT_AND_RUN = "MALICIOUS_HIT_AND_RUN"


class Liability(StrEnum):
    FAULT = "FAULT"
    NON_FAULT = "NON_FAULT"
    SPLIT = "SPLIT"


class ClaimStatus(StrEnum):
    NEW = "new"
    TRIAGED = "triaged"
    DECIDED = "decided"


class PriorityBand(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class FeedModel(BaseModel):
    # Unknown fields are kept but not validated, so a new feed field neither drops the claim
    # nor gets lost from the stored evidence.
    model_config = ConfigDict(extra="allow")


class Policy(FeedModel):
    policy_number: str
    brand: str
    cover_type: str


class Customer(FeedModel):
    customer_id: str
    name: str
    vulnerability_flag: bool


class Incident(FeedModel):
    loss_datetime: datetime
    location: str
    circumstances_text: str
    police_reported: bool
    police_report_reference: str | None = None


class Vehicle(FeedModel):
    make: str
    model: str
    year: int
    commercial_use: bool
    drivable: bool


class ThirdParty(FeedModel):
    present: bool
    represented: bool
    insurer: str | None
    number_of_vehicles: int
    injury_indicated: bool


class BodilyInjury(FeedModel):
    present: bool
    reported_by: str
    details: str
    medical_attention_sought: bool


class Damage(FeedModel):
    areas: list[str]
    estimated_repair_cost_gbp: int | None


class Attachment(FeedModel):
    type: str
    description: str


class Metadata(FeedModel):
    source: str
    ingestion_event_id: str
    created_at: datetime


class Claim(FeedModel):
    claim_id: str
    enol_timestamp: datetime
    policy: Policy
    customer: Customer
    incident: Incident
    vehicle: Vehicle
    third_party: ThirdParty
    bodily_injury: BodilyInjury
    damage: Damage
    attachments: list[Attachment]
    metadata: Metadata


class ClaimSummary(BaseModel):
    """One row of the queue: the flat columns, not the full record."""

    claim_id: str
    received_at: datetime
    status: ClaimStatus
    location: str
    vulnerable: bool
    injury: bool
    represented: bool
    drivable: bool
    commercial: bool
    tp_insurer: str | None
    estimated_cost_gbp: int | None
    # From the latest assessment; empty until the claim is triaged.
    priority_score: int | None = None
    priority_band: PriorityBand | None = None
    cause_code: CauseCode | None = None
    liability: Liability | None = None
    uncertain: bool | None = None


class Suggestion(BaseModel):
    """A cause code and liability for one claim, from the LLM or the keyword rules."""

    cause_code: CauseCode
    liability: Liability
    confidence: float = Field(ge=0, le=1)
    evidence: list[str] = Field(default_factory=list, max_length=5)
    rationale: str = Field(default="", max_length=800)


class Flag(BaseModel):
    code: str
    message: str


class Priority(BaseModel):
    score: int
    band: PriorityBand
    reasons: list[str]


class Assessment(BaseModel):
    """What the system suggests for a claim. Never a decision: a handler decides."""

    id: int | None = None  # set once stored
    claim_id: str
    suggestion: Suggestion | None  # None only when the record had no usable text
    source: Literal["llm", "rules_fallback", "none"]
    uncertain: bool
    flags: list[Flag]
    priority: Priority
    model: str | None
    prompt_version: str | None
    trace: list[str]


MIN_OVERRIDE_REASON_CHARS = 10


class DecisionIn(BaseModel):
    handler: str = Field(min_length=1, max_length=80)
    cause_code: CauseCode
    liability: Liability
    reason: str | None = Field(default=None, max_length=1000)


class Decision(BaseModel):
    id: int
    claim_id: str
    assessment_id: int | None
    decided_at: datetime
    handler: str
    cause_code: CauseCode
    liability: Liability
    agreed: bool  # True = confirmed the suggestion, False = override
    reason: str | None


class AuditEvent(BaseModel):
    at: datetime
    actor: str
    event_type: str
    details: dict


class HourCount(BaseModel):
    hour: str  # "08" .. "16", feed time
    received: int
    decided: int


class AIHealth(BaseModel):
    llm_calls: int
    failed_calls: int
    fallback_share: float | None  # share of triaged claims that used the keyword fallback
    total_cost_usd: float
    mean_latency_ms: float | None
    mode: Literal["live", "replay", "fake"] = "live"  # replay: saved replies, so no cost


class Workload(BaseModel):
    total: int
    by_status: dict[str, int]
    open_by_band: dict[str, int]  # not yet decided
    open_uncertain: int
    decisions: int
    agreement_rate: float | None  # share of latest decisions that confirmed the AI
    per_hour: list[HourCount]
    ai: AIHealth
