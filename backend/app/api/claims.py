from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_decisions, get_repo
from app.db.repository import ClaimRepository
from app.domain.models import (
    Assessment,
    AuditEvent,
    Claim,
    ClaimStatus,
    ClaimSummary,
    Decision,
    DecisionIn,
)
from app.services.decisions import (
    ClaimNotFound,
    ClaimNotReady,
    DecisionService,
    OverrideNeedsReason,
)

router = APIRouter(prefix="/api/claims", tags=["claims"])
Repo = Annotated[ClaimRepository, Depends(get_repo)]
Decisions = Annotated[DecisionService, Depends(get_decisions)]


def _require_claim(repo: ClaimRepository, claim_id: str) -> None:
    if repo.get_summary(claim_id) is None:
        raise HTTPException(status_code=404, detail=f"claim {claim_id} not found")


@router.get("")
async def list_claims(repo: Repo, status: ClaimStatus | None = None) -> list[ClaimSummary]:
    return repo.list_summaries(status)


@router.get("/{claim_id}")
async def get_claim(claim_id: str, repo: Repo) -> Claim:
    claim = repo.get(claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail=f"claim {claim_id} not found")
    return claim


@router.get("/{claim_id}/assessment")
async def get_assessment(claim_id: str, repo: Repo) -> Assessment:
    assessment = repo.latest_assessment(claim_id)
    if assessment is None:
        raise HTTPException(status_code=404, detail=f"no assessment for claim {claim_id}")
    return assessment


@router.post("/{claim_id}/decision", status_code=201)
async def decide(claim_id: str, body: DecisionIn, service: Decisions) -> Decision:
    try:
        return await service.decide(claim_id, body)
    except ClaimNotFound as err:
        raise HTTPException(status_code=404, detail=f"claim {err} not found") from err
    except ClaimNotReady as err:
        raise HTTPException(status_code=409, detail=str(err)) from err
    except OverrideNeedsReason as err:
        raise HTTPException(status_code=422, detail=str(err)) from err


@router.get("/{claim_id}/decisions")
async def list_decisions(claim_id: str, repo: Repo) -> list[Decision]:
    _require_claim(repo, claim_id)
    return repo.decisions(claim_id)


@router.get("/{claim_id}/audit")
async def audit_trail(claim_id: str, repo: Repo) -> list[AuditEvent]:
    _require_claim(repo, claim_id)
    return [AuditEvent.model_validate(e) for e in repo.audit_events(claim_id)]
