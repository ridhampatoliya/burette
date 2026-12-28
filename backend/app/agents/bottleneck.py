"""Bottleneck agent — persisted graph → top-3 automation candidates → DB.

Phase 5. Reads the latest process for a company, asks Claude for the highest
impact-to-effort automations, writes automation_candidate rows, logs the run.
This is the customer-facing payoff: "here's what to automate + ROI".
"""
import asyncio

from app import db
from app.claude.client import recommend
from app.services.graph import latest_process, process_edges, process_steps
from app.services.runs import finish_run, start_run


async def run_bottleneck(company_id: str) -> dict:
    async with db.acquire() as conn:
        run_id = await start_run(conn, company_id, "analysis")
        try:
            proc = await latest_process(conn, company_id)
            if not proc:
                await finish_run(conn, run_id, "failed", error="no process — run discovery first")
                return {"run_id": run_id, "status": "failed", "reason": "no process"}

            steps = await process_steps(conn, proc["id"])
            edges = await process_edges(conn, proc["id"])

            result = await asyncio.to_thread(
                recommend, proc["name"], proc["confidence"], steps, edges
            )
            cands = result.candidates.candidates

            async with conn.transaction():
                await conn.execute(
                    "DELETE FROM automation_candidate WHERE process_id = $1", proc["id"]
                )
                for c in cands:
                    await conn.execute(
                        """INSERT INTO automation_candidate
                           (process_id, title, rationale, hours_saved_wk, effort, rank, status)
                           VALUES ($1,$2,$3,$4,$5,$6,'suggested')""",
                        proc["id"], c.title, c.rationale, c.hours_saved_wk, c.effort, c.rank,
                    )

            await finish_run(
                conn, run_id, "done",
                tokens_in=result.tokens_in, tokens_out=result.tokens_out,
                cost_usd=result.cost_usd, events_processed=len(steps),
            )
            return {
                "run_id": run_id, "status": "done", "process_id": proc["id"],
                "candidates": len(cands), "cost_usd": result.cost_usd,
            }
        except Exception as ex:
            await finish_run(conn, run_id, "failed", error=str(ex)[:500])
            raise
