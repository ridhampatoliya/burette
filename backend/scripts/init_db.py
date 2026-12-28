"""Apply schema.sql to the database. Idempotent-ish: drops known tables first.

Usage:  python -m scripts.init_db
schema.sql lives at the repo root (one level above backend/).
"""
import asyncio
from pathlib import Path

import asyncpg

from app.config import settings

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema.sql"

# Drop in dependency order so a re-run starts clean (dev only).
DROP = """
DROP TABLE IF EXISTS agent_run, automation_candidate, process_edge, process_step,
    process, event, actor_identity, actor, connection, app_user, company CASCADE;
"""


async def main() -> None:
    sql = SCHEMA_PATH.read_text()
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(DROP)
        await conn.execute(sql)
        print(f"Applied schema from {SCHEMA_PATH}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
