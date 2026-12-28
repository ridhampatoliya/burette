"""Seed all synthetic scenarios — each as its own company with its own process.

Run:  python -m app.seed.synthetic

Three scenarios (see scenarios.py): invoice (single bottleneck), onboarding
(multi-team), expense (no bottleneck — false-positive test). Each company's
known ground truth lives on its Scenario.expected, used by the eval harness.
"""
import asyncio
import random

from app.seed._util import connect, make_actors, make_company, reset_company
from app.seed.scenarios import SCENARIOS

SEED = 42


async def main() -> None:
    random.seed(SEED)
    conn = await connect()
    try:
        for sc in SCENARIOS:
            await reset_company(conn, sc.company_name)
            company_id = await make_company(conn, sc.company_name)
            actor_ids = await make_actors(conn, company_id, sc.actors)
            n = await sc.generate(conn, company_id, actor_ids)
            bn = "bottleneck" if sc.expected["has_bottleneck"] else "NO bottleneck"
            print(f"{sc.key:<12} {sc.company_name:<26} "
                  f"actors={len(actor_ids)} events={n}  ({bn})")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
