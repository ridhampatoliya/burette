"""Hard eval — score each scenario on CLEAN vs MESSIFIED events, side by side.

Shows the accuracy delta when data degrades (name variants, gaps, missing
fields). Surfaces failure modes cheaply before facing real ingestion.

Run:  python -m scripts.run_hard_eval [N]   (default N=2; cost ~$2 at N=2)
"""
import asyncio
import sys
from collections import Counter

from app import db
from app.claude.client import discover
from app.eval.messify import messify
from app.eval.scorer import score
from app.seed.scenarios import SCENARIOS
from app.services.events import company_id_by_name, load_events


async def _run(events, expected, n) -> tuple[dict, list[str]]:
    passes: dict[str, int] = {}
    keys: list[str] = []
    for _ in range(n):
        res = await asyncio.to_thread(discover, events)
        scored = score(res.graph, expected)
        if not keys:
            keys = list(scored)
            passes = {k: 0 for k in keys}
        for k in keys:
            if scored[k][0]:
                passes[k] += 1
    return passes, keys


async def run_hard_eval(n: int = 2) -> None:
    await db.connect()
    try:
        tot_clean = tot_messy = tot_checks = 0
        for sc in SCENARIOS:
            async with db.acquire() as conn:
                cid = await company_id_by_name(conn, sc.company_name)
                if not cid:
                    continue
                events = await load_events(conn, cid)

            clean, keys = await _run(events, sc.expected, n)
            messy, _ = await _run(messify(events), sc.expected, n)

            print(f"\n=== {sc.key} ({len(events)} events) — clean vs messy, {n} runs ===")
            for k in keys:
                c, m = clean[k], messy[k]
                flag = "" if m >= c else "   ⬇ DROP"
                print(f"  {k:<20} clean {c}/{n}   messy {m}/{n}{flag}")
                tot_clean += c
                tot_messy += m
                tot_checks += n

        cp = tot_clean / tot_checks * 100
        mp = tot_messy / tot_checks * 100
        print(f"\nOVERALL  clean {cp:.0f}%   messy {mp:.0f}%   "
              f"(degradation: {cp - mp:.0f} pts)")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(run_hard_eval(int(sys.argv[1]) if len(sys.argv) > 1 else 2))
