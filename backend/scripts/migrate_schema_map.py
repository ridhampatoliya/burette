"""Non-destructive migration — per-member column-format maps (a moat asset).

Each member company sends a stable file format. We learn the column→canonical
mapping once (keyed by the file's header signature) and reuse it for free.

Run:  python -m scripts.migrate_schema_map
"""
import asyncio

import asyncpg

from app.config import settings

DDL = """
CREATE TABLE IF NOT EXISTS schema_map (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id       UUID REFERENCES company(id) ON DELETE CASCADE,
    header_signature TEXT NOT NULL,          -- hash of the source file's column headers
    member_label     TEXT,                   -- optional human label
    mapping          JSONB NOT NULL,         -- {canonical_field: source_column}
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (company_id, header_signature)
);
"""


async def main() -> None:
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(DDL)
        print("schema_map table ready (non-destructive)")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
