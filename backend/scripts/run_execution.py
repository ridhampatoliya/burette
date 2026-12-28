"""Execution proof — the product DELIVERS, not just suggests.

Takes a messy raw procurement file, runs the execution agent (the analyst's
manual cleaning + UoM normalization), shows before/after, then the human gate.

Run:  python -m scripts.run_execution
"""
import asyncio

from app import db
from app.execution.normalizer import decide, run_normalization
from app.execution.sample_data import RAW_PROCUREMENT
from app.services.events import company_id_by_name

COMPANY = "Veridian Sourcing (synthetic)"
AUTOMATION = "Procurement file cleaning + UoM normalization"


async def main() -> None:
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY)
        if not cid:
            print("Seed first: python -m app.seed.synthetic")
            return

        print("RAW INPUT (messy — as the customer sent it):\n")
        for r in RAW_PROCUREMENT[:6]:
            print(f"  {r}")
        print(f"  ... {len(RAW_PROCUREMENT)} rows total\n")

        print("Running execution agent (doing the analyst's manual work)...\n")
        res = await run_normalization(cid, AUTOMATION, RAW_PROCUREMENT)
        r = res["result"]

        print(f"CLEANED OUTPUT  (delivered, status: {res['status']}):\n")
        print(f"  {'PRODUCT':<34} {'UOM':<5} {'SRC':<14} {'PRICE':>8} {'SPEND':>11} {'CATEGORY':<16} FLAG")
        print("  " + "-" * 110)
        for row in r.rows:
            flag = row.flag or ""
            print(f"  {row.product_name[:33]:<34} {row.uom:<5} {row.uom_source:<14} "
                  f"{row.unit_price:>8.2f} {row.annual_spend:>11,.0f} {row.category[:15]:<16} {flag}")

        print(f"\n  summary: {r.summary}")
        print(f"  rows: {res['rows_in']} in · {res['rows_flagged']} flagged for review · "
              f"cost ${res['cost_usd']:.4f}")

        # ── The human gate ──
        print("\n--- HUMAN GATE ---")
        print(f"  {res['rows_flagged']} rows need analyst review before delivery.")
        print("  Analyst approves the cleaned file...")
        d = await decide(res["run_id"], approved=True, who="maya@veridian.io")
        print(f"  ✅ status: {d['status']} by {d['approved_by']}")
        print("\n  → Delivered. Hours of manual cleaning done in one pass, human-checked.")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
