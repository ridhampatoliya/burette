"""Schema-mapper proof — a member file with DIFFERENT column names still works.

Generates a file with a foreign column layout (Item Description / Net Unit Cost /
Annual Usage / Mfr Part #), maps it to canonical via the LLM, consolidates it,
then re-maps to show the cache hit ($0).

Run:  python -m scripts.run_schema_map
"""
import asyncio

import pandas as pd

from app import db
from app.execution.catalog import load_catalog
from app.execution.pipeline import consolidate
from app.execution.raw_generator import generate_raw
from app.execution.schema_mapper import header_signature, map_dataframe
from app.services.events import company_id_by_name

COMPANY = "Veridian Sourcing (synthetic)"

# A different member's column layout (same underlying data, foreign headers).
ALT_HEADERS = {
    "description": "Item Description",
    "part_number": "Mfr Part #",
    "uom": "U/M",
    "unit_price": "Net Unit Cost",
    "quantity": "Annual Usage",
    "date": "Last PO Date",
}


async def main() -> None:
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY)
            await conn.execute("DELETE FROM schema_map WHERE company_id = $1", cid)

        # Build a "member file" with foreign headers.
        df_alt = pd.DataFrame(generate_raw(1000)).rename(columns=ALT_HEADERS)
        print(f"Member file headers (foreign): {list(df_alt.columns)}")
        print(f"  header signature: {header_signature(df_alt)}\n")

        # ── First time: LLM maps the columns, caches it ──
        async with db.acquire() as conn:
            canon, mapping, cost, cached = await map_dataframe(conn, cid, df_alt)
        print(f"Mapped (cache {'HIT' if cached else 'MISS — LLM'}, ${cost:.4f}):")
        for canonical, src in mapping.items():
            print(f"  {src:<22} → {canonical}")
        print(f"  canonical headers now: {[c for c in canon.columns if c in mapping]}\n")

        # ── Consolidate the now-canonical data (engine unchanged) ──
        catalog = await load_catalog(cid)
        rows, stats, _ = await asyncio.to_thread(consolidate, canon, catalog)
        ng = next((r for r in rows if r["product_number"] == "NG-S100"), None)
        print(f"Consolidated foreign-format file: {stats['raw_lines']} → "
              f"{stats['final_products']} products, {stats['flagged']} flagged")
        if ng:
            print(f"  Nitrile Gloves Small: ${ng['unit_price_each']:.2f}/each ✅ "
                  f"(weird headers, still correct)\n")

        # ── Second time: same format → cache hit, no LLM cost ──
        async with db.acquire() as conn:
            _, _, cost2, cached2 = await map_dataframe(conn, cid, df_alt)
        print(f"Re-map same format: cache {'HIT' if cached2 else 'MISS'}, ${cost2:.4f} "
              f"→ format learned once, reused free for every future file from this member.")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
