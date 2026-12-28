"""Folder-watcher — the auto-capture trigger.

Watches an inbox folder. When a raw procurement file lands, it auto-reads,
consolidates (using the customer's catalog), writes a clean .xlsx to the output
folder, and logs an execution_run. No manual upload, no employee action — drop a
file (or save to the shared drive) and the clean file appears.

In production the same code points at the customer's shared/network drive.
"""
import asyncio
import json
import time
from pathlib import Path

import asyncpg
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from app.config import settings
from app.execution.classifier import classify_file
from app.execution.excel_io import read_raw, write_consolidated
from app.execution.pipeline import consolidate
from app.execution.schema_mapper import map_dataframe

WATCHED_EXT = (".xlsx", ".xls", ".csv")

# Ingestion router: file_type → which automation. Add routes as automations grow.
ROUTES = {
    "raw_procurement": "consolidate",
    "supplier_returned": "unsupported",   # savings-comparison automation: not built yet
    "other": "skip",
}


async def _process(path: Path, output_dir: Path, company: str) -> dict:
    """Self-contained: own DB connection (runs outside the app event loop)."""
    conn = await asyncpg.connect(settings.database_url)
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads,
                              schema="pg_catalog")
    try:
        cid = await conn.fetchval("SELECT id FROM company WHERE name = $1", company)
        catalog = {}
        if cid:
            rows = await conn.fetch(
                "SELECT product_key, canonical_name, category, units_per_pack "
                "FROM product_catalog WHERE company_id = $1", cid)
            catalog = {r["product_key"]: dict(r) for r in rows}

        df = read_raw(path)

        # ── Router gate: classify the file, route by type ──
        cls, cls_cost = classify_file(df)
        route = ROUTES.get(cls.file_type, "skip")
        if route != "consolidate":
            if cid:
                await conn.execute(
                    """INSERT INTO execution_run
                       (company_id, automation, status, rows_in, input, output, cost_usd)
                       VALUES ($1, 'Ingestion router', 'skipped', $2, $3, $4, $5)""",
                    cid, len(df), {"file": path.name},
                    {"file_type": cls.file_type, "route": route, "reason": cls.reason}, cls_cost)
            print(f"[watcher] {path.name}: classified '{cls.file_type}' "
                  f"({cls.confidence:.0%}) → {route}; not consolidated. {cls.reason}")
            return {"status": "skipped", "file_type": cls.file_type}

        # Map this member's column format → canonical (learned once, cached).
        map_cost = 0.0
        if cid:
            df, _, map_cost, _ = await map_dataframe(conn, cid, df)
        rows, stats, cost = consolidate(df, catalog)
        cost += map_cost + cls_cost
        out = output_dir / f"{path.stem}_consolidated.xlsx"
        write_consolidated(rows, out)

        if cid:
            await conn.execute(
                """INSERT INTO execution_run
                   (company_id, automation, status, rows_in, rows_flagged, input, output, cost_usd)
                   VALUES ($1, 'Auto folder-watch consolidation', 'pending_approval', $2, $3, $4, $5, $6)""",
                cid, stats["raw_lines"], stats["flagged"],
                {"file": path.name}, {"stats": stats, "rows": rows}, cost)

        print(f"[watcher] {path.name}: {stats['raw_lines']} → {stats['final_products']} "
              f"products · {stats['flagged']} flagged · {stats['catalog_lines_resolved']} "
              f"catalog-resolved · ${cost:.4f} → {out.name}")
        return stats
    finally:
        await conn.close()


def _stable(path: Path, tries: int = 12) -> bool:
    """Wait until the file stops growing (app still writing it)."""
    last = -1
    for _ in range(tries):
        try:
            sz = path.stat().st_size
        except FileNotFoundError:
            return False
        if sz == last and sz > 0:
            return True
        last = sz
        time.sleep(0.4)
    return True


class _Handler(FileSystemEventHandler):
    def __init__(self, output_dir: Path, company: str):
        self.output_dir = output_dir
        self.company = company

    def _maybe(self, p: str) -> None:
        path = Path(p)
        if path.suffix.lower() not in WATCHED_EXT:
            return
        if path.name.startswith(("~$", ".")):   # Excel lock / temp files
            return
        if not _stable(path):
            return
        try:
            asyncio.run(_process(path, self.output_dir, self.company))
        except Exception as ex:  # noqa: BLE001 — watcher must not die on one bad file
            print(f"[watcher] error on {path.name}: {ex}")

    def on_created(self, event):
        if not event.is_directory:
            self._maybe(event.src_path)

    def on_moved(self, event):
        if not event.is_directory:
            self._maybe(event.dest_path)


def watch(inbox: Path, output_dir: Path, company: str) -> Observer:
    inbox.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    obs = Observer()
    obs.schedule(_Handler(output_dir, company), str(inbox), recursive=False)
    obs.start()
    return obs
