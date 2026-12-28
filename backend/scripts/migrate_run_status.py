"""Non-destructive migration — add async-run status + artifacts to execution_run.

  stage      : coarse progress within 'running' (classifying/mapping/consolidating/building)
  artifacts  : {working_file, targets:[...]} — output file paths for downloads

Run:  python -m scripts.migrate_run_status
"""
import asyncio

import asyncpg

from app.config import settings

DDL = """
ALTER TABLE execution_run ADD COLUMN IF NOT EXISTS stage TEXT;
ALTER TABLE execution_run ADD COLUMN IF NOT EXISTS artifacts JSONB;
ALTER TABLE execution_run ADD COLUMN IF NOT EXISTS error TEXT;
"""


async def main() -> None:
    conn = await asyncpg.connect(settings.database_url)
    try:
        await conn.execute(DDL)
        print("execution_run.stage + .artifacts ready (non-destructive)")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
