"""Discovery agent — events → process graph → persisted to DB, run logged.

Phase 4. Orchestrates: start run → load events → Claude (off the event loop) →
write process/process_step/process_edge in one transaction → finish run with cost.
"""
import asyncio

from app import db
from app.claude.client import discover
from app.services.events import load_events, resolve_actor_ids
from app.services.runs import finish_run, start_run


def _h2s(hours: float | None) -> int | None:
    """LLM reports hours; schema stores seconds."""
    return None if hours is None else int(hours * 3600)


async def run_discovery(company_id: str) -> dict:
    async with db.acquire() as conn:
        run_id = await start_run(conn, company_id, "discovery")
        try:
            events = await load_events(conn, company_id)
            if not events:
                await finish_run(conn, run_id, "failed", error="no events")
                return {"run_id": run_id, "status": "failed", "reason": "no events"}

            # Claude call is sync — run off the event loop so we don't block.
            result = await asyncio.to_thread(discover, events)
            graph = result.graph

            async with conn.transaction():
                # Clean rerun: drop prior process for this company (cascades).
                await conn.execute(
                    "DELETE FROM process WHERE company_id = $1", company_id
                )
                proc_id = await conn.fetchval(
                    "INSERT INTO process (company_id, name, confidence) "
                    "VALUES ($1, $2, $3) RETURNING id",
                    company_id, graph.process_name, graph.confidence,
                )

                names = {s.owner_hint for s in graph.steps if s.owner_hint}
                owner_id = await resolve_actor_ids(conn, company_id, names)

                seq_to_step: dict[int, str] = {}
                for s in graph.steps:
                    sid = await conn.fetchval(
                        """INSERT INTO process_step
                           (process_id, seq, label, owner_actor_id, tool,
                            avg_duration_s, volume, is_bottleneck)
                           VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id""",
                        proc_id, s.seq, s.label, owner_id.get(s.owner_hint),
                        s.tool, _h2s(s.avg_duration_hours), s.volume, s.is_bottleneck,
                    )
                    seq_to_step[s.seq] = sid

                for e in graph.edges:
                    f, t = seq_to_step.get(e.from_seq), seq_to_step.get(e.to_seq)
                    if f and t:
                        await conn.execute(
                            "INSERT INTO process_edge "
                            "(process_id, from_step, to_step, avg_wait_s) "
                            "VALUES ($1,$2,$3,$4)",
                            proc_id, f, t, _h2s(e.avg_wait_hours),
                        )

            await finish_run(
                conn, run_id, "done",
                tokens_in=result.tokens_in, tokens_out=result.tokens_out,
                cost_usd=result.cost_usd, events_processed=len(events),
            )
            return {
                "run_id": run_id, "status": "done", "process_id": proc_id,
                "process": graph.process_name, "steps": len(graph.steps),
                "edges": len(graph.edges), "cost_usd": result.cost_usd,
            }
        except Exception as ex:
            await finish_run(conn, run_id, "failed", error=str(ex)[:500])
            raise
