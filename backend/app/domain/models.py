from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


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
