"""Non-destructive migration — per-customer product catalog (the moat asset).

Analyst corrections accumulate here: units-per-pack, canonical name, category
per product, per company. The engine consults it first; accuracy compounds.

Run:  python -m scripts.migrate_catalog
"""
import asyncio

import asyncpg

from app.config import settings

DDL = """
CREATE TABLE IF NOT EXISTS product_catalog (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id     UUID REFERENCES company(id) ON DELETE CASCADE,
    product_key    TEXT NOT NULL,                       -- part number (upper) or canonical key
    canonical_name TEXT,
    category       TEXT,
    units_per_pack INT,                                 -- analyst-confirmed units per purchase UoM
    source         TEXT NOT NULL DEFAULT 'analyst_correction',
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (company_id, product_key)
);
"""


async def main() -> None:
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(DDL)
        print("product_catalog table ready (non-destructive)")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
