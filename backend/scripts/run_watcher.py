"""Run the folder-watcher.

  python -m scripts.run_watcher          → watch forever; drop .xlsx into watch/inbox/
  python -m scripts.run_watcher --demo   → self-test: drops a file, waits, shows output

In production point INBOX at the customer's shared/network drive.
"""
import sys
import time
from pathlib import Path

import pandas as pd

from app.execution.raw_generator import generate_raw
from app.execution.watcher import watch

ROOT = Path(__file__).resolve().parents[2]
INBOX = ROOT / "watch" / "inbox"
OUTPUT = ROOT / "watch" / "output"
COMPANY = "Veridian Sourcing (synthetic)"


def main() -> None:
    demo = "--demo" in sys.argv
    obs = watch(INBOX, OUTPUT, COMPANY)
    print(f"[watcher] watching {INBOX}")
    print(f"[watcher] output → {OUTPUT}\n")
    try:
        if demo:
            time.sleep(1)
            drop = INBOX / "customer_dropfile.xlsx"
            pd.DataFrame(generate_raw(1500)).to_excel(drop, index=False)
            print(f"[demo] dropped {drop.name} (1500 messy lines) into inbox — watcher should pick it up...\n")

            expected = OUTPUT / "customer_dropfile_consolidated.xlsx"
            for _ in range(60):  # up to ~120s for the LLM step
                if expected.exists():
                    time.sleep(1)
                    out = pd.read_excel(expected)
                    print(f"\n[demo] ✅ clean file appeared: {expected.name}")
                    print(f"[demo] {len(out)} consolidated products, "
                          f"{out['flag'].notna().sum()} flagged")
                    print(out[["product_description", "product_number", "unit_price_each",
                               "total_spend"]].head(8).to_string(index=False))
                    return
                time.sleep(2)
            print("[demo] timed out waiting for output")
        else:
            print("Drop .xlsx files into the inbox. Ctrl+C to stop.")
            while True:
                time.sleep(1)
    finally:
        obs.stop()
        obs.join()


if __name__ == "__main__":
    main()
