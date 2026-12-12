import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Protocol


class ClaimSource(Protocol):
    """Where raw ENOL records come from. The simulator today; Kafka or Event Hubs later."""

    def records(self) -> AsyncIterator[dict]: ...


class ReplaySimulator:
    """Replays sample records in time order, sped up, with play / pause / speed controls."""

    TICK_SECONDS = 0.05

    def __init__(self, records: list[dict], speed: float) -> None:
        self._records = sorted(records, key=lambda r: datetime.fromisoformat(r["enol_timestamp"]))
        self.speed = speed
        self.sent = 0
        self._playing = asyncio.Event()

    @property
    def total(self) -> int:
        return len(self._records)

    @property
    def playing(self) -> bool:
        return self._playing.is_set()

    def play(self) -> None:
        self._playing.set()

    def pause(self) -> None:
        self._playing.clear()

    async def records(self) -> AsyncIterator[dict]:
        previous: datetime | None = None
        for record in self._records:
            arrived = datetime.fromisoformat(record["enol_timestamp"])
            if previous is not None:
                await self._wait_feed_seconds((arrived - previous).total_seconds())
            await self._playing.wait()
            previous = arrived
            self.sent += 1
            yield record

    async def _wait_feed_seconds(self, feed_seconds: float) -> None:
        # Wait in small ticks so pause and speed changes take effect straight away.
        while feed_seconds > 1e-9:
            await self._playing.wait()
            real_seconds = min(self.TICK_SECONDS, feed_seconds / self.speed)
            await asyncio.sleep(real_seconds)
            feed_seconds -= real_seconds * self.speed
