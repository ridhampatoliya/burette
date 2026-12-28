"""Read a persisted process graph back out of the DB (for the bottleneck agent)."""
import asyncpg


async def latest_process(conn: asyncpg.Connection, company_id: str) -> dict | None:
    row = await conn.fetchrow(
        "SELECT id, name, confidence FROM process "
        "WHERE company_id = $1 ORDER BY built_at DESC LIMIT 1",
        company_id,
    )
    return dict(row) if row else None


async def process_steps(conn: asyncpg.Connection, process_id: str) -> list[dict]:
    rows = await conn.fetch(
        """SELECT s.seq, s.label, s.tool, s.volume, s.avg_duration_s,
                  s.is_bottleneck, a.display_name AS owner
           FROM process_step s LEFT JOIN actor a ON a.id = s.owner_actor_id
           WHERE s.process_id = $1 ORDER BY s.seq""",
        process_id,
    )
    return [dict(r) for r in rows]


async def process_edges(conn: asyncpg.Connection, process_id: str) -> list[dict]:
    rows = await conn.fetch(
        """SELECT fs.seq AS frm, ts.seq AS to_, e.avg_wait_s
           FROM process_edge e
           JOIN process_step fs ON fs.id = e.from_step
           JOIN process_step ts ON ts.id = e.to_step
           WHERE e.process_id = $1 ORDER BY fs.seq""",
        process_id,
    )
    return [dict(r) for r in rows]


async def list_candidates(conn: asyncpg.Connection, company_id) -> list[dict]:
    rows = await conn.fetch(
        """SELECT c.rank, c.title, c.rationale, c.hours_saved_wk, c.effort, c.status
           FROM automation_candidate c
           JOIN process p ON p.id = c.process_id
           WHERE p.company_id = $1 ORDER BY c.rank""",
        company_id,
    )
    return [dict(r) for r in rows]
