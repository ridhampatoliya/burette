"""Eval harness — score the agent across ALL synthetic scenarios.

For each scenario: run discovery N times (in-memory, no DB writes), score the
returned graph against that scenario's `expected`, report per-metric pass rate +
step-count spread. Then an overall accuracy number across scenarios.

This is the regression harness: change a prompt → re-run → see if any scenario
(including the no-stall false-positive test) regressed.
"""
import asyncio
from collections import Counter

from app import db
from app.claude.client import discover
from app.eval.scorer import score
from app.seed.scenarios import SCENARIOS
from app.services.events import company_id_by_name, load_events


async def run_eval(n: int = 3) -> dict:
    await db.connect()
    try:
        overall_pass = overall_checks = 0
        total_cost = 0.0

        for sc in SCENARIOS:
            async with db.acquire() as conn:
                cid = await company_id_by_name(conn, sc.company_name)
                if not cid:
                    print(f"[skip] {sc.key}: not seeded — run `python -m app.seed.synthetic`")
                    continue
                events = await load_events(conn, cid)

            bn = "bottleneck" if sc.expected["has_bottleneck"] else "no-bottleneck"
            print(f"\n=== {sc.key}  ({sc.company_name}) — "
                  f"{len(events)} events · {bn} · {n} runs ===")

            passes: dict[str, int] = {}
            detail: dict[str, str] = {}
            keys: list[str] = []
            step_counts: Counter[int] = Counter()

            for i in range(n):
                res = await asyncio.to_thread(discover, events)
                total_cost += res.cost_usd
                step_counts[len(res.graph.steps)] += 1
                scored = score(res.graph, sc.expected)
                if not keys:
                    keys = list(scored)
                    passes = {k: 0 for k in keys}
                for k in keys:
                    if scored[k][0]:
                        passes[k] += 1
                    detail[k] = scored[k][1]

            for k in keys:
                mark = "✅" if passes[k] == n else ("⚠️ " if passes[k] else "❌")
                print(f"  {k:<20} {passes[k]}/{n}  {mark}  ({detail[k]})")
                overall_pass += passes[k]
                overall_checks += n
            print(f"  step-count spread: {dict(sorted(step_counts.items()))}")

        pct = (overall_pass / overall_checks * 100) if overall_checks else 0
        print(f"\nOVERALL: {overall_pass}/{overall_checks} = {pct:.0f}%   "
              f"total cost: ${total_cost:.2f}")
        return {"pass": overall_pass, "checks": overall_checks,
                "pct": pct, "cost": total_cost}
    finally:
        await db.disconnect()
