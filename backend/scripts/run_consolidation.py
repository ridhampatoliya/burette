"""Consolidation proof — messy thousands-of-lines raw file → clean <500 products.

Generates realistic messy raw data (description variants, part# chaos, the
box-vs-each UoM price trap, many dates), runs the consolidation agent, validates
the hard cases, exports raw + consolidated CSVs, and applies the human gate.

Run:  python -m scripts.run_consolidation [n_raw]   (default 300)
"""
import asyncio
import csv
import sys
from pathlib import Path

from app import db
from app.execution.normalizer import decide, run_consolidation
from app.execution.raw_generator import generate_raw
from app.services.events import company_id_by_name

COMPANY = "Veridian Sourcing (synthetic)"
AUTOMATION = "Procurement consolidation + UoM normalization (thousands of lines)"
ROOT = Path(__file__).resolve().parents[2]


def _csv(path: Path, rows: list[dict]):
    if not rows:
        return
    keys = list({k for r in rows for k in r})
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


async def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    await db.connect()
    try:
        async with db.acquire() as conn:
            cid = await company_id_by_name(conn, COMPANY)
        if not cid:
            print("Seed first: python -m app.seed.synthetic")
            return

        raw = generate_raw(n)
        _csv(ROOT / "raw_procurement_raw.csv", raw)
        print(f"RAW: {len(raw)} messy lines (saved raw_procurement_raw.csv)")
        print("  sample of the mess:")
        for r in raw[:6]:
            print(f"    {r}")

        print(f"\nConsolidating {len(raw)} lines with the agent...\n")
        res = await run_consolidation(cid, AUTOMATION, raw)
        r = res["result"]

        out_rows = [row.model_dump() for row in r.rows]
        _csv(ROOT / "consolidated_output.csv", out_rows)

        print(f"CONSOLIDATED: {res['rows_in']} raw → {res['consolidated']} products "
              f"({res['rows_flagged']} flagged) · ${res['cost_usd']:.4f}")
        print("  saved consolidated_output.csv\n")
        print(f"  {'PRODUCT':<30}{'PART':<10}{'UoM':<6}{'$/each':>8}{'vol(ea)':>10}{'spend':>12}  last-paid")
        print("  " + "-" * 100)
        for row in sorted(r.rows, key=lambda x: -x.total_spend):
            flag = "  ⚑" if row.flag else ""
            print(f"  {row.product_description[:29]:<30}{(row.product_number or '-'):<10}"
                  f"{row.unit_of_measure:<6}{row.unit_price_each:>8.2f}{row.total_volume_each:>10,.0f}"
                  f"{row.total_spend:>12,.0f}  {row.last_price_paid:.2f}@{row.last_price_paid_date}{flag}")

        # ── Validate the UoM trap: nitrile gloves small should be ~$2.00/each ──
        print("\n--- VALIDATION: the box-vs-each price trap ---")
        ng = next((x for x in r.rows if "nitrile" in x.product_description.lower()
                   and "small" in x.product_description.lower()
                   or (x.product_number == "NG-S100")), None)
        if ng:
            ok = 1.7 <= ng.unit_price_each <= 2.4
            print(f"  Nitrile Gloves Small: ${ng.unit_price_each:.2f}/each "
                  f"(truth ~$2.00) from {ng.source_lines} raw lines, "
                  f"units_per_uom={ng.units_per_uom}  {'✅ correct' if ok else '❌ WRONG'}")
        else:
            print("  (nitrile small not found as distinct row)")

        print(f"\n  summary: {r.summary}")
        print("\n--- HUMAN GATE ---")
        d = await decide(res["run_id"], approved=True, who="maya@veridian.io")
        print(f"  ✅ {d['status']} by {d['approved_by']} — delivered.")
        print(f"\n  Compression: {res['rows_in']} → {res['consolidated']} "
              f"({100*(1-res['consolidated']/res['rows_in']):.0f}% fewer lines)")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
