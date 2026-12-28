"""Phase 5 test — run the bottleneck agent, read persisted candidates back.

Assumes discovery has already run (a process exists). If not:
  python -m scripts.run_discovery

Run:  python -m scripts.run_bottleneck
"""
import asyncio

from app import db
from app.agents.bottleneck import run_bottleneck
from app.services.events import company_id_by_name

COMPANY_NAME = "Acme Corp (synthetic)"


async def main() -> None:
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY_NAME)
        if not cid:
            print("No synthetic company — seed + run discovery first.")
            return

        print("Running bottleneck agent...\n")
        res = await run_bottleneck(cid)
        print("Agent result:", res, "\n")
        if res["status"] != "done":
            return

        async with db.acquire() as conn:
            rows = await conn.fetch(
                """SELECT c.rank, c.title, c.rationale, c.hours_saved_wk, c.effort
                   FROM automation_candidate c
                   JOIN process p ON p.id = c.process_id
                   WHERE p.company_id = $1 ORDER BY c.rank""",
                cid,
            )
            run = await conn.fetchrow(
                "SELECT claude_tokens_in, claude_tokens_out, cost_usd "
                "FROM agent_run WHERE id = $1", res["run_id"],
            )

        print("TOP-3 AUTOMATION CANDIDATES:")
        for r in rows:
            hrs = f"{r['hours_saved_wk']:.0f}h/wk" if r["hours_saved_wk"] else "?"
            print(f"\n  #{r['rank']}  {r['title']}   [{r['effort']} effort · saves {hrs}]")
            print(f"      {r['rationale']}")
        print(f"\nRUN: tokens={run['claude_tokens_in']}/{run['claude_tokens_out']} "
              f"cost=${run['cost_usd']}")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
