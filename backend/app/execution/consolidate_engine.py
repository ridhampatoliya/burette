"""Hybrid consolidation engine — scales to tens of thousands of lines.

CODE (pandas) does the bulk deterministically: normalize, parse UoM, group by
part#/normalized-description, convert to per-each, aggregate. This collapses
50K rows -> a few hundred candidate groups with zero LLM cost.

LLM then reconciles the SMALL residue: assign clean canonical names + category,
merge near-duplicate groups the code couldn't (e.g. 'Glove S' vs 'Gloves Small'
with no part number), and flag only genuinely uncertain rows.

This is the architecture discovery/execution both need: code for bulk, LLM for
judgment. Pure-LLM-per-row neither scales nor is cost-sane.
"""
import re

import pandas as pd

# ── Deterministic helpers ────────────────────────────────────────────────────
_EMBEDDED_PN = re.compile(r"\bPN[:#]\s*([A-Z0-9\-]+)", re.I)
_PACK_NOISE = re.compile(
    r"(\bPN[:#]\s*[A-Z0-9\-]+|\d+\s*/\s*\w+|\bcase\s*/?\s*\d+|\brack\s*/?\s*\d+|"
    r"\bpk\s*/?\s*\d+|\bpack\s*/?\s*\d+|\bbundle\s*/?\s*\d+|\d+\s*-?\s*ream\w*|"
    r"\d+\s*(?:ct|count|units?)\b|\d+\s*gal\w*|\bdozen\b|\bdz\b|\bsize\b|\bsz\b|"
    r"\b\d+/bx\b|\bbox\b|\bbx\b|\bcs\b|\bea\b|\beach\b)",
    re.I,
)
_NONALNUM = re.compile(r"[^a-z0-9 ]")
_WS = re.compile(r"\s+")


def normalize_desc(desc: str) -> str:
    s = desc.lower()
    s = _PACK_NOISE.sub(" ", s)
    s = _NONALNUM.sub(" ", s)
    return _WS.sub(" ", s).strip()


def extract_embedded_part(desc: str) -> str | None:
    m = _EMBEDDED_PN.search(desc)
    return m.group(1).upper() if m else None


def _clean_pack(v) -> float:
    """Parse a units-in-pack value: '1 EA'->1, '100'->100, '0'/''/'N/A'->NaN."""
    m = re.search(r"\d+", str(v))
    n = int(m.group()) if m else 0
    return float(n) if n > 0 else float("nan")


def parse_units_per_uom(uom: str, desc: str) -> tuple[int | None, bool]:
    """Return (units_per_uom, guessed). units=None means unknown -> flag."""
    u = (uom or "").strip().lower()
    d = (desc or "").lower()
    each = {"", "ea", "each"}
    box_like = {"box", "bx", "case", "cs", "bundle", "pk", "pack", "dz", "dozen"}

    # Explicit counts in the description win, regardless of uom token.
    for pat in (r"(\d+)\s*/\s*(?:bx|box|cs|case|pk|pack)",
                r"(?:case|pack|pk|rack|bundle)\s*/?\s*(\d+)",
                r"(\d+)\s*-?\s*ream", r"(\d+)\s*gal\w*",
                r"(\d+)\s*(?:ct|count|units?)\b"):
        m = re.search(pat, d)
        if m:
            return int(m.group(1)), False
    if re.search(r"\b(dozen|dz)\b", d):
        return 12, False

    if u in each:
        return 1, False
    if u in box_like:
        if u in ("dz", "dozen"):
            return 12, False
        return None, True   # box/case with no parseable count -> needs review
    return 1, True          # unknown uom token -> assume each, mark guessed


def deterministic_pass(df: pd.DataFrame) -> pd.DataFrame:
    """Per-row normalization + grouping key. Returns the enriched row frame."""
    df = df.copy()
    df["unit_price_num"] = pd.to_numeric(df.get("unit_price", ""), errors="coerce")
    df["qty_num"] = pd.to_numeric(df.get("quantity", df.get("qty", "")), errors="coerce")
    df["date_p"] = pd.to_datetime(df.get("date", ""), errors="coerce")

    df["norm_desc"] = df["description"].map(normalize_desc)
    df["embedded_pn"] = df["description"].map(extract_embedded_part)

    # File-provided pack size (concept: units_in_pack), if the file has it. Clean
    # messy values ("1 EA"->1, "0"/blank/"N/A"->missing). Absent column → all NaN
    # → engine falls back to inference (graceful, non-regressive).
    if "units_in_pack" in df.columns:
        df["file_pack"] = df["units_in_pack"].map(_clean_pack)
    else:
        df["file_pack"] = float("nan")
    parsed = df.apply(lambda r: parse_units_per_uom(r.get("uom", ""), r["description"]), axis=1)
    df["units_per_uom"] = [p[0] for p in parsed]
    df["uom_guessed"] = [p[1] for p in parsed]

    # PRODUCT IDENTITY cluster — used to GROUP same-product part numbers together
    # (a column, for benchmarking), NOT to collapse rows. Specs stay in norm_desc
    # so "Hex Bolt 1/2 x 2" and "x 3" are different products.
    df["product_cluster"] = "id::" + df["norm_desc"]

    # OUTPUT/aggregation grain = DISTRIBUTOR PART NUMBER. Each distinct part# keeps
    # its own price/volume/spend — required downstream: part# is how cost-savings
    # data is pulled/matched later. Fall back to the cluster only when a line has
    # no part number at all.
    pk = df.get("part_number", pd.Series([""] * len(df))).astype(str).str.strip().str.upper()
    pk = pk.where(pk != "", df["embedded_pn"].fillna("").astype(str).str.upper())
    df["part_key"] = pk
    df["group_key"] = pk.where(pk != "", df["product_cluster"])

    # Per-each conversion (each-equivalent). Unknown units -> NaN (flagged later).
    upu = df["units_per_uom"]
    df["price_each"] = df["unit_price_num"] / upu
    df["volume_each"] = df["qty_num"] * upu
    df["spend"] = df["unit_price_num"] * df["qty_num"]
    return df


def aggregate_groups(df: pd.DataFrame) -> list[dict]:
    """Collapse enriched rows into candidate consolidated groups."""
    groups = []
    for key, g in df.groupby("group_key", dropna=False):
        g_sorted = g.sort_values("date_p")
        last = g_sorted.dropna(subset=["date_p"]).tail(1)
        pe = g["price_each"].dropna()
        unknown = bool(g["units_per_uom"].isna().any())
        outlier = bool(len(pe) > 1 and pe.max() > pe.min() * 3)  # 3x spread
        pk_series = g["part_key"].astype(str)
        nonempty = pk_series[pk_series != ""]
        part = nonempty.mode().iloc[0] if not nonempty.empty else None   # this group's part#
        groups.append({
            "group_key": str(key),
            "product_cluster": g["product_cluster"].mode().iloc[0],
            "sample_description": g["description"].iloc[0],
            "norm_desc": g["norm_desc"].iloc[0],
            "product_number": part,
            "sku_count": 1,
            "embedded_product_number": next((e for e in g["embedded_pn"] if e), None),
            "units_per_uom": int(g["units_per_uom"].dropna().mode().iloc[0])
                             if not g["units_per_uom"].dropna().empty else None,
            "unit_price_each": round(float(pe.iloc[-1]), 4) if len(pe) else None,
            "total_volume_each": float(g["volume_each"].sum(skipna=True)),
            "total_spend": round(float(g["spend"].sum(skipna=True)), 2),
            "last_price_paid": round(float(last["price_each"].iloc[0]), 4)
                               if len(last) and pd.notna(last["price_each"].iloc[0]) else None,
            "last_price_paid_date": last["date_p"].iloc[0].strftime("%Y-%m-%d")
                                    if len(last) else None,
            "source_lines": int(len(g)),
            "_unknown_uom": unknown,
            "_price_outlier": outlier,
        })
    return groups
