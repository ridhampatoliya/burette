"""Event + actor access for the discovery agent."""
import asyncpg


async def company_id_by_name(conn: asyncpg.Connection, name: str) -> str | None:
    return await conn.fetchval("SELECT id FROM company WHERE name = $1", name)


async def load_events(conn: asyncpg.Connection, company_id: str) -> list[dict]:
    """All events for a company, actor name resolved, oldest first."""
    rows = await conn.fetch(
        """SELECT e.occurred_at, a.display_name AS actor, e.source, e.action,
                  e.object_ref, e.tool, e.body_text, e.metadata
           FROM event e
           LEFT JOIN actor a ON a.id = e.actor_id
           WHERE e.company_id = $1
           ORDER BY e.occurred_at""",
        company_id,
    )
    return [dict(r) for r in rows]


async def resolve_actor_ids(
    conn: asyncpg.Connection, company_id: str, names: set[str]
) -> dict[str, str]:
    """Map actor display names (as the LLM reports them) -> actor.id.

    A first taste of identity resolution: the agent emits a name string, we
    bind it back to a real actor row. Unmatched names → step owner stays null.
    """
    if not names:
        return {}
    rows = await conn.fetch(
        "SELECT id, display_name FROM actor "
        "WHERE company_id = $1 AND display_name = ANY($2::text[])",
        company_id, list(names),
    )
    return {r["display_name"]: r["id"] for r in rows}
