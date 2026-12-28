"""Non-destructive migration — add the execution_run table without dropping data.

Run:  python -m scripts.migrate_execution
"""
import asyncio

import asyncpg

from app.config import settings

DDL = """
CREATE TABLE IF NOT EXISTS execution_run (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id    UUID REFERENCES company(id) ON DELETE CASCADE,
    automation    TEXT NOT NULL,                       -- which automation ran
    status        TEXT NOT NULL DEFAULT 'pending_approval',  -- pending_approval | approved | rejected
    rows_in       INT,
    rows_flagged  INT,
    input         JSONB,
    output        JSONB,
    cost_usd      NUMERIC(10,4) DEFAULT 0,
    approved_by   TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at    TIMESTAMPTZ
);
"""


async def main() -> None:
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(DDL)
        print("execution_run table ready (non-destructive)")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
