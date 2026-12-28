"""Output schema for the procurement-file execution agent.

This is the analyst's manual work, done by the agent: clean each raw line,
extract/normalize the unit of measure (the trickiest manual step — often a web
lookup), compute spend, categorize, and flag anything that needs a human eye.
"""
from typing import Literal

from pydantic import BaseModel, Field


class CleanedRow(BaseModel):
    raw_description: str = Field(description="The original messy input description")
    product_name: str = Field(description="Cleaned, normalized product name")
    uom: str = Field(description="Unit of measure, normalized (EA, CS, BX, PK, GAL, ...)")
    uom_source: Literal["provided", "from_description", "inferred"] = Field(
        description="Where the UoM came from — provided in data, parsed from the "
        "description, or inferred from product knowledge"
    )
    unit_price: float = Field(description="Cleaned numeric unit price")
    volume: float = Field(description="Cleaned numeric annual volume/quantity")
    annual_spend: float = Field(description="unit_price * volume")
    category: str = Field(
        description="One of: General MRO, Electrical MRO, Office Supplies, "
        "Material Handling, Lab Supplies, Packaging"
    )
    flag: str | None = Field(
        description="Null if clean; else a short reason it needs human review "
        "(e.g. 'UoM inferred — verify', 'price outlier', 'ambiguous product')"
    )


class CleanResult(BaseModel):
    rows: list[CleanedRow]
    rows_flagged: int = Field(description="How many rows carry a flag")
    summary: str = Field(description="2-3 sentence summary of what was done + key issues")


# ── Consolidation (the hard real case: thousands of messy lines → <500 products)
class ConsolidatedRow(BaseModel):
    product_description: str = Field(description="Normalized canonical product name")
    product_number: str | None = Field(description="Provided part number, if any")
    embedded_product_number: str | None = Field(
        description="Part number extracted from the description (e.g. 'PN:NG-S100'), "
        "captured separately. Null if none."
    )
    unit_of_measure: str = Field(description="Normalized base UoM — always 'EACH' after normalization")
    units_per_uom: int = Field(
        description="Units per the original purchasing UoM (e.g. box of 100 -> 100; "
        "each -> 1). For reference/audit."
    )
    unit_price_each: float = Field(
        description="Normalized price per SINGLE unit. A $200 box of 100 -> 2.00."
    )
    total_volume_each: float = Field(
        description="Total quantity summed across all grouped lines, in each-equivalents "
        "(box qty * units_per_uom)."
    )
    total_spend: float = Field(description="Sum of spend across all grouped raw lines")
    last_price_paid: float = Field(
        description="Per-each price from the most RECENT-dated grouped line"
    )
    last_price_paid_date: str = Field(description="Date of that most-recent line (YYYY-MM-DD)")
    category: str
    source_lines: int = Field(description="How many raw lines were consolidated into this row")
    flag: str | None = Field(description="Null if confident; else why a human must verify")


class ConsolidationResult(BaseModel):
    rows: list[ConsolidatedRow]
    rows_flagged: int
    summary: str = Field(description="What was done + how many raw lines collapsed to how many products + key risks")


# ── Supplier outreach (the agent's email to go with the target-price file) ──
class OutreachDraft(BaseModel):
    subject: str = Field(description="Email subject line")
    body: str = Field(
        description="Plain-text email body. Professional, concise, references the "
        "attached target-price file by name, states the number of products/categories "
        "and total spend, asks for a quote at or below target by a reasonable date. "
        "No invented facts beyond what's given — no rep name, no made-up dates beyond "
        "a generic reasonable turnaround."
    )
