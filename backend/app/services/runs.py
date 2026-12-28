"""agent_run logging — every discovery run is recorded with status + cost.

This is the admin/margin-tracking surface (the 'what you see as Burette' view):
which runs happened, succeeded/failed, and what each cost in Claude tokens.
"""
import asyncpg


async def get_run(conn: asyncpg.Connection, run_id) -> dict | None:
    row = await conn.fetchrow(
        """SELECT id, company_id, kind, status, events_processed,
                  claude_tokens_in, claude_tokens_out, cost_usd, error,
                  started_at, finished_at
           FROM agent_run WHERE id = $1""",
        run_id,
    )
    return dict(row) if row else None


async def start_run(conn: asyncpg.Connection, company_id: str, kind: str) -> str:
    return await conn.fetchval(
        "INSERT INTO agent_run (company_id, kind, status, started_at) "
        "VALUES ($1, $2, 'running', now()) RETURNING id",
        company_id, kind,
    )


async def finish_run(
    conn: asyncpg.Connection,
    run_id: str,
    status: str,
    tokens_in: int = 0,
    tokens_out: int = 0,
    cost_usd: float = 0.0,
    events_processed: int = 0,
    error: str | None = None,
) -> None:
    await conn.execute(
        """UPDATE agent_run
           SET status = $2, claude_tokens_in = $3, claude_tokens_out = $4,
               cost_usd = $5, events_processed = $6, error = $7, finished_at = now()
           WHERE id = $1""",
        run_id, status, tokens_in, tokens_out, cost_usd, events_processed, error,
    )
