"""Real Excel read/write — the analyst's actual file format in and out."""
from pathlib import Path

import pandas as pd

# The clean output template (column order the analyst expects).
OUTPUT_COLUMNS = [
    "product_group", "product_number", "product_description", "category",
    "unit_of_measure", "units_per_uom", "unit_price_each",
    "total_volume_each", "total_spend", "last_price_paid",
    "last_price_paid_date", "source_lines", "flag",
]


def read_raw(path: str | Path) -> pd.DataFrame:
    """Read a raw procurement .xlsx/.csv into a DataFrame (strings preserved)."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str)
    else:
        df = pd.read_csv(path, dtype=str)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df.fillna("")


def write_consolidated(rows: list[dict], path: str | Path) -> None:
    """Write the consolidated result to a clean .xlsx in template column order."""
    df = pd.DataFrame(rows)
    for c in OUTPUT_COLUMNS:
        if c not in df.columns:
            df[c] = None
    df = df[OUTPUT_COLUMNS]
    df.to_excel(path, index=False)
