from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_questions
from app.questions.spec import Answer
from app.services.questions import QuestionService

router = APIRouter(prefix="/api/questions", tags=["questions"])


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@router.post("")
async def ask(
    body: QuestionIn, service: Annotated[QuestionService, Depends(get_questions)]
) -> Answer:
    return await service.ask(body.question)
