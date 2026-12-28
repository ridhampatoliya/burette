"""Unified pre-processing run service — the backbone the web app + watcher share.

  create_run(company_id, filename) → run_id (status='queued')
  execute_run(run_id, company_id, file_path) → runs the pipeline async, flipping
    status/stage: queued → running(classifying→mapping→consolidating→building)
    → done | failed | skipped, and stores artifact file paths for download.

Self-manages its own DB connection so it works from the API (BackgroundTasks),
the watcher, or a script — no dependency on the app pool.
"""
import asyncio
import json
from pathlib import Path

import asyncpg
import pandas as pd

from app.config import settings
from app.execution.classifier import classify_file
from app.execution.excel_io import read_raw
from app.execution.pipeline import consolidate
from app.execution.preprocess import build_preprocessing_workbook, build_target_files
from app.execution.route_catalog import DEMO_ROUTES
from app.execution.schema_mapper import map_dataframe

RUNS_DIR = Path(__file__).resolve().parents[2].parent / "watch" / "output" / "runs"

STAGES = ["classifying", "mapping", "consolidating", "building"]


async def _conn() -> asyncpg.Connection:
    c = await asyncpg.connect(settings.database_url)
    await c.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads,
                           schema="pg_catalog")
    return c


async def create_run(company_id, filename: str) -> str:
    conn = await _conn()
    try:
        return await conn.fetchval(
            """INSERT INTO execution_run (company_id, automation, status, stage, input)
               VALUES ($1, 'Pre-processing', 'queued', 'queued', $2) RETURNING id""",
            company_id, {"file": filename})
    finally:
        await conn.close()


async def _set(conn, run_id, **cols):
    keys = list(cols)
    sets = ", ".join(f"{k}=${i+2}" for i, k in enumerate(keys))
    await conn.execute(f"UPDATE execution_run SET {sets} WHERE id=$1",
                       run_id, *[cols[k] for k in keys])


async def _load_product_catalog(conn, company_id) -> dict:
    rows = await conn.fetch(
        "SELECT product_key, canonical_name, category, units_per_pack "
        "FROM product_catalog WHERE company_id=$1", company_id)
    return {r["product_key"]: dict(r) for r in rows}


async def _load_routes(conn, company_id) -> dict:
    rows = await conn.fetch(
        "SELECT category, supplier FROM supplier_route_catalog WHERE company_id=$1",
        company_id)
    if rows:
        return {r["category"]: r["supplier"] for r in rows}
    # seed demo routes on first run
    for cat, sup in DEMO_ROUTES.items():
        await conn.execute(
            "INSERT INTO supplier_route_catalog (company_id, category, supplier) "
            "VALUES ($1,$2,$3) ON CONFLICT (company_id, category) DO NOTHING",
            company_id, cat, sup)
    return dict(DEMO_ROUTES)


async def execute_run(run_id, company_id, file_path: str) -> dict:
    conn = await _conn()
    try:
        await _set(conn, run_id, status="running", stage="classifying")
        df = read_raw(file_path)
        raw_records = df.head(2000).to_dict("records")

        cls, _ = await asyncio.to_thread(classify_file, df)
        if cls.file_type != "raw_procurement":
            await _set(conn, run_id, status="skipped", stage=None,
                       output={"file_type": cls.file_type, "reason": cls.reason})
            return {"run_id": run_id, "status": "skipped", "file_type": cls.file_type}

        await _set(conn, run_id, stage="mapping")
        df, _mapping, _mc, _cached = await map_dataframe(conn, company_id, df)

        await _set(conn, run_id, stage="consolidating")
        catalog = await _load_product_catalog(conn, company_id)
        rows, stats, cost = await asyncio.to_thread(consolidate, df, catalog)

        await _set(conn, run_id, stage="building")
        routes = await _load_routes(conn, company_id)
        rd = RUNS_DIR / str(run_id)
        working = build_preprocessing_workbook(
            rows, raw_records, routes, rd / "preprocessing_working_file.xlsx")
        targets = build_target_files(rows, routes, rd / "targets")

        artifacts = {"working_file": working.name,
                     "targets": [t.name for t in targets]}
        await _set(conn, run_id, status="done", stage=None,
                   rows_in=stats["raw_lines"], rows_flagged=stats["flagged"],
                   cost_usd=cost, output={"stats": stats, "rows": rows},
                   artifacts=artifacts)
        return {"run_id": run_id, "status": "done",
                "products": stats.get("distinct_products"),
                "part_rows": stats.get("part_lines"), "flagged": stats["flagged"]}
    except Exception as ex:                       # noqa: BLE001
        await _set(conn, run_id, status="failed", stage=None, error=str(ex)[:500])
        raise
    finally:
        await conn.close()


def run_dir(run_id) -> Path:
    return RUNS_DIR / str(run_id)
