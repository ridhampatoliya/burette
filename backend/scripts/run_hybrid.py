"""Hybrid-scale consolidation proof — thousands of lines, real Excel in/out.

Generates a big messy .xlsx, runs the hybrid pipeline (pandas bulk + LLM
reconcile), writes a clean .xlsx, validates the trap + scale + cost.

Run:  python -m scripts.run_hybrid [n_raw]   (default 5000)
"""
import sys
import time
from pathlib import Path

from app.execution.excel_io import read_raw, write_consolidated
from app.execution.pipeline import consolidate
from app.execution.raw_generator import generate_raw

ROOT = Path(__file__).resolve().parents[2]
RAW_XLSX = ROOT / "mro_raw_big.xlsx"
CLEAN_XLSX = ROOT / "mro_consolidated.xlsx"


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5000

    import pandas as pd
    raw = generate_raw(n)
    pd.DataFrame(raw).to_excel(RAW_XLSX, index=False)
    print(f"Generated {len(raw)} messy raw lines → {RAW_XLSX.name}")

    df = read_raw(RAW_XLSX)
    print(f"Read {len(df)} rows from Excel. Running hybrid pipeline...\n")

    t0 = time.time()
    rows, stats, cost = consolidate(df)
    dt = time.time() - t0
    write_consolidated(rows, CLEAN_XLSX)

    print(f"HYBRID RESULT ({dt:.1f}s):")
    print(f"  {stats['raw_lines']} raw → {stats['candidate_groups']} code-grouped "
          f"→ {stats['final_products']} final products  ({stats['flagged']} flagged)")
    print(f"  LLM cost ${stats['cost_usd']:.4f}  (LLM only saw the ~{stats['candidate_groups']} groups, not {stats['raw_lines']} rows)")
    print(f"  wrote {CLEAN_XLSX.name}\n")

    print(f"  {'PRODUCT':<30}{'PART':<11}{'$/each':>8}{'vol(ea)':>12}{'spend':>13}  flag")
    print("  " + "-" * 92)
    for r in rows[:12]:
        print(f"  {r['product_description'][:29]:<30}{(r['product_number'] or '-'):<11}"
              f"{(r['unit_price_each'] or 0):>8.2f}{r['total_volume_each']:>12,.0f}"
              f"{r['total_spend']:>13,.0f}  {(r['flag'] or '')[:30]}")

    print("\n--- VALIDATION: box-vs-each trap at scale ---")
    ng = next((r for r in rows if r["product_number"] == "NG-S100"), None)
    if ng:
        ok = 1.7 <= (ng["unit_price_each"] or 0) <= 2.4
        print(f"  Nitrile Gloves Small: ${ng['unit_price_each']:.2f}/each (truth ~2.00) "
              f"from {ng['source_lines']} raw lines  {'✅' if ok else '❌'}")
    print(f"  compression: {stats['raw_lines']} → {stats['final_products']} "
          f"({100*(1-stats['final_products']/stats['raw_lines']):.1f}% fewer)")


if __name__ == "__main__":
    main()
