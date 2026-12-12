from fastapi import Request

from app.db.repository import ClaimRepository
from app.feed.source import ReplaySimulator


def get_repo(request: Request) -> ClaimRepository:
    return request.app.state.repo


def get_simulator(request: Request) -> ReplaySimulator:
    return request.app.state.simulator
