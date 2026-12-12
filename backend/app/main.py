import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.api import claims, feed, ws
from app.config import Settings
from app.db.connection import connect
from app.db.repository import ClaimRepository
from app.feed.source import ReplaySimulator
from app.realtime.hub import ConnectionHub
from app.services.ingest import IngestService, consume, pump


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        conn = connect(settings.database_path)
        repo = ClaimRepository(conn)
        hub = ConnectionHub()
        records = json.loads(Path(settings.claims_file).read_text())
        simulator = ReplaySimulator(records, speed=settings.feed_speed)
        queue: asyncio.Queue[dict] = asyncio.Queue()
        tasks = [
            asyncio.create_task(pump(simulator, queue)),
            asyncio.create_task(consume(queue, IngestService(repo, hub))),
        ]
        app.state.repo, app.state.hub, app.state.simulator = repo, hub, simulator
        yield
        for task in tasks:
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(*tasks)
        conn.close()

    app = FastAPI(title="ENOL Liability Triage", lifespan=lifespan)
    app.include_router(claims.router)
    app.include_router(feed.router)
    app.include_router(ws.router)

    @app.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


logging.basicConfig(level=logging.INFO)
app = create_app()
