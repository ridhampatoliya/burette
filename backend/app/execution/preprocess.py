"""Pre-processing output builder — turns consolidated part#-grain rows into the
analyst's working file (the real deliverable format), and the per-supplier
target files.

Closes the pre-processing gaps:
  • tabbed working file: Raw | Cleaned & Categorized | per-supplier tabs | catalog
  • UoM helper columns emitted (Unit Cost each via formula)
  • catalog-driven Route to Supplier (live VLOOKUP into the catalog tab) + split
  • target files (real price stripped, target = cost*(1-margin))
  • REAL FORMULAS everywhere (analysts audit, not opaque values)
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

HEAD = Font(bold=True, color="1F2A44")
GRAY = PatternFill("solid", fgColor="D9D9D9")
HELP = PatternFill("solid", fgColor="BDD7EE")   # formula helper cols

# Cleaned & Categorized columns (H + K are formulas)
CLEAN_COLS = ["Product Group", "Part Number", "Product Description", "Internal Category",
              "Units/Pack", "Total Volume (each)", "Total Spend", "Unit Cost (each)",
              "Last Price Paid", "Last Price Date", "Route to Supplier", "Flag"]
# index:        1            2           3                  4
#               5            6                  7             8 (formula)
#               9            10                 11 (formula)  12


def _table(ws, ref, name):
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(t)


def _header(ws, cols, fills=None):
    for c, h in enumerate(cols, 1):
        cell = ws.cell(1, c, h); cell.font = HEAD
        cell.fill = fills[c - 1] if fills else GRAY


def _write_clean(ws, rows, with_route_formula=True):
    fills = [GRAY] * len(CLEAN_COLS)
    fills[7] = HELP; fills[10] = HELP            # Unit Cost each, Route
    _header(ws, CLEAN_COLS, fills)
    for i, r in enumerate(rows, start=2):
        ws.cell(i, 1, r.get("product_group"))
        ws.cell(i, 2, r.get("product_number"))
        ws.cell(i, 3, r.get("product_description"))
        ws.cell(i, 4, r.get("category"))
        ws.cell(i, 5, r.get("units_per_uom"))
        ws.cell(i, 6, r.get("total_volume_each"))
        ws.cell(i, 7, r.get("total_spend"))
        ws.cell(i, 8, f"=IF(F{i}=0,0,G{i}/F{i})")          # Unit Cost each = spend/volume
        ws.cell(i, 9, r.get("last_price_paid"))
        ws.cell(i, 10, r.get("last_price_paid_date"))
        if with_route_formula:
            ws.cell(i, 11, f'=IFERROR(VLOOKUP(D{i},supplier_catalog!A:B,2,FALSE),"Unassigned")')
        else:
            ws.cell(i, 11, r.get("_route"))
        ws.cell(i, 12, r.get("flag"))
    return len(rows) + 1


def build_preprocessing_workbook(rows: list[dict], raw_records: list[dict],
                                 routes: dict, out_path: str | Path,
                                 raw_limit: int = 2000) -> Path:
    """rows = consolidated part#-grain dicts; raw_records = raw line dicts;
    routes = {category: supplier}."""
    wb = Workbook()

    # 1. Raw (as received) — sampled for openability
    raw = wb.active; raw.title = "Raw (as received)"
    if raw_records:
        cols = list(raw_records[0].keys())
        _header(raw, cols)
        sample = raw_records[:raw_limit]
        for i, rec in enumerate(sample, start=2):
            for c, k in enumerate(cols, 1):
                raw.cell(i, c, rec.get(k))
        if len(raw_records) > raw_limit:
            raw.cell(len(sample) + 3, 1,
                     f"… {len(raw_records)-raw_limit:,} more raw rows (sampled for display)")
        _table(raw, f"A1:{_col(len(cols))}{len(sample)+1}", "RawTbl")

    # 2. Cleaned & Categorized (formulas + route VLOOKUP)
    cc = wb.create_sheet("Cleaned & Categorized")
    last = _write_clean(cc, rows)
    _table(cc, f"A1:{_col(len(CLEAN_COLS))}{last}", "CleanTbl")

    # 3. supplier_catalog tab (for the live VLOOKUP + the routing asset)
    sc = wb.create_sheet("supplier_catalog")
    _header(sc, ["Internal Category", "Route to Supplier"])
    for i, (cat, sup) in enumerate(sorted(routes.items()), start=2):
        sc.cell(i, 1, cat); sc.cell(i, 2, sup)
    _table(sc, f"A1:B{len(routes)+1}", "SupRouteCatalog")

    # 4. per-supplier split tabs (resolved route)
    by_sup: dict[str, list] = {}
    for r in rows:
        sup = routes.get(r.get("category"), "Unassigned")
        by_sup.setdefault(sup, []).append(r)
    for sup, sub in by_sup.items():
        ws = wb.create_sheet(f"To {sup}"[:31])
        l = _write_clean(ws, sub, with_route_formula=False)
        _table(ws, f"A1:{_col(len(CLEAN_COLS))}{l}", f"Split_{_safe(sup)}")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def build_target_files(rows: list[dict], routes: dict, out_dir: str | Path,
                       margin_lo: float = 0.03, margin_hi: float = 0.04) -> list[Path]:
    """One target file per supplier — the OUTBOUND file. CONFIDENTIALITY: the
    member's real unit cost appears NOWHERE. Target = real * (1 - randomized
    3-4%), baked as a VALUE (no formula → no real cost referenced in the file).
    The real cost stays only in the internal working file (manager compares via
    signed link before sending)."""
    import random as _r
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    by_sup: dict[str, list] = {}
    for r in rows:
        sup = routes.get(r.get("category"), "Unassigned")
        if sup == "Unassigned":
            continue
        by_sup.setdefault(sup, []).append(r)

    paths = []
    cols = ["Product Group", "Part Number", "Units/Pack", "Total Volume (each)",
            "Target Unit Cost (quote at or below)"]
    for sup, sub in by_sup.items():
        wb = Workbook(); ws = wb.active; ws.title = f"Target ({sup})"[:31]
        ws["A1"] = ("CONFIDENTIAL target file — member's actual price is NOT shown. "
                    "Target reflects a 3-4% reduction; quote at or below.")
        ws["A1"].font = Font(bold=True)
        for c, h in enumerate(cols, 1):
            cell = ws.cell(3, c, h); cell.font = HEAD; cell.fill = GRAY
        for i, r in enumerate(sub, start=4):
            real = r.get("unit_price_each")
            target = round(real * (1 - _r.uniform(margin_lo, margin_hi)), 4) if real else None
            ws.cell(i, 1, r.get("product_group")); ws.cell(i, 2, r.get("product_number"))
            ws.cell(i, 3, r.get("units_per_uom")); ws.cell(i, 4, r.get("total_volume_each"))
            ws.cell(i, 5, target)               # baked value — no real cost in the file
        p = out_dir / f"target_file_{_safe(sup)}.xlsx"
        wb.save(p); paths.append(p)
    return paths


def _col(n: int) -> str:
    from openpyxl.utils import get_column_letter
    return get_column_letter(n)


def _safe(s: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(s))
