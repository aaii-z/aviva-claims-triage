from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_repo
from app.db.repository import ClaimRepository
from app.domain.models import Workload

router = APIRouter(prefix="/api/workload", tags=["workload"])


@router.get("")
async def workload(
    request: Request, repo: Annotated[ClaimRepository, Depends(get_repo)]
) -> Workload:
    result = repo.workload()
    result.ai.mode = request.app.state.llm_mode
    return result
