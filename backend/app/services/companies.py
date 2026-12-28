"""Company lookups for the API."""
import asyncpg


async def list_companies(conn: asyncpg.Connection) -> list[dict]:
    rows = await conn.fetch(
        "SELECT id, name, plan, created_at FROM company ORDER BY created_at"
    )
    return [dict(r) for r in rows]


async def get_company(conn: asyncpg.Connection, company_id) -> dict | None:
    row = await conn.fetchrow(
        "SELECT id, name, plan FROM company WHERE id = $1", company_id
    )
    return dict(row) if row else None
