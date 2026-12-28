"""The flywheel proof — corrections make the next run more accurate.

run 1: no catalog → some products mis-priced (ambiguous UoM), flagged.
correct: analyst confirms units-per-pack for the flagged products → catalog.
run 2: SAME file, now with catalog → those products resolve correctly, flags drop.

This is the moat made tangible: the tool gets smarter every time the analyst
touches it, and the catalog is a proprietary asset a competitor can't copy.

Run:  python -m scripts.run_flywheel
"""
import asyncio

import pandas as pd

from app import db
from app.execution.catalog import load_catalog, upsert_catalog
from app.execution.pipeline import consolidate
from app.execution.raw_generator import CANON, generate_raw
from app.services.events import company_id_by_name

COMPANY = "Veridian Sourcing (synthetic)"
# The analyst's product knowledge (ground truth) — keyed by part number.
TRUTH = {c["part"].upper(): c for c in CANON}


def _cb(rows):
    r = next((x for x in rows if x["product_number"] == "CB-20A"), None)
    return r["unit_price_each"] if r else None


async def main() -> None:
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY)
            # fresh start: clear any prior catalog for a clean demo
            await conn.execute("DELETE FROM product_catalog WHERE company_id = $1", cid)

        df = pd.DataFrame(generate_raw(3000))  # fixed file, reused both runs
        print(f"File: {len(df)} raw lines (same file both runs)\n")

        # ── RUN 1 — no catalog ──
        cat = await load_catalog(cid)
        rows1, s1, _ = await asyncio.to_thread(consolidate, df, cat)
        flagged1 = [r for r in rows1 if r["flag"]]
        print(f"RUN 1 (catalog empty): {s1['final_products']} products · "
              f"{s1['flagged']} flagged · Circuit Breaker ${_cb(rows1):.2f}/each (truth $8.90)")
        print(f"  flagged products: {[r['product_number'] for r in flagged1]}\n")

        # ── ANALYST CORRECTS the flagged products → catalog ──
        corrections = []
        for r in flagged1:
            t = TRUTH.get(r["product_number"])
            if t:
                corrections.append({
                    "product_key": r["product_number"],
                    "units_per_pack": t["box_units"],
                    "canonical_name": t["name"],
                    "category": t["cat"],
                })
        n = await upsert_catalog(cid, corrections)
        print(f"ANALYST CORRECTS {n} products → written to catalog "
              f"({[c['product_key']+':'+str(c['units_per_pack']) for c in corrections]})\n")

        # ── RUN 2 — same file, now with catalog ──
        cat = await load_catalog(cid)
        rows2, s2, _ = await asyncio.to_thread(consolidate, df, cat)
        print(f"RUN 2 (catalog has {len(cat)} products): {s2['final_products']} products · "
              f"{s2['flagged']} flagged · Circuit Breaker ${_cb(rows2):.2f}/each "
              f"· {s2['catalog_lines_resolved']} lines resolved via catalog")

        print("\n--- FLYWHEEL ---")
        print(f"  flagged:        {s1['flagged']} → {s2['flagged']}")
        print(f"  Circuit Breaker ${_cb(rows1):.2f} → ${_cb(rows2):.2f}  (truth $8.90)")
        print(f"  catalog now holds {len(cat)} analyst-confirmed products — "
              f"every future file for this customer benefits. This asset compounds.")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
