"""Execution agent — the analyst's manual file-cleaning, done automatically.

This is Tier 4 (execute), not Tier 1 (suggest): it takes a real messy input
artifact and produces the real cleaned output the analyst would have hand-built
over hours. Reuses the discovery client + cost machinery; differs only in that
it produces a delivered work product, gated by a human before it counts as done.
"""
import asyncio
import json
from dataclasses import dataclass

from app import db
from app.claude.client import MODEL, _cost, client
from app.execution.schemas import CleanResult, ConsolidationResult

SYSTEM = """You are Burette's procurement file-normalization agent.

You receive raw, messy line items from a customer's procurement spreadsheet.
Your job is the work a sourcing analyst does by hand (often via web lookups):

1. Clean the product name (drop pack-size/UoM noise from the name itself).
2. Determine the unit of measure (UoM) and where it came from:
   - "provided"         — a uom field was given
   - "from_description" — parse it out of the description (e.g. "100/BX" -> BX,
     "5 Gallon Pail" -> GAL, "case/25" -> CS, "dozen" -> DZ, "rack of 96" -> PK)
   - "inferred"         — not stated; infer the most likely UoM from product
     knowledge, and FLAG it for human review.
3. Clean the unit price to a number (strip $, ₹, commas; if a non-USD currency
   symbol appears, flag it — do not guess an exchange rate).
4. Clean the volume to a number.
5. Compute annual_spend = unit_price * volume.
6. Categorize: General MRO, Electrical MRO, Office Supplies, Material Handling,
   Lab Supplies, or Packaging.
7. Flag anything a human must verify: inferred UoMs, non-USD prices, ambiguous
   products, or likely outliers. Clean rows get flag=null.

Be conservative: when unsure, flag rather than silently guess. The output goes
to a human for approval before it is delivered."""


@dataclass
class ExecResult:
    result: CleanResult
    tokens_in: int
    tokens_out: int
    cost_usd: float


def normalize(rows: list[dict]) -> ExecResult:
    payload = json.dumps(rows, indent=2, ensure_ascii=False)
    resp = client().messages.parse(
        model=MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user",
                   "content": f"Clean and normalize these {len(rows)} raw "
                              f"procurement lines:\n\n{payload}"}],
        output_format=CleanResult,
    )
    u = resp.usage
    return ExecResult(
        result=resp.parsed_output,
        tokens_in=(u.input_tokens or 0),
        tokens_out=(u.output_tokens or 0),
        cost_usd=_cost(u),
    )


async def run_normalization(company_id, automation: str, rows: list[dict]) -> dict:
    """Execute the automation, store the result as pending_approval (human gate)."""
    exec_res = await asyncio.to_thread(normalize, rows)
    r = exec_res.result
    out = r.model_dump()
    async with db.acquire() as conn:
        run_id = await conn.fetchval(
            """INSERT INTO execution_run
               (company_id, automation, status, rows_in, rows_flagged, input, output, cost_usd)
               VALUES ($1,$2,'pending_approval',$3,$4,$5,$6,$7) RETURNING id""",
            company_id, automation, len(rows), r.rows_flagged,
            rows, out, exec_res.cost_usd,  # pool jsonb codec encodes dicts
        )
    return {"run_id": run_id, "status": "pending_approval",
            "rows_in": len(rows), "rows_flagged": r.rows_flagged,
            "cost_usd": exec_res.cost_usd, "result": r}


CONSOLIDATE_SYSTEM = """You are Burette's procurement consolidation agent.

You receive many messy raw purchase lines. The SAME physical product appears
many times, written differently. Your job: consolidate to ONE row per real
product, using FACTS — never collapse lines you aren't sure are the same product.

GROUPING (decide same-product):
- If a part number is present (in part_number OR embedded in description like
  "PN:NG-S100"), group by part number. Extract embedded part numbers into the
  embedded_product_number field.
- If no part number, normalize the description (ignore case, extra/missing
  spaces, word order, and pack-size noise like "100/BX", "case/25", "dozen")
  and group lines that clearly describe the same product. If genuinely
  ambiguous, keep separate and FLAG.

UNIT OF MEASURE — normalize everything to price PER EACH (critical):
- Determine units_per_uom for each line from its UoM + description
  (box/case/bundle/rack/dozen/pail). E.g. "100/BX" -> 100, "case/25" -> 25,
  "dozen" -> 12, "rack/96" -> 96, "5 Gallon Pail" -> 5, plain "each" -> 1.
- THE TRAP: the same product may appear as box ($200, 100 units) and each
  ($2.00). Both are $2.00 per each. Convert box lines: price_each =
  line_price / units_per_uom, and volume_each = quantity * units_per_uom.
  Do NOT treat the box line as 1 unit and do NOT inflate spend.

AGGREGATE per consolidated product:
- total_spend = sum of (line unit_price * quantity) across grouped lines (spend
  is spend regardless of UoM).
- total_volume_each = sum of each-equivalent quantities.
- unit_price_each = a representative normalized per-each price (use the most
  recent, consistent with last_price_paid).
- last_price_paid + last_price_paid_date: sort grouped lines by date DESC, take
  the most recent line's per-each price and its date (an XLOOKUP on latest date).
- units_per_uom: report the dominant original purchasing UoM's units (1 if each).

FLAG (human review) ONLY when genuinely uncertain: grouping is ambiguous, a
units-per-uom had to be guessed with low confidence, a per-each price is a real
outlier vs its siblings, or spend/volume look wrong. Do NOT flag a row just
because it was consolidated, came from a box UoM, or had a part number embedded
in the description — those are normal and you handled them. A confidently
grouped product with clear UoM math gets flag=null. Over-flagging is a failure:
if most rows are flagged, the analyst is back to manual work. Aim to flag only
the few rows that truly need a human — typically a small minority."""


def consolidate(rows: list[dict]) -> "ExecResult2":
    payload = json.dumps(rows, ensure_ascii=False)
    # Thinking DISABLED: adaptive thinking over-reasons line-by-line and exhausts
    # the token budget before emitting output. The rules are explicit enough that
    # the model follows them directly; budget goes to the (large) structured output.
    resp = client().messages.parse(
        model=MODEL,
        max_tokens=16000,
        thinking={"type": "disabled"},
        system=[{"type": "text", "text": CONSOLIDATE_SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user",
                   "content": f"Consolidate these {len(rows)} raw procurement lines "
                              f"into one row per real product:\n\n{payload}"}],
        output_format=ConsolidationResult,
    )
    u = resp.usage
    return ExecResult2(resp.parsed_output, u.input_tokens or 0, u.output_tokens or 0, _cost(u))


@dataclass
class ExecResult2:
    result: ConsolidationResult
    tokens_in: int
    tokens_out: int
    cost_usd: float


async def run_consolidation(company_id, automation: str, rows: list[dict]) -> dict:
    exec_res = await asyncio.to_thread(consolidate, rows)
    r = exec_res.result
    out = r.model_dump()
    async with db.acquire() as conn:
        run_id = await conn.fetchval(
            """INSERT INTO execution_run
               (company_id, automation, status, rows_in, rows_flagged, input, output, cost_usd)
               VALUES ($1,$2,'pending_approval',$3,$4,$5,$6,$7) RETURNING id""",
            company_id, automation, len(rows), r.rows_flagged, rows, out, exec_res.cost_usd,
        )
    return {"run_id": run_id, "status": "pending_approval", "rows_in": len(rows),
            "consolidated": len(r.rows), "rows_flagged": r.rows_flagged,
            "cost_usd": exec_res.cost_usd, "result": r}


async def decide(run_id, approved: bool, who: str) -> dict:
    """The human gate — approve or reject the delivered work."""
    status = "approved" if approved else "rejected"
    async with db.acquire() as conn:
        await conn.execute(
            "UPDATE execution_run SET status=$2, approved_by=$3, decided_at=now() "
            "WHERE id=$1",
            run_id, status, who,
        )
    return {"run_id": run_id, "status": status, "approved_by": who}
