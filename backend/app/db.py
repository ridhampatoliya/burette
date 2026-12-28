"""Postgres access via a shared asyncpg pool.

schema.sql is the canonical DDL. SQLAlchemy ORM models are deferred — we use
raw SQL against the schema for now (no model/DDL drift to manage in early phases).
"""
import json
from contextlib import asynccontextmanager

import asyncpg

from app.config import settings

_pool: asyncpg.Pool | None = None


async def connect() -> asyncpg.Pool:
    """Open the global pool. Call once on startup."""
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            settings.database_url,
            min_size=1,
            max_size=10,
            # Encode/decode jsonb columns as Python dicts automatically.
            init=_register_codecs,
        )
    return _pool


async def disconnect() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialized — call connect() first")
    return _pool


async def _register_codecs(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec(
        "jsonb",
        encoder=json.dumps,
        decoder=json.loads,
        schema="pg_catalog",
    )


@asynccontextmanager
async def acquire():
    async with pool().acquire() as conn:
        yield conn
