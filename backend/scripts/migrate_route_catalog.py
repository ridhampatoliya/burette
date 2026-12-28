"""Non-destructive migration — supplier routing catalog (category → supplier).

The routing DECISION asset: which supplier gets which category. Per-company,
analyst-editable, compounds like the product catalog.

Run:  python -m scripts.migrate_route_catalog
"""
import asyncio

import asyncpg

from app.config import settings

DDL = """
CREATE TABLE IF NOT EXISTS supplier_route_catalog (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id  UUID REFERENCES company(id) ON DELETE CASCADE,
    category    TEXT NOT NULL,
    supplier    TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (company_id, category)
);
"""


async def main() -> None:
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(DDL)
        print("supplier_route_catalog table ready (non-destructive)")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
