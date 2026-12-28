"""Example Excel files for the GPO workflow (v3): REAL FORMULAS embedded (analysts audit every number) + Excel
Tables (filter/sort) + a live SUMIFS summary (recalculates like a pivot).

3 phases, one file per phase:
  PRE-PROCESSING (one file, many tabs): raw → cleaned/categorized (formula helper
    cols + route-to-supplier) → per-supplier split tabs.  Separate TARGET FILE
    (real price stripped, =cost*(1-margin)).
  SUPPLIER PROCESSING: external.
  POST-PROCESSING: savings comparison (left/middle/right layout, K/L/M
    are FORMULAS) → Item Details / Potential Outliers / Excluded / Out of Scope →
    live SUMIFS savings summary.

Routing decision is catalog-driven (supplier_catalog sheet → category→supplier).
Outlier flag default = >60% either direction (real rule is distribution-relative).

Run:  python -m scripts.gen_demo_files
"""
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

OUT = Path(__file__).resolve().parents[2] / "demo_files"
OUT.mkdir(exist_ok=True)
random.seed(7)
OUTLIER = 0.60  # flag savings magnitude > 60% (relative rule lives in the real automation)

# category → supplier routing catalog (demo version of the real routing asset)
SUPPLIER_CATALOG = [
    ("Safety/PPE",  "Fastenal"), ("Fasteners", "Fastenal"), ("General MRO", "Fastenal"),
    ("Lab", "Fastenal"), ("Electrical", "Rexel"), ("Packaging", "Uline"),
]
CAT2SUP = dict(SUPPLIER_CATALOG)

# desc, internal_cat, supplier_cat, cust_part, uom, units_pack, price_per_uom, volume_uom
PRODUCTS = [
    ("Nitrile Gloves, Large",       "Safety/PPE",  "Hand Protection",     "NG-L-100",  "BX", 100, 5.00, 12_000),
    ("Safety Glasses, Clear",       "Safety/PPE",  "Eye Protection",      "SG-CL",     "EA", 1,   3.20, 8_000),
    ("Hard Hat, Type I, White",     "Safety/PPE",  "Head Protection",     "HH-W",      "EA", 1,  26.00, 1_500),
    ("Hex Bolt 1/2-13 x 2in, Zinc", "Fasteners",   "Fasteners - Bolts",   "HB-1220",   "BX", 50, 22.50, 2_400),
    ("Cutting Fluid, 5 Gallon",     "General MRO", "Lubricants & Fluids", "CF-5G",     "GAL",1,  17.80, 3_000),
    ("Pipette Tips 1000uL",         "Lab",         "Lab Consumables",     "PT-1000",   "PK", 96, 30.72, 417),
    ("Industrial Degreaser, 5 Gal", "General MRO", "Cleaning Chemicals",  "DG-5G",     "GAL",1,  13.16, 4_000),
    ("LED Tube T8 4ft 40W",         "Electrical",  "Lighting",            "LED-T8",    "CS", 25, 168.75, 240),
    ("Circuit Breaker 20A 1-Pole",  "Electrical",  "Circuit Protection",  "CB-20A",    "EA", 1,   8.90, 3_500),
    ("Stretch Wrap 18in x 1500ft",  "Packaging",   "Stretch/Shrink Film", "SW-18",     "CS", 4,  89.60, 1_250),
    ("Corrugated Box 12x12x12",     "Packaging",   "Corrugated",          "CB-121212", "BD", 25, 22.00, 2_400),
]

HEAD = Font(bold=True, color="1F2A44")          # dark text — readable on light fills
HFILL = PatternFill("solid", fgColor="D9D9D9")  # light gray default header
YEL = PatternFill("solid", fgColor="FFE599")   # we provide
GRN = PatternFill("solid", fgColor="C6E0B4")   # supplier provides
MID = PatternFill("solid", fgColor="BDD7EE")   # formulas


def _table(ws, ref, name):
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True,
                                      showColumnStripes=False)
    ws.add_table(t)


def _headerrow(ws, headers, row=1, fills=None):
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=c, value=h)
        cell.font = HEAD
        cell.fill = (fills[c - 1] if fills else HFILL)


# ── 01 PRE-PROCESSING (formulas in helper cols) ──────────────────────────────
def f01_preprocessing():
    wb = Workbook()

    # Raw tab (static messy sample)
    raw = wb.active; raw.title = "Raw (as received)"
    _headerrow(raw, ["Description", "Part Number", "UoM", "Unit Price", "Qty", "Date"])
    r = 2
    for desc, icat, scat, part, uom, up, price, vol in PRODUCTS:
        for _ in range(random.randint(2, 4)):
            raw.append([random.choice([desc, desc.lower(), desc.replace(",", "")]),
                        part if random.random() > .3 else "",
                        random.choice([uom, uom.lower()]),
                        round(price * random.uniform(.97, 1.05), 2),
                        random.randint(50, max(60, vol // 3)),
                        f"2026-0{random.randint(1,6)}-{random.randint(10,28)}"])
            r += 1
    _table(raw, f"A1:F{r-1}", "RawTbl")

    # Cleaned & Categorized — FORMULA helper cols + route (catalog-driven)
    cc = wb.create_sheet("Cleaned & Categorized")
    heads = ["Product Description", "Part Number", "Internal Category", "UoM",
             "Units/Pack", "Unit Cost (per UoM)", "Volume (UoM)", "Total Spend",
             "Unit Cost (each)", "Volume (each)", "Route to Supplier"]
    _headerrow(cc, heads)
    for i, (desc, icat, scat, part, uom, up, price, vol) in enumerate(PRODUCTS, start=2):
        cc.cell(i, 1, desc); cc.cell(i, 2, part); cc.cell(i, 3, icat); cc.cell(i, 4, uom)
        cc.cell(i, 5, up); cc.cell(i, 6, price); cc.cell(i, 7, vol)
        cc.cell(i, 8, f"=F{i}*G{i}")              # Total Spend = unit cost × volume
        cc.cell(i, 9, f"=F{i}/E{i}")              # Unit Cost each = per-UoM / units-pack
        cc.cell(i, 10, f"=G{i}*E{i}")             # Volume each = volume × units-pack
        # route via catalog lookup against the supplier_catalog sheet
        cc.cell(i, 11, f'=VLOOKUP(C{i},supplier_catalog!A:B,2,FALSE)')
    n = len(PRODUCTS) + 1
    _table(cc, f"A1:K{n}", "CleanTbl")

    # supplier routing catalog sheet (the demo catalog)
    sc = wb.create_sheet("supplier_catalog")
    _headerrow(sc, ["Internal Category", "Route to Supplier"])
    for cat, sup in SUPPLIER_CATALOG:
        sc.append([cat, sup])
    _table(sc, f"A1:B{len(SUPPLIER_CATALOG)+1}", "SupCatalog")

    wb.save(OUT / "01_preprocessing_file.xlsx")


# ── 02 TARGET FILE (formula: target = cost*(1-margin)) ───────────────────────
def f02_target_file():
    wb = Workbook(); ws = wb.active; ws.title = "Target File (Fastenal)"
    ws["A1"] = "Target margin"; ws["A1"].font = Font(bold=True)
    ws["B1"] = 0.035; ws["B1"].number_format = "0.0%"  # named-ish margin cell
    ws["C1"] = "← target = unit cost × (1 − margin). Member's real price NOT shown."
    _headerrow(ws, ["Product Description", "Part Number", "UoM", "Units/Pack",
                    "Volume", "Catalog Unit Cost", "Target Unit Cost (beat this)"], row=3)
    fas = [p for p in PRODUCTS if CAT2SUP[p[1]] == "Fastenal"]
    for i, (desc, icat, scat, part, uom, up, price, vol) in enumerate(fas, start=4):
        ws.cell(i, 1, desc); ws.cell(i, 2, part); ws.cell(i, 3, uom); ws.cell(i, 4, up)
        ws.cell(i, 5, vol); ws.cell(i, 6, price)
        ws.cell(i, 7, f"=ROUND(F{i}*(1-$B$1),4)")   # formula, references margin cell
    wb.save(OUT / "02_target_file_Fastenal.xlsx")


# Analyst comparison layout (left/middle/right). Supplier-side filled for quoted lines.
# desc,part,scat,uom,up,c_cost,c_vol, s_part,s_desc,s_cost_each,s_vol_each,s_uom, remark
COMPARE = [
    ("Nitrile Gloves, Large","NG-L-100","Hand Protection","BX",100,5.00,12000,
     "FAS-NG-L","Nitrile Exam Glove LG",0.043,1_200_000,"EA",""),
    ("Safety Glasses, Clear","SG-CL","Eye Protection","EA",1,3.20,8000,
     "FAS-SG-22","Anti-Fog Safety Spec",2.95,8000,"EA",""),
    ("Hex Bolt 1/2-13 x 2in","HB-1220","Fasteners - Bolts","BX",50,22.50,2400,
     "FAS-HB-12","Hex Cap Screw 1/2x2",0.38,120_000,"EA",""),
    ("Hard Hat, Type I, White","HH-W","Head Protection","EA",1,26.00,1500,
     "FAS-HH-W","Type I Hard Hat Wht",27.50,1500,"EA","Potential outlier"),
    ("Cutting Fluid, 5 Gallon","CF-5G","Lubricants & Fluids","GAL",1,17.80,3000,
     "FAS-CF-CS4","Cutting Fluid case/4",16.00,750,"CASE",""),  # vol NOT normalized → trap
    ("Pipette Tips 1000uL","PT-1000","Lab Consumables","PK",96,30.72,417,
     "","",None,None,"","Excluded - not in catalog"),
    ("Industrial Degreaser 5G","DG-5G","Cleaning Chemicals","GAL",1,13.16,4000,
     "","",None,None,"","Out of scope - source via 3rd party"),
]
CMP_HEAD = ["Product Desc", "Product Number", "Category", "UOM", "UOM Quantity",
            "Unit Cost", "Volume", "Total Spend",                       # A-H (left)
            "Savings Dollar", "Savings %", "Savings Category",          # I-K (formulas)
            "Sup Total Spend", "Sup Unit Cost", "Sup Volume", "Sup UOM",
            "Supplier Part #", "Supplier Desc", "Supplier Category",
            "Remark (outlier/excluded/scope)"]                          # L-S (supplier)
# columns: A1 B2 C3 D4 E5 F6 G7 H8 | I9 J10 K11 | L12 M13 N14 O15 | P16 Q17 R18 | S19


def _write_cmp(ws, rows):
    fills = ([YEL]*8) + ([MID]*3) + ([GRN]*8)
    _headerrow(ws, CMP_HEAD, fills=fills)
    for i, p in enumerate(rows, start=2):
        (desc, part, scat, uom, up, c_cost, c_vol, s_part, s_desc,
         s_cost_each, s_vol_each, s_uom, remark) = p
        ws.cell(i, 1, desc); ws.cell(i, 2, part); ws.cell(i, 3, scat); ws.cell(i, 4, uom)
        ws.cell(i, 5, up); ws.cell(i, 6, c_cost); ws.cell(i, 7, c_vol)
        ws.cell(i, 8, f"=F{i}*G{i}")                    # H total spend (formula)
        if s_cost_each is not None:                      # quoted line
            ws.cell(i, 13, s_cost_each); ws.cell(i, 14, s_vol_each); ws.cell(i, 15, s_uom)
            ws.cell(i, 12, f"=M{i}*N{i}")               # L sup total spend = cost×vol
            ws.cell(i, 9, f"=H{i}-L{i}")                # I savings $ = cust - sup
            ws.cell(i, 10, f"=IF(H{i}=0,0,I{i}/H{i})")  # J savings %
            ws.cell(i, 10).number_format = "0.0%"
            ws.cell(i, 11, f'=IF(J{i}<0,"Negative",IF(J{i}>0.3,">30%","0-30%"))')
        ws.cell(i, 16, s_part); ws.cell(i, 17, s_desc); ws.cell(i, 18, scat)
        ws.cell(i, 19, remark)
    last = len(rows) + 1
    return last


def f03_savings_comparison():
    wb = Workbook()
    item, outl, excl, oos = [], [], [], []
    for p in COMPARE:
        rk = (p[12] or "").lower()
        s_cost = p[9]
        pct = None
        if s_cost is not None:
            c_spend = p[5] * p[6]; s_spend = s_cost * p[10]
            pct = (c_spend - s_spend) / c_spend if c_spend else 0
        if "excluded" in rk:
            excl.append(p)
        elif "out of scope" in rk:
            oos.append(p)
        elif "outlier" in rk or (pct is not None and abs(pct) > OUTLIER):
            outl.append(p if "outlier" in rk else (*p[:12], "Potential outlier"))
        else:
            item.append(p)

    for title, rows, nm in [("Item Details", item, "ItemDetails"),
                            ("Potential Outliers", outl, "Outliers"),
                            ("Excluded", excl, "Excluded"),
                            ("Out of Scope", oos, "OutOfScope")]:
        ws = wb.create_sheet(title)
        last = _write_cmp(ws, rows) if rows else (_headerrow(ws, CMP_HEAD,
              fills=([YEL]*8)+([MID]*3)+([GRN]*8)) or 1)
        if rows:
            _table(ws, f"A1:S{last}", nm)
    wb.remove(wb["Sheet"])
    wb.save(OUT / "03_savings_comparison.xlsx")


# ── 04 SUMMARY (live SUMIFS over Item Details) ───────────────────────────────
def f04_summary():
    wb = Workbook(); ws = wb.active; ws.title = "Summary"
    src = "'Item Details'"   # references 03 sheet name pattern (same-workbook copy)
    # NOTE: to keep it self-contained + live, we copy Item Details into a hidden
    # data sheet here and SUMIFS over it.
    data = wb.create_sheet("Benchmarked Data")
    # benchmarked = quoted, no remark, AND not an outlier (>60%) — matches Item Details
    item = []
    for p in COMPARE:
        if (p[12] or "") != "" or p[9] is None:
            continue
        c_spend = p[5] * p[6]; pct = (c_spend - p[9] * p[10]) / c_spend if c_spend else 0
        if abs(pct) <= OUTLIER:
            item.append(p)
    _write_cmp(data, item)
    last = len(item) + 1

    cats = sorted({p[2] for p in item})
    ws["A1"] = "SAVINGS SUMMARY (live formulas over hidden 'data' sheet)"; ws["A1"].font = Font(bold=True)
    _headerrow(ws, ["Supplier Category", "Spend Benchmarked", "Savings $", "Savings %"], row=3)
    rr = 4
    for cat in cats:
        ws.cell(rr, 1, cat)
        ws.cell(rr, 2, f"=SUMIF('Benchmarked Data'!C2:C{last},A{rr},'Benchmarked Data'!H2:H{last})")
        ws.cell(rr, 3, f"=SUMIF('Benchmarked Data'!C2:C{last},A{rr},'Benchmarked Data'!I2:I{last})")
        ws.cell(rr, 4, f'=IF(B{rr}=0,0,C{rr}/B{rr})'); ws.cell(rr, 4).number_format = "0.0%"
        rr += 1
    ws.cell(rr, 1, "TOTAL").font = Font(bold=True)
    ws.cell(rr, 2, f"=SUM(B4:B{rr-1})"); ws.cell(rr, 3, f"=SUM(C4:C{rr-1})")
    ws.cell(rr, 4, f"=IF(B{rr}=0,0,C{rr}/B{rr})"); ws.cell(rr, 4).number_format = "0.0%"
    wb.save(OUT / "04_savings_summary.xlsx")


def readme():
    (OUT / "00_READ_ME.txt").write_text(
"""BURETTE — GPO WORKFLOW EXAMPLE FILES (v3 — real formulas + Excel Tables)

Numbers are REAL EXCEL FORMULAS (click any computed
cell to audit the math), data sheets are Excel Tables (filter/sort), and the
summary uses live SUMIFS (recalculates like a pivot). For a true draggable
PivotTable, the data is pivot-ready — Insert > PivotTable in one click.

3 phases, one file per phase:

01_preprocessing_file.xlsx  (one file, many tabs)
  Raw (as received) → Cleaned & Categorized (FORMULAS: Total Spend =F*G,
  Unit Cost each =F/E, Volume each =G*E; Route to Supplier = VLOOKUP into the
  supplier_catalog sheet) → To Fastenal/Rexel/Uline. The supplier_catalog tab is
  the routing catalog (category → supplier) — a demo of the real asset.
  → 02_target_file_Fastenal.xlsx : real price stripped, Target =ROUND(cost*(1-margin)).

03_savings_comparison.xlsx  (K/L/M are formulas)
  LEFT yellow = we provide · MIDDLE blue = formulas (Savings $ =H-L, % =I/H,
  Category nested IF) · RIGHT green = supplier fills. Tabs: Item Details /
  Potential Outliers / Excluded / Out of Scope. Compare at TOTAL-SPEND level
  (robust to UoM). Outlier flag = savings magnitude > 60% (default; real rule is
  relative to the file's distribution). Cutting Fluid = UoM trap (volume left in
  cases → big % → flagged).
  → 04_savings_summary.xlsx : live SUMIFS by supplier category + TOTAL.

OPEN ITEMS:
  - Out of Scope vs Excluded: keep separate, or merge (out-of-scope = a remark
    on Excluded)?
  - Outlier threshold: relative to the file's distribution; 60% default is a
    safe general flag.
  - Routing + summary categories: to be grounded in the internal catalog (built
    with the real automation).
""")


def main():
    for old in OUT.glob("0*.xlsx"):
        if not old.name.startswith("~$"):
            old.unlink()
    f01_preprocessing(); f02_target_file(); f03_savings_comparison(); f04_summary(); readme()
    print(f"Wrote v3 (formula) example files to {OUT}/")
    for p in sorted(OUT.iterdir()):
        if not p.name.startswith("~$"):
            print(f"  {p.name}")


if __name__ == "__main__":
    main()
