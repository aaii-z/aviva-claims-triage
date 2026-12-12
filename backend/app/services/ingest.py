import asyncio
import logging

from pydantic import ValidationError

from app.db.repository import ClaimRepository
from app.domain.models import Claim
from app.feed.source import ClaimSource
from app.realtime.hub import ConnectionHub
from app.services.triage import TriageService

log = logging.getLogger(__name__)


class IngestService:
    """Validates a raw record, stores it once, tells the dashboards, then triages it."""

    def __init__(self, repo: ClaimRepository, hub: ConnectionHub, triage: TriageService) -> None:
        self._repo = repo
        self._hub = hub
        self._triage = triage

    async def handle(self, record: dict) -> bool:
        try:
            claim = Claim.model_validate(record)
        except ValidationError as err:
            # shortcut: rejected records are only logged; add a dead-letter table for real feeds.
            log.warning("rejected record %s: %s", record.get("claim_id"), err)
            return False
        if not self._repo.add(claim):
            return False
        summary = self._repo.get_summary(claim.claim_id)
        assert summary is not None
        await self._hub.broadcast(
            {
                "type": "claim.received",
                "claim_id": claim.claim_id,
                "data": summary.model_dump(mode="json"),
            }
        )
        # shortcut: triage runs inline, one claim at a time. At volume, put claims on a
        # separate triage queue with several workers.
        await self._triage.triage(claim)
        return True


async def pump(source: ClaimSource, queue: asyncio.Queue[dict]) -> None:
    """Producer: source -> queue."""
    async for record in source.records():
        await queue.put(record)


async def consume(queue: asyncio.Queue[dict], service: IngestService) -> None:
    """Consumer: queue -> ingest. One bad record must not stop the worker."""
    while True:
        record = await queue.get()
        try:
            await service.handle(record)
        except Exception:
            log.exception("failed to ingest record %s", record.get("claim_id"))
        finally:
            queue.task_done()
