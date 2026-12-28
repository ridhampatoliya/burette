"""Phase 1 test — prove async run + LIVE STATUS (the 'is it done?' backbone).

Generates a small messy file, starts a run as a background task, and polls the
run's status/stage live until done — exactly what the web app will do.

Run:  python -m scripts.test_run_service
"""
import asyncio
from pathlib import Path

import asyncpg
import pandas as pd

from app.config import settings
from app.execution.raw_generator import generate_raw
from app.execution.run_service import create_run, execute_run
from app.services.events import company_id_by_name

COMPANY = "Veridian Sourcing (synthetic)"
TMP = Path(__file__).resolve().parents[2] / "watch" / "inbox" / "_test_small.xlsx"


async def _status(rid):
    c = await asyncpg.connect(settings.database_url)
    try:
        r = await c.fetchrow("SELECT status, stage, rows_in, rows_flagged, artifacts "
                             "FROM execution_run WHERE id=$1", rid)
        return dict(r)
    finally:
        await c.close()


async def main() -> None:
    from app import db
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await conn.fetchval("SELECT id FROM company WHERE name=$1", COMPANY)
        pd.DataFrame(generate_raw(600)).to_excel(TMP, index=False)
        print(f"test file: {TMP.name} (600 rows)\n")

        rid = await create_run(cid, TMP.name)
        print(f"run {rid} created (queued). Starting background execution + polling…\n")

        task = asyncio.create_task(execute_run(rid, cid, str(TMP)))
        seen = None
        while not task.done():
            s = await _status(rid)
            key = (s["status"], s["stage"])
            if key != seen:
                print(f"  [{s['status']:<8}] stage={s['stage']}")
                seen = key
            await asyncio.sleep(1)
        await task  # surface errors

        s = await _status(rid)
        print(f"\nFINAL: status={s['status']} rows_in={s['rows_in']} "
              f"flagged={s['rows_flagged']}")
        print(f"artifacts: {s['artifacts']}")
    finally:
        await db.disconnect()
        TMP.unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(main())
