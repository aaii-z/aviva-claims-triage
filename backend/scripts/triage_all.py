"""Run the triage pipeline over every sample claim and print a summary.

uv run python -m scripts.triage_all            # mode from .env (live / replay / fake)
uv run python -m scripts.triage_all --mode replay --out results.json
"""

import argparse
import asyncio
import json
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean

from app.config import Settings
from app.domain.models import Claim
from app.main import build_classifier
from app.triage.graph import build_graph, run_triage


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["live", "replay", "fake"])
    parser.add_argument("--model")
    parser.add_argument("--out", type=Path, help="write all assessments as JSON")
    parser.add_argument("--concurrency", type=int, default=5)
    args = parser.parse_args()

    settings = Settings.from_env()
    settings = replace(
        settings,
        llm_mode=args.mode or settings.llm_mode,
        llm_model=args.model or settings.llm_model,
    )
    graph = build_graph(build_classifier(settings))
    claims = [Claim.model_validate(r) for r in json.loads(Path(settings.claims_file).read_text())]

    limit = asyncio.Semaphore(args.concurrency)

    async def one(claim: Claim):
        async with limit:
            return await run_triage(graph, claim)

    results = await asyncio.gather(*(one(c) for c in claims))

    print(f"{'claim':<16}{'cause':<24}{'liability':<11}{'conf':>5}  {'unc':<4}{'prio':<9}source")
    for a, _ in results:
        s = a.suggestion
        print(
            f"{a.claim_id:<16}{s.cause_code if s else '-':<24}{s.liability if s else '-':<11}"
            f"{s.confidence if s else 0:>5.2f}  {'yes' if a.uncertain else 'no':<4}"
            f"{a.priority.band} {a.priority.score:<5}{a.source}"
        )
    calls = [c for _, c in results if c]
    costs = [c.cost_usd for c in calls if c.cost_usd is not None]
    outcomes = {o: sum(c.outcome == o for c in calls) for o in {c.outcome for c in calls}}
    print(f"\nmode={settings.llm_mode} model={settings.llm_model} calls={len(calls)} {outcomes}")
    if calls:
        print(
            f"mean latency {mean(c.latency_ms for c in calls):.0f} ms, total cost ${sum(costs):.5f}"
        )
    print(f"uncertain: {sum(a.uncertain for a, _ in results)}/{len(results)}")

    if args.out:
        payload = [
            {"assessment": a.model_dump(mode="json"), "llm_call": asdict(c) if c else None}
            for a, c in results
        ]
        args.out.write_text(json.dumps(payload, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
