import asyncio

import pytest

from app.feed.source import ReplaySimulator


def _collect(sim: ReplaySimulator, n: int) -> list[dict]:
    async def run():
        out = []
        async for record in sim.records():
            out.append(record)
            if len(out) == n:
                break
        return out

    return asyncio.run(asyncio.wait_for(run(), timeout=2))


def test_replays_in_time_order(records):
    sim = ReplaySimulator(list(reversed(records)), speed=1e6)
    sim.play()
    out = _collect(sim, len(records))
    assert [r["claim_id"] for r in out] == sorted(r["claim_id"] for r in records)
    assert sim.sent == sim.total == 50


def test_paused_feed_sends_nothing(records):
    sim = ReplaySimulator(records, speed=1e6)
    with pytest.raises(TimeoutError):
        _collect(sim, 1)
    assert sim.sent == 0


def test_speed_controls_the_gap(records):
    # Claims 1 and 2 are 11 feed-minutes apart: at speed 6600 that is about 0.1 s.
    sim = ReplaySimulator(records[:2], speed=6600)
    sim.play()

    async def gap():
        loop = asyncio.get_running_loop()
        it = sim.records()
        await anext(it)
        start = loop.time()
        await anext(it)
        return loop.time() - start

    assert 0.05 < asyncio.run(gap()) < 0.5
