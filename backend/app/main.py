import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from langfuse import get_client
from langfuse.langchain import CallbackHandler

from app.api import claims, feed, questions, workload, ws
from app.config import Settings
from app.db.connection import connect
from app.db.repository import ClaimRepository
from app.feed.source import ReplaySimulator
from app.llm.client import FakeLLM, LiveLLM, ReplayLLM, StructuredLLM
from app.llm.tracing import TracedLLM
from app.realtime.hub import ConnectionHub
from app.services.decisions import DecisionService
from app.services.ingest import IngestService, consume, pump
from app.services.questions import QuestionService
from app.services.triage import TriageService
from app.triage.graph import build_graph
from app.triage.llm import fake_classify_answer


def build_llm(settings: Settings) -> StructuredLLM:
    if settings.llm_mode == "live":
        if not settings.openrouter_api_key:
            raise RuntimeError("LLM_MODE=live needs OPENROUTER_API_KEY (see .env.example)")
        return LiveLLM(settings.openrouter_api_key, settings.llm_model, settings.llm_cache_dir)
    if settings.llm_mode == "replay":
        return ReplayLLM(settings.llm_model, settings.llm_cache_dir)
    return FakeLLM(fake_classify_answer)


def create_app(settings: Settings | None = None, llm: StructuredLLM | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.reset_db_on_start and settings.database_path != ":memory:":
            # The feed replays from the first claim on every start, so start clean too.
            for suffix in ("", "-wal", "-shm"):
                Path(settings.database_path + suffix).unlink(missing_ok=True)
        conn = connect(settings.database_path)
        repo = ClaimRepository(conn)
        hub = ConnectionHub()
        records = json.loads(Path(settings.claims_file).read_text())
        simulator = ReplaySimulator(records, speed=settings.feed_speed)
        llm_client = llm or build_llm(settings)
        if settings.langfuse_enabled:
            llm_client = TracedLLM(llm_client)
        graph = build_graph(llm_client)
        if settings.langfuse_enabled:
            handler = CallbackHandler()
            handler.run_inline = True  # so the model call nests inside its graph node
            graph = graph.with_config(callbacks=[handler], run_name="triage")
        ingest = IngestService(repo, hub, TriageService(repo, hub, graph))
        queue: asyncio.Queue[dict] = asyncio.Queue()
        tasks = [
            asyncio.create_task(pump(simulator, queue)),
            asyncio.create_task(consume(queue, ingest)),
        ]
        app.state.repo, app.state.hub, app.state.simulator = repo, hub, simulator
        app.state.decisions = DecisionService(repo, hub)
        app.state.llm_mode = settings.llm_mode
        feed_date = min(r["enol_timestamp"] for r in records)[:10] if records else "unknown"
        app.state.questions = QuestionService(repo, llm_client, feed_date)
        yield
        for task in tasks:
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(*tasks)
        conn.close()
        if settings.langfuse_enabled:
            get_client().shutdown()  # send the last traces before exit

    app = FastAPI(title="ENOL Liability Triage", lifespan=lifespan)
    app.include_router(claims.router)
    app.include_router(feed.router)
    app.include_router(workload.router)
    app.include_router(questions.router)
    app.include_router(ws.router)

    @app.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


logging.basicConfig(level=logging.INFO)
app = create_app()
