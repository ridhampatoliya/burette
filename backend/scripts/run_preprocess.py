"""Build the pre-processing working file + target files from the latest
consolidated run (the real Keystone part#-grain output).

Run:  python -m scripts.migrate_route_catalog   (once)
      python -m scripts.run_preprocess
"""
import asyncio
import json
from pathlib import Path

import asyncpg
import pandas as pd

from app import db
from app.config import settings
from app.execution.preprocess import build_preprocessing_workbook, build_target_files
from app.execution.route_catalog import load_routes, seed_demo
from app.services.events import company_id_by_name

COMPANY = "Veridian Sourcing (synthetic)"
RAW = Path(__file__).resolve().parents[2] / "samples" / "Keystone_Industrial_MRO_Spend_v2.xlsx"
OUTDIR = Path(__file__).resolve().parents[2] / "watch" / "output"


async def latest_rows(conn) -> list[dict]:
    r = await conn.fetchrow(
        "SELECT output FROM execution_run "
        "WHERE automation LIKE '%older-watch%' OR automation LIKE '%onsolidation%' "
        "ORDER BY created_at DESC LIMIT 1")
    return r["output"]["rows"] if r else []


async def main() -> None:
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY)
        n = await seed_demo(cid)
        routes = await load_routes(cid)
        print(f"Routing catalog: {n} category→supplier rules seeded.")

        async with db.acquire() as conn2:
            await conn2.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads,
                                       schema="pg_catalog")
            rows = await latest_rows(conn2)
        if not rows:
            print("No consolidated run found — run the watcher on a file first.")
            return

        raw_records = []
        if RAW.exists():
            rdf = pd.read_excel(RAW, dtype=str).fillna("")
            raw_records = rdf.to_dict("records")

        out = build_preprocessing_workbook(
            rows, raw_records, routes, OUTDIR / "preprocessing_working_file.xlsx")
        targets = build_target_files(rows, routes, OUTDIR / "targets")

        # routing coverage
        cats = {r.get("category") for r in rows}
        unassigned = sorted(c for c in cats if c not in routes)
        print(f"\nBuilt {out.name}: {len(rows)} part# rows · "
              f"tabs = Raw | Cleaned & Categorized | supplier_catalog | per-supplier")
        print(f"Target files: {[p.name for p in targets]}")
        if unassigned:
            print(f"⚠ categories with no routing rule (→ 'Unassigned' tab): {unassigned}")
        else:
            print("All categories routed ✓")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
