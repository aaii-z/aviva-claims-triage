from fastapi import Request

from app.db.repository import ClaimRepository
from app.feed.source import ReplaySimulator
from app.services.decisions import DecisionService
from app.services.questions import QuestionService


def get_repo(request: Request) -> ClaimRepository:
    return request.app.state.repo


def get_simulator(request: Request) -> ReplaySimulator:
    return request.app.state.simulator


def get_decisions(request: Request) -> DecisionService:
    return request.app.state.decisions


def get_questions(request: Request) -> QuestionService:
    return request.app.state.questions
