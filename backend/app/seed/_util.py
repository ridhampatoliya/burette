"""Shared helpers for synthetic scenario generation."""
import json

import asyncpg

from app.config import settings

# Unrelated chatter scattered into every scenario — the agent must reject it.
NOISE_WORDS = ["lunch", "general", "pto", "coffee", "wifi", "standup", "wfh", "random"]
NOISE_MESSAGES = [
    "anyone grabbing lunch?", "standup in 5", "PR is up for review",
    "coffee machine is broken again", "great work last week", "wfh today",
    "can someone approve my PTO", "the wifi is flaky", "happy friday",
]


async def connect() -> asyncpg.Connection:
    conn = await asyncpg.connect(settings.database_url)
    await conn.set_type_codec(
        "jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog"
    )
    return conn


async def reset_company(conn: asyncpg.Connection, name: str) -> None:
    await conn.execute("DELETE FROM company WHERE name = $1", name)


async def make_company(conn: asyncpg.Connection, name: str) -> str:
    return await conn.fetchval(
        "INSERT INTO company (name, plan) VALUES ($1, 'trial') RETURNING id", name
    )


async def make_actors(conn: asyncpg.Connection, company_id: str,
                      actors: list[dict]) -> dict[str, str]:
    """Create actors + cross-tool identities. Returns key -> actor_id."""
    ids: dict[str, str] = {}
    for a in actors:
        aid = await conn.fetchval(
            "INSERT INTO actor (company_id, display_name, primary_email) "
            "VALUES ($1, $2, $3) RETURNING id",
            company_id, a["name"], a["email"],
        )
        ids[a["key"]] = aid
        for provider, ext in a["identities"]:
            await conn.execute(
                "INSERT INTO actor_identity (actor_id, provider, external_id) "
                "VALUES ($1, $2, $3)",
                aid, provider, ext,
            )
    return ids


async def insert_event(conn, company_id, actor_id, source, action, object_type,
                       object_ref, tool, occurred_at, metadata, body_text=None):
    await conn.execute(
        """INSERT INTO event
           (company_id, source, actor_id, action, object_type, object_ref,
            tool, occurred_at, metadata, body_text)
           VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)""",
        company_id, source, actor_id, action, object_type, object_ref,
        tool, occurred_at, metadata, body_text,
    )
