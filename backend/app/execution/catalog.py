"""Per-customer product catalog — load + correction upsert.

Keyed by product_key (part number upper-cased). Holds the analyst-confirmed
units-per-pack, canonical name, and category. The consolidation engine consults
this first; every correction makes the next run more accurate (the flywheel).
"""
from app import db


async def load_catalog(company_id) -> dict:
    """Return {product_key: {units_per_pack, canonical_name, category}}."""
    async with db.acquire() as conn:
        rows = await conn.fetch(
            "SELECT product_key, canonical_name, category, units_per_pack "
            "FROM product_catalog WHERE company_id = $1",
            company_id,
        )
    return {r["product_key"]: dict(r) for r in rows}


async def upsert_catalog(company_id, entries: list[dict]) -> int:
    """Write analyst corrections. entries: [{product_key, units_per_pack, ...}]."""
    async with db.acquire() as conn:
        for e in entries:
            await conn.execute(
                """INSERT INTO product_catalog
                   (company_id, product_key, canonical_name, category, units_per_pack, source)
                   VALUES ($1,$2,$3,$4,$5,$6)
                   ON CONFLICT (company_id, product_key) DO UPDATE
                   SET units_per_pack = EXCLUDED.units_per_pack,
                       canonical_name = COALESCE(EXCLUDED.canonical_name, product_catalog.canonical_name),
                       category = COALESCE(EXCLUDED.category, product_catalog.category),
                       source = EXCLUDED.source, updated_at = now()""",
                company_id, e["product_key"], e.get("canonical_name"),
                e.get("category"), e["units_per_pack"],
                e.get("source", "analyst_correction"),
            )
    return len(entries)
