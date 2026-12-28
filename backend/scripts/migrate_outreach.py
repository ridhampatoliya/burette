"""Non-destructive migration — add the supplier_outreach table.

Run:  python -m scripts.migrate_outreach
"""
import asyncio

import asyncpg

from app.config import settings

DDL = """
CREATE TABLE IF NOT EXISTS supplier_outreach (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id        UUID REFERENCES execution_run(id) ON DELETE CASCADE,
    company_id    UUID REFERENCES company(id) ON DELETE CASCADE,
    supplier      TEXT NOT NULL,
    product_count INT,
    spend         NUMERIC(14,2),
    subject       TEXT,
    body          TEXT,
    status        TEXT NOT NULL DEFAULT 'draft',       -- draft | approved
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    approved_at   TIMESTAMPTZ
);
"""


async def main() -> None:
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(DDL)
        print("supplier_outreach table ready (non-destructive)")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
