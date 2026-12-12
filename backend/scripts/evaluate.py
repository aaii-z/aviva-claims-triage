"""Score the keyword rules and each model against the hand-labelled sets in data/eval/.

uv run python -m scripts.evaluate                                  # replay: saved replies, offline
uv run python -m scripts.evaluate --mode live --runs 3             # real cost, latency, agreement
uv run python -m scripts.evaluate --out ../docs/evaluation-results.md
"""

import argparse
import asyncio
import copy
import json
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from app.config import PROJECT_ROOT, Settings
from app.domain.models import Claim
from app.llm.client import LLMCall
from app.main import build_llm
from app.triage.graph import build_graph, run_triage
from app.triage.rules import rules_suggestion

EVAL_DIR = PROJECT_ROOT / "data" / "eval"
MODELS = ["openai/gpt-4.1-nano", "openai/gpt-4.1-mini"]


@dataclass
class Prediction:
    cause: str | None
    liability: str | None
    uncertain: bool | None  # None: the approach has no notion of uncertainty


def macro_f1(gold: list[str], pred: list[str | None]) -> float:
    """Mean F1 over the classes in the gold labels; every class counts the same."""
    scores = []
    for label in sorted(set(gold)):
        tp = sum(g == label and p == label for g, p in zip(gold, pred, strict=True))
        fp = sum(g != label and p == label for g, p in zip(gold, pred, strict=True))
        fn = sum(g == label and p != label for g, p in zip(gold, pred, strict=True))
        scores.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
    return sum(scores) / len(scores)


def score(cases: list[dict], preds: list[Prediction]) -> dict:
    pairs = list(zip(cases, preds, strict=True))
    n = len(pairs)
    cause_ok = [p.cause in [c["cause_code"], *c["also_ok"]] for c, p in pairs]
    liab_ok = [p.liability in [c["liability"], *c["also_ok"]] for c, p in pairs]
    both_ok = [a and b for a, b in zip(cause_ok, liab_ok, strict=True)]
    result = {
        "n": n,
        "cause_strict": sum(p.cause == c["cause_code"] for c, p in pairs) / n,
        "cause_ok": sum(cause_ok) / n,
        "liability_strict": sum(p.liability == c["liability"] for c, p in pairs) / n,
        "liability_ok": sum(liab_ok) / n,
        "both_ok": sum(both_ok) / n,
        "cause_macro_f1": macro_f1([c["cause_code"] for c in cases], [p.cause for p in preds]),
        "mistakes": Counter(
            f"{c['cause_code']} → {p.cause}"
            for (c, p), ok in zip(pairs, cause_ok, strict=True)
            if not ok
        ),
    }
    if preds[0].uncertain is not None:
        flagged = [p.uncertain for p in preds]
        wrong = [not ok for ok in both_ok]
        kept = [ok for ok, f in zip(both_ok, flagged, strict=True) if not f]
        result |= {
            "uncertain": sum(flagged),
            "wrong": sum(wrong),
            "wrong_flagged": sum(w and f for w, f in zip(wrong, flagged, strict=True)),
            "ok_when_not_flagged": sum(kept) / len(kept) if kept else None,
        }
    return result


def load_sets(claims_file: Path) -> dict[str, tuple[list[dict], list[Claim]]]:
    records = {r["claim_id"]: r for r in json.loads(claims_file.read_text())}
    sample = json.loads((EVAL_DIR / "sample.json").read_text())
    heldout = json.loads((EVAL_DIR / "heldout.json").read_text())

    def heldout_claim(case: dict) -> Claim:
        record = copy.deepcopy(next(iter(records.values())))
        record["claim_id"] = case["id"]
        record["incident"]["circumstances_text"] = case["text"]
        record["damage"]["areas"] = case["damage_areas"]
        record["third_party"]["present"] = case["third_party_present"]
        record["third_party"]["number_of_vehicles"] = case["third_party_vehicles"]
        return Claim.model_validate(record)

    return {
        "Sample (50 claims, 10 distinct texts)": (
            sample,
            [Claim.model_validate(records[c["id"]]) for c in sample],
        ),
        "Held-out (20 new texts)": (heldout, [heldout_claim(c) for c in heldout]),
    }


async def run_model(settings: Settings, claims: list[Claim]) -> list[tuple[Prediction, LLMCall]]:
    graph = build_graph(build_llm(settings))
    limit = asyncio.Semaphore(5)

    async def one(claim: Claim):
        async with limit:
            a, call = await run_triage(graph, claim)
        s = a.suggestion
        pred = Prediction(s and s.cause_code.value, s and s.liability.value, a.uncertain)
        return pred, call

    return await asyncio.gather(*(one(c) for c in claims))


def pct(x: float | None) -> str:
    return "-" if x is None else f"{x:.0%}"


def accuracy_table(rows: list[tuple[str, dict]]) -> list[str]:
    lines = [
        "| Approach | Cause strict | Cause acceptable | Cause macro F1 | Liability strict "
        "| Liability acceptable | Both acceptable | Uncertain | Wrong & flagged "
        "| Accuracy when not flagged |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, r in rows:
        flag = (
            [
                str(r["uncertain"]),
                f"{r['wrong_flagged']}/{r['wrong']}",
                pct(r["ok_when_not_flagged"]),
            ]
            if "uncertain" in r
            else ["-", "-", "-"]
        )
        lines.append(
            f"| {name} | {pct(r['cause_strict'])} | {pct(r['cause_ok'])} "
            f"| {r['cause_macro_f1']:.2f} | {pct(r['liability_strict'])} "
            f"| {pct(r['liability_ok'])} | {pct(r['both_ok'])} | " + " | ".join(flag) + " |"
        )
    return lines


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["live", "replay"], default="replay")
    parser.add_argument(
        "--runs", type=int, default=1, help="live only: repeat to measure agreement"
    )
    parser.add_argument("--out", type=Path, help="also write the report to this markdown file")
    args = parser.parse_args()
    if args.mode == "replay" and args.runs != 1:
        parser.error("--runs needs --mode live (replay gives the same answer every time)")

    base = replace(Settings.from_env(), llm_mode=args.mode)
    sets = load_sets(Path(base.claims_file))
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    out = [
        "# Evaluation results",
        "",
        f"Generated by `backend/scripts/evaluate.py` (mode `{args.mode}`, {stamp}). "
        "See `docs/EVALUATION.md` for the method.",
    ]
    live_rows, notes = [], []
    for set_name, (cases, claims) in sets.items():
        rules = [rules_suggestion(c.incident.circumstances_text) for c in claims]
        rules_preds = [
            Prediction(s and s.cause_code.value, s and s.liability.value, None) for s in rules
        ]
        rows = [("Keyword rules", score(cases, rules_preds))]
        for model in MODELS:
            runs = [
                await run_model(replace(base, llm_model=model), claims) for _ in range(args.runs)
            ]
            rows.append((model.split("/")[1], score(cases, [p for p, _ in runs[-1]])))
            if misses := sum(c is not None and c.outcome == "cache_miss" for _, c in runs[-1]):
                notes.append(
                    f"{model} on {set_name}: {misses} cache misses used the rules fallback"
                )
            if args.mode == "live":
                calls = [c for run in runs for _, c in run]
                answers = [[(p.cause, p.liability) for p, _ in run] for run in runs]
                agree = sum(len(set(case)) == 1 for case in zip(*answers, strict=True)) / len(
                    claims
                )
                both = [score(cases, [p for p, _ in run])["both_ok"] for run in runs]
                live_rows.append((set_name, model, calls, agree, both))

        out += ["", f"## {set_name}", "", *accuracy_table(rows), ""]
        out += ["Mistakes (cause code, true → predicted):", ""]
        for name, r in rows:
            listed = ", ".join(f"{k} ×{v}" for k, v in r["mistakes"].most_common()) or "none"
            out.append(f"- **{name}**: {listed}")

    if live_rows:
        out += [
            "",
            f"## Cost, latency and stability ({args.runs} live runs per set)",
            "",
            "| Set | Model | Calls | Failed | Cost per 1,000 claims | Latency p50 | Latency max "
            "| Same answer in every run | Both acceptable, per run |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for set_name, model, calls, agree, both in live_rows:
            ms = sorted(c.latency_ms for c in calls)
            cost = sum(c.cost_usd or 0 for c in calls) / len(calls) * 1000
            failed = sum(c.outcome != "ok" for c in calls)
            out.append(
                f"| {set_name.split(' (')[0]} | {model.split('/')[1]} | {len(calls)} | {failed} "
                f"| ${cost:.2f} | {median(ms) / 1000:.1f} s | {ms[-1] / 1000:.1f} s "
                f"| {pct(agree)} | {', '.join(pct(b) for b in both)} |"
            )

    if notes:
        out += ["", "**Warning:** no saved reply for some claims; run once with `--mode live`.", ""]
        out += [f"- {n}" for n in notes]
    report = "\n".join(out) + "\n"
    print(report)
    if args.out:
        args.out.write_text(report)


if __name__ == "__main__":
    asyncio.run(main())
