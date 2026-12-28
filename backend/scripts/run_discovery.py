"""Phase 4 test — run the discovery agent on the synthetic company, then read
the persisted graph + run log back from the DB to prove it stuck.

Run:  python -m scripts.run_discovery
"""
import asyncio

from app import db
from app.agents.discovery import run_discovery
from app.services.events import company_id_by_name

COMPANY_NAME = "Acme Corp (synthetic)"


async def main() -> None:
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY_NAME)
        if not cid:
            print("No synthetic company — run `python -m app.seed.synthetic` first.")
            return

        print("Running discovery agent...\n")
        res = await run_discovery(cid)
        print("Agent result:", res, "\n")

        # Read it back from the DB — the point of Phase 4 is persistence.
        async with db.acquire() as conn:
            proc = await conn.fetchrow(
                "SELECT id, name, confidence FROM process WHERE company_id=$1", cid
            )
            steps = await conn.fetch(
                """SELECT s.seq, s.label, s.tool, s.volume, s.avg_duration_s,
                          s.is_bottleneck, a.display_name AS owner
                   FROM process_step s LEFT JOIN actor a ON a.id = s.owner_actor_id
                   WHERE s.process_id=$1 ORDER BY s.seq""",
                proc["id"],
            )
            edges = await conn.fetch(
                """SELECT fs.seq AS frm, ts.seq AS to_, e.avg_wait_s
                   FROM process_edge e
                   JOIN process_step fs ON fs.id = e.from_step
                   JOIN process_step ts ON ts.id = e.to_step
                   WHERE e.process_id=$1 ORDER BY fs.seq""",
                proc["id"],
            )
            run = await conn.fetchrow(
                """SELECT status, events_processed, claude_tokens_in,
                          claude_tokens_out, cost_usd FROM agent_run WHERE id=$1""",
                res["run_id"],
            )

        print(f"PERSISTED PROCESS: {proc['name']} (confidence {proc['confidence']:.2f})")
        print("STEPS:")
        for s in steps:
            flag = "  ⟵ BOTTLENECK" if s["is_bottleneck"] else ""
            dur = f"{s['avg_duration_s']//3600}h" if s["avg_duration_s"] else "-"
            print(f"  {s['seq']}. {s['label']}  [{s['owner'] or '?'} / {s['tool']}]  "
                  f"vol={s['volume']} dur={dur}{flag}")
        print("EDGES:")
        for e in edges:
            w = f"{e['avg_wait_s']//3600}h" if e["avg_wait_s"] else "-"
            print(f"  {e['frm']} → {e['to_']}: wait {w}")
        print(f"\nRUN LOG: status={run['status']} events={run['events_processed']} "
              f"tokens={run['claude_tokens_in']}/{run['claude_tokens_out']} "
              f"cost=${run['cost_usd']}")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
