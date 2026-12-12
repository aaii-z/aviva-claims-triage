from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_repo
from app.db.repository import ClaimRepository
from app.domain.models import Workload

router = APIRouter(prefix="/api/workload", tags=["workload"])


@router.get("")
async def workload(repo: Annotated[ClaimRepository, Depends(get_repo)]) -> Workload:
    return repo.workload()
