"""Consolidation pipeline — ties the hybrid together.

  raw DataFrame
    → deterministic_pass + aggregate_groups (pandas, scales to 50K)   [bulk]
    → reconcile (LLM, on the small candidate-group list)             [judgment]
        · canonical names + category
        · merge near-duplicate groups (incl. no-part-# into part-# twins)
        · SUPPLY units-per-box from product knowledge where code couldn't parse
    → backfill units + recompute + re-aggregate at ROW level         [accurate]
  → final consolidated rows + stats + cost

Row-level re-aggregation (not merging group summaries) is what makes the merges
and the LLM-supplied units produce correct final numbers.
"""
import json
import math
from collections import defaultdict

import pandas as pd
from pydantic import BaseModel, Field

from app.claude.client import MODEL, _cost, client
from app.execution.consolidate_engine import aggregate_groups, deterministic_pass

CATEGORIES = ["General MRO", "Electrical MRO", "Office Supplies",
              "Material Handling", "Lab Supplies", "Packaging", "PPE", "Uncategorized"]


class ReconcileItem(BaseModel):
    group_key: str
    canonical_description: str = Field(description="Clean, normalized product name")
    category: str = Field(description=f"One of: {', '.join(CATEGORIES)}")
    merge_into: str = Field(
        description="group_key of the canonical group this should merge into. If a "
        "no-part-number group is the SAME product as a group that HAS a part number, "
        "merge the no-part group INTO the part-number group's group_key. Use this "
        "group's own group_key if it stands alone. Only merge clearly-same products."
    )
    units_per_uom: int = Field(
        description="Units in the typical purchasing pack for THIS product, from "
        "product knowledge — e.g. a box of nitrile gloves = 100, a box of these "
        "bolts = 50. Use this to fill in when the raw data's UoM count was missing. "
        "Use 1 only if the item is genuinely sold as single units (e.g. a pallet jack)."
    )
    flag: str | None = Field(description="Null unless genuinely uncertain")


class ReconcileResult(BaseModel):
    items: list[ReconcileItem]


_RECONCILE_SYSTEM = """You reconcile pre-grouped procurement product groups.

Deterministic code grouped raw lines by PRODUCT IDENTITY (normalized
description), and collected each product's distributor part numbers as alternate
SKUs. A single group legitimately contains MANY different part numbers for the
same physical product — that is correct, NOT a reason to split. For each group:
1. canonical_description: a clean, consistent product name.
2. category: best fit from the allowed list.
3. merge_into: combine groups whose descriptions are SYNONYMS of the same product
   (e.g. "Nitrile Glove L" vs "Nitrile Gloves Large"). Set merge_into to one
   shared group_key. Stand-alone groups use their own group_key. NEVER merge
   products with different specs (different size/dimension/grade are DIFFERENT
   products, e.g. "Hex Bolt 1/2 x 2" vs "x 3").
4. units_per_uom: units in the typical purchasing pack, from product knowledge.
   Many groups are marked _unknown_uom (raw line said "box"/"case" without a
   count) — supply the real count (box of gloves = 100, case of paper = 10
   reams, pallet jack = 1, etc.). This fixes the per-each price.
5. flag: null unless genuinely uncertain. Do NOT over-flag. Most groups should be
   flag=null.

Return one item per input group_key."""


_RECONCILE_BATCH = 60   # keep each LLM call's output bounded → scales to many products


def _reconcile(groups: list[dict]) -> tuple[dict, float]:
    # Sort by normalized description so near-duplicate groups land in the same
    # batch (cross-batch merges can't happen — this keeps mergeable pairs together).
    ordered = sorted(groups, key=lambda g: g["norm_desc"])
    fields = ("group_key", "sample_description", "norm_desc", "product_number",
              "sku_count", "units_per_uom", "unit_price_each", "total_spend",
              "_unknown_uom", "_price_outlier")
    by_key: dict = {}
    cost = 0.0
    for i in range(0, len(ordered), _RECONCILE_BATCH):
        batch = [{k: g[k] for k in fields} for g in ordered[i:i + _RECONCILE_BATCH]]
        resp = client().messages.parse(
            model=MODEL, max_tokens=16000, thinking={"type": "disabled"},
            system=[{"type": "text", "text": _RECONCILE_SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user",
                       "content": "Reconcile these candidate product groups:\n\n"
                                  + json.dumps(batch, default=str)}],
            output_format=ReconcileResult,
        )
        for it in resp.parsed_output.items:
            by_key[it.group_key] = it
        cost += _cost(resp.usage)
    return by_key, cost


def _resolve(key: str, merge_map: dict) -> str:
    seen = set()
    while key in merge_map and merge_map[key] != key and key not in seen:
        seen.add(key)
        key = merge_map[key]
    return key


def consolidate(df: pd.DataFrame, catalog: dict | None = None) -> tuple[list[dict], dict, float]:
    catalog = catalog or {}
    e = deterministic_pass(df)
    part_groups = aggregate_groups(e)          # one candidate group per part number

    # ── Reconcile at PRODUCT-CLUSTER level (small): canonical name, category,
    #    units, and synonym merges. Rolled up from the part# groups so the LLM
    #    sees ~hundreds of products, not thousands of part numbers. ──
    clusters: dict[str, dict] = {}
    for g in part_groups:
        c = g["product_cluster"]
        s = clusters.get(c)
        if s is None:
            s = clusters[c] = {
                "group_key": c, "sample_description": g["sample_description"],
                "norm_desc": g["norm_desc"], "product_number": g.get("product_number"),
                "sku_count": 0, "units_per_uom": g.get("units_per_uom"),
                "unit_price_each": g.get("unit_price_each"), "total_spend": 0.0,
                "_unknown_uom": False, "_price_outlier": False,
            }
        s["sku_count"] += 1
        s["total_spend"] += g["total_spend"]
        s["_unknown_uom"] = s["_unknown_uom"] or g["_unknown_uom"]
        s["_price_outlier"] = s["_price_outlier"] or g["_price_outlier"]
    cluster_list = list(clusters.values())
    rec, cost = _reconcile(cluster_list)

    merge_map = {c["group_key"]: (rec[c["group_key"]].merge_into
                                  if c["group_key"] in rec else c["group_key"])
                 for c in cluster_list}
    final_cluster = {ck: _resolve(ck, merge_map) for ck in merge_map}
    units_from_llm = {ck: (rec[ck].units_per_uom if ck in rec else None) for ck in merge_map}

    e = e.copy()
    e["final_cluster"] = e["product_cluster"].map(final_cluster).fillna(e["product_cluster"])

    # ── Units resolution per row: catalog(part# OR product cluster) > explicit
    #    > file-pack > LLM. Fallback to cluster key lets NO-PART products be
    #    catalog-corrected too (analyst confirms by product identity). ──
    def _base(parsed, guessed, pk, cl, fc, fpack):
        catkey = pk if pk else fc
        if catkey in catalog and catalog[catkey].get("units_per_pack"):
            return catalog[catkey]["units_per_pack"]
        if not guessed:
            return parsed if pd.notna(parsed) else 1
        if pd.notna(fpack):
            return fpack
        return units_from_llm.get(cl) or 1

    e["units_final"] = [_base(u, g, pk, cl, fc, fp) for u, g, pk, cl, fc, fp in
                        zip(e["units_per_uom"], e["uom_guessed"], e["part_key"],
                            e["product_cluster"], e["final_cluster"], e["file_pack"])]
    e["price_each"] = e["unit_price_num"] / e["units_final"]

    med = e[~e["uom_guessed"]].groupby("final_cluster")["price_each"].median()
    catalog_hits = 0

    def _refine(row):
        nonlocal catalog_hits
        if not row["uom_guessed"]:
            return row["units_final"]
        catkey = row["part_key"] if row["part_key"] else row["final_cluster"]
        m, price = med.get(row["final_cluster"]), row["unit_price_num"]
        entry = catalog.get(catkey)
        pack = None
        if entry and entry.get("units_per_pack"):
            pack = entry["units_per_pack"]
            catalog_hits += 1
        elif pd.notna(row["file_pack"]):
            pack = int(row["file_pack"])
        if pack and pd.notna(m) and pd.notna(price) and price > 0:
            return min((1, int(pack)), key=lambda u: abs(price / u - m))
        return row["units_final"]

    e["units_final"] = e.apply(_refine, axis=1)
    e["price_each"] = e["unit_price_num"] / e["units_final"]
    e["volume_each"] = e["qty_num"] * e["units_final"]
    e["spend"] = e["unit_price_num"] * e["qty_num"]

    # ── Re-key output grain: part# rows stay separate (distinct distributor SKUs),
    #    but NO-PART# lines of the same product merge into ONE row (grouped by the
    #    LLM's canonical name). Prevents 6 identical "Pipette Tip (–)" fragments. ──
    def _canon(fc):
        it2 = rec.get(fc)
        return it2.canonical_description if it2 else str(fc)
    e["canon_name"] = e["final_cluster"].map(_canon)
    e["group_key"] = e["part_key"].where(
        e["part_key"].astype(str) != "",
        "name::" + e["canon_name"].astype(str).str.lower().str.strip())

    # ── Output grain = DISTRIBUTOR PART NUMBER (or merged no-part# product). One
    #    row per part#, tagged with its product group (so same-product part#s
    #    benchmark together, without losing per-part# price/volume/spend). ──
    rows = []
    for gk, g in e.groupby("group_key"):
        cl = g["final_cluster"].mode().iloc[0]
        it = rec.get(cl) or next((rec[c] for c in g["product_cluster"].unique() if c in rec), None)
        pk_nonempty = g["part_key"][g["part_key"] != ""]
        part = pk_nonempty.mode().iloc[0] if not pk_nonempty.empty else None
        catkey = part if part else cl                    # cluster key when no part#
        cat_entry = catalog.get(catkey)
        flags = set()

        pe = g["price_each"].dropna()
        headline = last_price = last_date = None
        if len(pe):
            med_p = float(pe.median())
            close = g[(g["price_each"] >= med_p * 0.5) & (g["price_each"] <= med_p * 1.5)]
            outlier_frac = 1 - len(close) / len(g)
            ld = close.sort_values("date_p").dropna(subset=["date_p", "price_each"]).tail(1)
            headline = round(med_p, 4)
            last_price = round(float(ld["price_each"].iloc[0]), 4) if len(ld) else headline
            last_date = ld["date_p"].iloc[0].strftime("%Y-%m-%d") if len(ld) else None
            if outlier_frac > 0.15 and not cat_entry:
                flags.add(f"Pack size unclear — {outlier_frac:.0%} of this product's lines "
                          f"give a different unit price (some priced per-pack, some per-each). "
                          f"Set the correct units per pack to fix.")

        # For flagged products: the conflicting price-bases (so the analyst can
        # SEE the disagreement — distinct UoM × unit-price combos + line counts).
        conflict = None
        if flags:
            b = g.copy()
            b["_uom"] = (b["uom"] if "uom" in b.columns else "").fillna("").replace("", "(blank)")
            b["_up"] = b["unit_price_num"].round(2)
            agg = (b.groupby(["_uom", "_up"])
                     .agg(lines=("_up", "size"), qty=("qty_num", "sum"))
                     .reset_index().sort_values("lines", ascending=False).head(12))
            conflict = [{"uom": r["_uom"], "unit_price": float(r["_up"]),
                         "lines": int(r["lines"]),
                         "qty": int(r["qty"]) if pd.notna(r["qty"]) else 0}
                        for _, r in agg.iterrows()]

        product_group = ((cat_entry and cat_entry.get("canonical_name"))
                         or (it.canonical_description if it else g["description"].iloc[0]))
        rows.append({
            "product_group": product_group,                 # same-product roll-up key
            "product_cluster": cl,                            # stable key for no-part# corrections
            "conflict_lines": conflict,                       # price-basis detail for flagged
            "product_number": part,                          # the distributor part#
            "product_description": g["description"].iloc[0],  # this part#'s raw description
            "category": (cat_entry and cat_entry.get("category"))
                        or (it.category if it else "Uncategorized"),
            "unit_of_measure": "EACH",
            "units_per_uom": int(g["units_final"].mode().iloc[0]),
            "unit_price_each": headline,
            "total_volume_each": round(float(g["volume_each"].sum(skipna=True))),
            "total_spend": round(float(g["spend"].sum(skipna=True)), 2),
            "last_price_paid": last_price,
            "last_price_paid_date": last_date,
            "source_lines": int(len(g)),
            "flag": "; ".join(sorted(flags)) or None,
        })

    def _clean(v):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return None
        return v
    rows = [{k: _clean(v) for k, v in r.items()} for r in rows]
    rows.sort(key=lambda r: -(r["total_spend"] or 0))

    distinct_products = len({r["product_group"] for r in rows})
    stats = {
        "raw_lines": len(df), "part_lines": len(rows),
        "distinct_products": distinct_products,
        "candidate_groups": len(part_groups), "final_products": len(rows),
        "flagged": sum(1 for r in rows if r["flag"]),
        "catalog_lines_resolved": catalog_hits, "cost_usd": round(cost, 4),
    }
    return rows, stats, cost
