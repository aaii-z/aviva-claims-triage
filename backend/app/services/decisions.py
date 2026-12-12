from app.db.repository import ClaimRepository
from app.domain.models import (
    MIN_OVERRIDE_REASON_CHARS,
    ClaimStatus,
    Decision,
    DecisionIn,
)
from app.realtime.hub import ConnectionHub


class ClaimNotFound(Exception):
    pass


class ClaimNotReady(Exception):
    pass


class OverrideNeedsReason(Exception):
    pass


class DecisionService:
    """A handler confirms or overrides the AI suggestion. Overrides must say why."""

    def __init__(self, repo: ClaimRepository, hub: ConnectionHub) -> None:
        self._repo = repo
        self._hub = hub

    async def decide(self, claim_id: str, body: DecisionIn) -> Decision:
        summary = self._repo.get_summary(claim_id)
        if summary is None:
            raise ClaimNotFound(claim_id)
        if summary.status is ClaimStatus.NEW:
            raise ClaimNotReady(f"claim {claim_id} has not been triaged yet")
        assessment = self._repo.latest_assessment(claim_id)
        suggestion = assessment.suggestion if assessment else None
        agreed = suggestion is not None and (
            (body.cause_code, body.liability) == (suggestion.cause_code, suggestion.liability)
        )
        if not agreed and len((body.reason or "").strip()) < MIN_OVERRIDE_REASON_CHARS:
            raise OverrideNeedsReason(
                f"changing the suggestion needs a reason of at least "
                f"{MIN_OVERRIDE_REASON_CHARS} characters"
            )
        decision = self._repo.add_decision(
            claim_id, assessment.id if assessment else None, body, agreed
        )
        updated = self._repo.get_summary(claim_id)
        assert updated is not None
        await self._hub.broadcast(
            {"type": "claim.updated", "claim_id": claim_id, "data": updated.model_dump(mode="json")}
        )
        return decision
