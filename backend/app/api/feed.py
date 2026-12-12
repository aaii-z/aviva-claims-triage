from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_simulator
from app.feed.source import ReplaySimulator

router = APIRouter(prefix="/api/feed", tags=["feed"])
Sim = Annotated[ReplaySimulator, Depends(get_simulator)]


class FeedStatus(BaseModel):
    playing: bool
    speed: float
    sent: int
    total: int


class SpeedIn(BaseModel):
    speed: float = Field(gt=0, le=10_000, description="Feed minutes per real minute")


def _status(sim: ReplaySimulator) -> FeedStatus:
    return FeedStatus(playing=sim.playing, speed=sim.speed, sent=sim.sent, total=sim.total)


@router.get("")
async def status(sim: Sim) -> FeedStatus:
    return _status(sim)


@router.post("/play")
async def play(sim: Sim) -> FeedStatus:
    sim.play()
    return _status(sim)


@router.post("/pause")
async def pause(sim: Sim) -> FeedStatus:
    sim.pause()
    return _status(sim)


@router.post("/speed")
async def set_speed(body: SpeedIn, sim: Sim) -> FeedStatus:
    sim.speed = body.speed
    return _status(sim)
