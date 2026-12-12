from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_repo
from app.db.repository import ClaimRepository
from app.domain.models import Assessment, Claim, ClaimStatus, ClaimSummary

router = APIRouter(prefix="/api/claims", tags=["claims"])
Repo = Annotated[ClaimRepository, Depends(get_repo)]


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
