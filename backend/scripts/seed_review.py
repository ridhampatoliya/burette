"""Seed a review-ready consolidation run (with flagged rows) for the analyst UI.

Clears the catalog so there ARE flagged products to correct, consolidates a
generated file, stores the full result in execution_run.output.

Run:  python -m scripts.seed_review
"""
import asyncio
import json

import pandas as pd

from app import db
from app.execution.pipeline import consolidate
from app.execution.raw_generator import generate_raw
from app.services.events import company_id_by_name

COMPANY = "Veridian Sourcing (synthetic)"


async def main() -> None:
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY)
            await conn.execute("DELETE FROM product_catalog WHERE company_id=$1", cid)

        df = pd.DataFrame(generate_raw(1500))
        rows, stats, cost = await asyncio.to_thread(consolidate, df, {})

        async with db.acquire() as conn:
            run_id = await conn.fetchval(
                """INSERT INTO execution_run
                   (company_id, automation, status, rows_in, rows_flagged, input, output, cost_usd)
                   VALUES ($1,'Procurement consolidation','pending_approval',$2,$3,$4,$5,$6)
                   RETURNING id""",
                cid, stats["raw_lines"], stats["flagged"],
                {"file": "northwind_spend_2025.xlsx"}, {"stats": stats, "rows": rows}, cost)

        print(f"Seeded review run {run_id}")
        print(f"  {stats['raw_lines']} → {stats['final_products']} products, "
              f"{stats['flagged']} flagged (ready to correct in the UI)")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
