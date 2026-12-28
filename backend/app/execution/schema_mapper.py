"""Schema-mapper — make any member-company file format parseable.

Each member sends a different column layout (Item Desc / Net Price / Annual
Usage / Mfr Part #, ...). An LLM maps their columns to our canonical fields once
per format; the mapping is cached by header signature and reused for free. The
consolidation engine then runs on the canonical columns, unchanged.

Canonical fields: description, part_number, uom, unit_price, quantity, date.
"""
import hashlib
import json
from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field

from app.claude.client import MODEL, _cost, client

CANONICAL = ["description", "part_number", "uom", "unit_price", "quantity",
             "date", "units_in_pack"]


class FieldMap(BaseModel):
    canonical_field: Literal["description", "part_number", "uom",
                             "unit_price", "quantity", "date", "units_in_pack"]
    source_column: str | None = Field(
        description="The matching column from the source file, exactly as written, "
        "or null if the file has no such column"
    )


class SchemaMapping(BaseModel):
    fields: list[FieldMap]
    notes: str = Field(description="Brief note on ambiguities or missing required fields")


_SYSTEM = """You map a customer's procurement spreadsheet columns to our canonical fields.

You get the source file's column headers and a few sample rows. For EACH canonical
field, choose the source column that best matches (exact header text), or null if
the file has no such column.

Canonical fields:
- description : product/item description ("Item Desc", "Material Description", "Product")
- part_number : manufacturer/supplier part #, SKU, MPN, catalog # ("Mfr Part #", "SKU")
- uom         : unit of measure / pack ("U/M", "UOM", "Pack", "Unit")
- unit_price  : price per unit / cost ("Net Price", "Unit Cost", "Cost", "Price")
- quantity    : volume / annual usage / qty purchased ("Annual Usage", "Qty", "Volume")
- date        : transaction / PO / invoice date ("Last PO Date", "Txn Date")
- units_in_pack: explicit units-per-pack / pack size / conversion factor, IF the
  file provides one ("UOM Quantity", "Units in Pack", "Pack Qty", "Conversion
  Factor", "QTY/UOM", "Pack Size"). OPTIONAL — set null if the file has no such
  column. Do NOT confuse with quantity (number ordered) or uom (the unit label).

Use the sample VALUES to disambiguate (e.g. a column of $ amounts is unit_price, a
column of dates is date, a small-integer pack column like 1/12/100 is
units_in_pack). description, unit_price, quantity are required; part_number, uom,
date, units_in_pack are optional — set null if absent."""


def header_signature(df: pd.DataFrame) -> str:
    cols = sorted(str(c).strip().lower() for c in df.columns)
    return hashlib.md5("|".join(cols).encode()).hexdigest()[:16]


def map_columns_llm(df: pd.DataFrame) -> tuple[dict, float]:
    sample = df.head(5).to_dict(orient="records")
    payload = {"headers": [str(c) for c in df.columns], "sample_rows": sample}
    resp = client().messages.parse(
        model=MODEL, max_tokens=4000, thinking={"type": "disabled"},
        system=[{"type": "text", "text": _SYSTEM}],
        messages=[{"role": "user",
                   "content": "Map these columns to canonical fields:\n\n"
                              + json.dumps(payload, default=str)}],
        output_format=SchemaMapping,
    )
    mapping = {f.canonical_field: f.source_column
               for f in resp.parsed_output.fields if f.source_column}
    return mapping, _cost(resp.usage)


def apply_mapping(df: pd.DataFrame, mapping: dict) -> pd.DataFrame:
    """Rename source columns → canonical. mapping = {canonical: source_column}."""
    inverse = {src: canon for canon, src in mapping.items() if src in df.columns}
    return df.rename(columns=inverse)


async def get_schema_map(conn, company_id, sig) -> dict | None:
    row = await conn.fetchval(
        "SELECT mapping FROM schema_map WHERE company_id = $1 AND header_signature = $2",
        company_id, sig)
    return row if row else None


async def save_schema_map(conn, company_id, sig, mapping, member_label=None) -> None:
    await conn.execute(
        """INSERT INTO schema_map (company_id, header_signature, member_label, mapping)
           VALUES ($1, $2, $3, $4)
           ON CONFLICT (company_id, header_signature) DO UPDATE SET mapping = EXCLUDED.mapping""",
        company_id, sig, member_label, mapping)


async def map_dataframe(conn, company_id, df: pd.DataFrame) -> tuple[pd.DataFrame, dict, float, bool]:
    """Return (canonical_df, mapping, cost, from_cache). Learns + caches per format."""
    sig = header_signature(df)
    cached = await get_schema_map(conn, company_id, sig)
    if cached:
        return apply_mapping(df, cached), cached, 0.0, True
    mapping, cost = map_columns_llm(df)
    await save_schema_map(conn, company_id, sig, mapping)
    return apply_mapping(df, mapping), mapping, cost, False
