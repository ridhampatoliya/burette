"""Supplier outreach agent — drafts the email that goes with the target-price
file (app/execution/preprocess.py:build_target_files). The GPO analyst's other
manual task besides cleaning the file: writing the supplier rep asking them to
quote at/below the target. One draft per supplier, grounded only in real
numbers already computed by the pipeline.
"""
import json

from app import db
from app.claude.client import MODEL, _cost, client
from app.execution.schemas import OutreachDraft

_SYSTEM = """You draft a short outbound email from a Group Purchasing \
Organization (GPO) to one of its suppliers, requesting a quote at or below a \
target price on a batch of products. A target-price spreadsheet is attached \
separately (not by you) — reference it by filename, don't restate every line \
item.

Rules:
- Professional, concise, plain text. No markdown.
- State: number of products, the categories covered, total spend represented,
  and that pricing is requested at or below the attached target.
- Ask for a reasonable turnaround (e.g. "within 10 business days") — do not
  invent a specific calendar date.
- Do NOT invent a supplier rep's name, a GPO contact's name, or any pricing
  number not given to you. Address the supplier generically (e.g. "Hi team,").
- Sign off generically (e.g. "Thanks," with no invented sender name).
"""


def _draft(supplier: str, categories: list[str], product_count: int,
           spend: float, target_filename: str) -> tuple[OutreachDraft, float]:
    payload = {
        "supplier": supplier, "categories": categories,
        "product_count": product_count, "total_spend": round(spend, 2),
        "target_filename": target_filename,
    }
    resp = client().messages.parse(
        model=MODEL, max_tokens=1200, thinking={"type": "disabled"},
        system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user",
                   "content": "Draft the outreach email for:\n\n" + json.dumps(payload)}],
        output_format=OutreachDraft,
    )
    return resp.parsed_output, _cost(resp.usage)


async def generate_drafts(run_id, company_id, rows: list[dict], routes: dict,
                          target_names: dict[str, str]) -> list[dict]:
    """rows = the run's consolidated product rows. routes = category->supplier.
    target_names = supplier -> target file name actually written to disk."""
    by_sup: dict[str, list[dict]] = {}
    for r in rows:
        sup = routes.get(r.get("category"), "Unassigned")
        if sup == "Unassigned":
            continue
        by_sup.setdefault(sup, []).append(r)

    async with db.acquire() as conn:
        await conn.execute("DELETE FROM supplier_outreach WHERE run_id=$1", run_id)
        out = []
        total_cost = 0.0
        for sup, items in by_sup.items():
            categories = sorted({i.get("category") for i in items if i.get("category")})
            spend = sum(i.get("total_spend") or 0 for i in items)
            draft, cost = _draft(sup, categories, len(items), spend,
                                 target_names.get(sup, f"Target ({sup}).xlsx"))
            total_cost += cost
            row = await conn.fetchrow(
                """INSERT INTO supplier_outreach
                   (run_id, company_id, supplier, product_count, spend, subject, body)
                   VALUES ($1,$2,$3,$4,$5,$6,$7)
                   RETURNING id, run_id, supplier, product_count, spend, subject, body,
                             status, created_at, approved_at""",
                run_id, company_id, sup, len(items), round(spend, 2),
                draft.subject, draft.body)
            out.append(dict(row))
    return out, total_cost


async def list_drafts(run_id) -> list[dict]:
    async with db.acquire() as conn:
        rows = await conn.fetch(
            """SELECT id, run_id, supplier, product_count, spend, subject, body,
                      status, created_at, approved_at
               FROM supplier_outreach WHERE run_id=$1 ORDER BY spend DESC""", run_id)
    return [dict(r) for r in rows]


async def update_draft(draft_id, subject: str | None, body: str | None) -> dict | None:
    async with db.acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE supplier_outreach
               SET subject = COALESCE($2, subject), body = COALESCE($3, body)
               WHERE id=$1
               RETURNING id, run_id, supplier, product_count, spend, subject, body,
                         status, created_at, approved_at""",
            draft_id, subject, body)
    return dict(row) if row else None


async def approve_draft(draft_id) -> dict | None:
    async with db.acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE supplier_outreach SET status='approved', approved_at=now()
               WHERE id=$1
               RETURNING id, run_id, supplier, product_count, spend, subject, body,
                         status, created_at, approved_at""",
            draft_id)
    return dict(row) if row else None
