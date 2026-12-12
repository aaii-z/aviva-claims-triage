"""The typed query the LLM fills in. Our code, not the LLM, turns it into SQL."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.domain.models import CauseCode, ClaimStatus, ClaimSummary, Liability, PriorityBand

GroupBy = Literal["none", "band", "status", "cause_code", "liability", "tp_insurer", "hour"]
Metric = Literal["count", "total_cost", "avg_cost"]
Sort = Literal["priority", "cost_desc", "newest", "oldest"]
MAX_LIMIT = 50


class QueryFilters(BaseModel):
    # None = no filter on that field.
    band: list[PriorityBand] | None
    status: list[ClaimStatus] | None
    cause_code: list[CauseCode] | None
    liability: list[Liability] | None
    uncertain: bool | None
    vulnerable: bool | None
    injury: bool | None
    represented: bool | None
    drivable: bool | None
    commercial: bool | None
    tp_insurer: list[str] | None
    min_cost_gbp: int | None
    max_cost_gbp: int | None
    received_from: datetime | None
    received_to: datetime | None


class QuerySpec(BaseModel):
    interpretation: str  # one sentence: how the question was read
    unsupported: bool
    unsupported_reason: str | None
    filters: QueryFilters
    group_by: GroupBy
    metric: Metric
    sort: Sort
    limit: int


class Group(BaseModel):
    key: str | None
    value: float | None


class QueryResult(BaseModel):
    total_matching: int
    aggregate: float | None  # the metric over all matching claims
    groups: list[Group]
    claims: list[ClaimSummary]


class Answer(BaseModel):
    question: str
    answer: str
    spec: QuerySpec | None
    result: QueryResult | None
