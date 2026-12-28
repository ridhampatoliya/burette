"""Supplier routing catalog — category → supplier. The routing decision asset.

load/upsert + a demo seed. Categories with no mapping resolve to 'Unassigned'
(a tab the analyst routes manually). Analyst edits compound like the product catalog.
"""
from app import db

# Demo mapping covering the synthetic MRO categories (the asset, seeded).
DEMO_ROUTES = {
    "General MRO": "Fastenal",
    "Fasteners": "Fastenal",
    "Safety/PPE": "Fastenal",
    "PPE": "Fastenal",
    "Material Handling": "Fastenal",
    "Lab Supplies": "Fastenal",
    "Lab": "Fastenal",
    "Electrical MRO": "Rexel",
    "Electrical": "Rexel",
    "Packaging": "Uline",
    "Office Supplies": "Staples",
}


async def load_routes(company_id) -> dict:
    async with db.acquire() as conn:
        rows = await conn.fetch(
            "SELECT category, supplier FROM supplier_route_catalog WHERE company_id = $1",
            company_id)
    return {r["category"]: r["supplier"] for r in rows}


async def upsert_routes(company_id, mapping: dict) -> int:
    async with db.acquire() as conn:
        for cat, sup in mapping.items():
            await conn.execute(
                """INSERT INTO supplier_route_catalog (company_id, category, supplier)
                   VALUES ($1, $2, $3)
                   ON CONFLICT (company_id, category) DO UPDATE
                   SET supplier = EXCLUDED.supplier, updated_at = now()""",
                company_id, cat, sup)
    return len(mapping)


async def seed_demo(company_id) -> int:
    return await upsert_routes(company_id, DEMO_ROUTES)
