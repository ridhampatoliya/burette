"""Pre-processing run API — upload a file, poll status, list runs.

  POST /companies/{id}/preprocess         (multipart file)  → run_id (queued)
  GET  /companies/{id}/preprocess/runs                      → run list
  GET  /preprocess/runs/{run_id}                            → status/detail (poll)

Runs execute in the background (FastAPI BackgroundTasks) via the unified
run_service — the API returns immediately so the UI can poll live status.
"""
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import db
from app.execution.catalog import upsert_catalog
from app.execution import outreach as outreach_service
from app.execution.preprocess import _safe as _safe_filename
from app.execution.route_catalog import upsert_routes
from app.execution.run_service import create_run, execute_run, run_dir

router = APIRouter()


@router.post("/companies/{company_id}/preprocess")
async def start_preprocess(company_id: UUID, background: BackgroundTasks, file: UploadFile):
    async with db.acquire() as conn:
        if not await conn.fetchval("SELECT 1 FROM company WHERE id=$1", company_id):
            raise HTTPException(404, "company not found")

    run_id = await create_run(company_id, file.filename or "upload.xlsx")
    dest = run_dir(run_id) / "input" / (file.filename or "upload.xlsx")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(await file.read())

    # kick the ~min-long pipeline off the request path
    background.add_task(execute_run, run_id, company_id, str(dest))
    return {"run_id": str(run_id), "status": "queued"}


@router.get("/companies/{company_id}/preprocess/runs")
async def list_runs(company_id: UUID):
    async with db.acquire() as conn:
        rows = await conn.fetch(
            """SELECT id, status, stage, rows_in, rows_flagged, cost_usd,
                      input, artifacts, error, created_at
               FROM execution_run
               WHERE company_id=$1 AND automation='Pre-processing'
               ORDER BY created_at DESC LIMIT 50""", company_id)
    return [_run_view(r) for r in rows]


@router.get("/preprocess/runs/{run_id}")
async def get_run(run_id: UUID):
    async with db.acquire() as conn:
        r = await conn.fetchrow(
            """SELECT id, company_id, status, stage, rows_in, rows_flagged, cost_usd,
                      input, output, artifacts, error, created_at
               FROM execution_run WHERE id=$1""", run_id)
    if not r:
        raise HTTPException(404, "run not found")
    view = _run_view(r)
    out = r["output"] or {}
    view["stats"] = out.get("stats")
    return view


def _run_view(r) -> dict:
    art = r["artifacts"] or {}
    return {
        "run_id": str(r["id"]),
        "status": r["status"], "stage": r["stage"],
        "file": (r["input"] or {}).get("file"),
        "rows_in": r["rows_in"], "rows_flagged": r["rows_flagged"],
        "cost_usd": float(r["cost_usd"]) if r["cost_usd"] is not None else None,
        "has_working_file": bool(art.get("working_file")),
        "target_count": len(art.get("targets", [])),
        "error": r["error"], "created_at": r["created_at"],
    }


# ── Review / verify (the flywheel — happens BEFORE download) ─────────────────
class UnitCorrection(BaseModel):
    product_number: str | None = None       # part# if the product has one
    product_cluster: str | None = None       # identity key for no-part# products
    units_per_pack: int
    canonical_name: str | None = None
    category: str | None = None


class RouteOverride(BaseModel):
    category: str
    supplier: str


async def _run_row(run_id):
    async with db.acquire() as conn:
        r = await conn.fetchrow(
            "SELECT company_id, output, artifacts FROM execution_run WHERE id=$1", run_id)
    if not r:
        raise HTTPException(404, "run not found")
    return r


@router.get("/preprocess/runs/{run_id}/flags")
async def get_flags(run_id: UUID):
    """The flagged products the analyst must verify before download."""
    r = await _run_row(run_id)
    rows = (r["output"] or {}).get("rows", [])
    flagged = [{
        "product_group": x.get("product_group"), "product_number": x.get("product_number"),
        "product_cluster": x.get("product_cluster"),
        "category": x.get("category"), "units_per_uom": x.get("units_per_uom"),
        "unit_price_each": x.get("unit_price_each"), "total_spend": x.get("total_spend"),
        "flag": x.get("flag"), "conflict_lines": x.get("conflict_lines") or [],
    } for x in rows if x.get("flag")]
    return {"run_id": str(run_id), "flagged": flagged, "count": len(flagged)}


@router.post("/preprocess/runs/{run_id}/correct")
async def correct_units(run_id: UUID, body: UnitCorrection):
    """Analyst confirms a flagged product's units → PRODUCT catalog (flywheel).
    Keyed by part# when present, else by product identity (works for no-part#)."""
    key = body.product_number.upper() if body.product_number else body.product_cluster
    if not key:
        raise HTTPException(400, "need product_number or product_cluster")
    r = await _run_row(run_id)
    await upsert_catalog(r["company_id"], [{
        "product_key": key, "units_per_pack": body.units_per_pack,
        "canonical_name": body.canonical_name, "category": body.category}])
    return {"ok": True, "product_key": key}


@router.get("/preprocess/runs/{run_id}/routing")
async def get_routing(run_id: UUID):
    """Category → supplier resolution for this run (analyst reviews/overrides)."""
    r = await _run_row(run_id)
    rows = (r["output"] or {}).get("rows", [])
    async with db.acquire() as conn:
        rmap = {x["category"]: x["supplier"] for x in await conn.fetch(
            "SELECT category, supplier FROM supplier_route_catalog WHERE company_id=$1",
            r["company_id"])}
    by_cat: dict[str, list] = {}
    for x in rows:
        by_cat.setdefault(x.get("category"), []).append(x)
    routing = []
    for cat, items in by_cat.items():
        items.sort(key=lambda x: -(x.get("total_spend") or 0))
        total = sum((x.get("total_spend") or 0) for x in items)
        cum = 0.0; top80 = 0                       # products making up 80% of spend
        for x in items:
            cum += x.get("total_spend") or 0; top80 += 1
            if total and cum >= 0.8 * total:
                break
        products = [{"product_group": x.get("product_group"),
                     "product_number": x.get("product_number"),
                     "spend": round(x.get("total_spend") or 0, 2)} for x in items[:50]]
        routing.append({
            "category": cat, "supplier": rmap.get(cat, "Unassigned"),
            "spend": round(total, 2), "unassigned": cat not in rmap,
            "product_count": len(items), "top80_count": top80, "products": products})
    routing.sort(key=lambda r: -r["spend"])
    return {"routing": routing}


@router.post("/preprocess/runs/{run_id}/routing")
async def override_routing(run_id: UUID, body: RouteOverride):
    """Analyst sets/overrides a category's supplier → ROUTING catalog (flywheel)."""
    r = await _run_row(run_id)
    await upsert_routes(r["company_id"], {body.category: body.supplier})
    return {"ok": True, "category": body.category, "supplier": body.supplier}


@router.post("/preprocess/runs/{run_id}/rerun")
async def rerun(run_id: UUID, background: BackgroundTasks):
    """Re-run the SAME input with the now-updated catalogs → corrected file, fewer
    flags. The 'regenerate with corrections' action after review."""
    r = await _run_row(run_id)
    inp = run_dir(run_id) / "input"
    files = list(inp.glob("*")) if inp.exists() else []
    if not files:
        raise HTTPException(400, "original input not found for this run")
    new_id = await create_run(r["company_id"], files[0].name)
    background.add_task(execute_run, new_id, r["company_id"], str(files[0]))
    return {"run_id": str(new_id), "status": "queued", "rerun_of": str(run_id)}


# ── Supplier outreach (agent drafts the email that goes with the target file) ─
class DraftEdit(BaseModel):
    subject: str | None = None
    body: str | None = None


@router.post("/preprocess/runs/{run_id}/outreach")
async def generate_outreach(run_id: UUID):
    """Draft one outreach email per routed supplier, grounded in this run's
    real rows/spend. Idempotent — re-running replaces this run's drafts."""
    r = await _run_row(run_id)
    rows = (r["output"] or {}).get("rows", [])
    if not rows:
        raise HTTPException(400, "run has no output yet")
    async with db.acquire() as conn:
        routes = {x["category"]: x["supplier"] for x in await conn.fetch(
            "SELECT category, supplier FROM supplier_route_catalog WHERE company_id=$1",
            r["company_id"])}
    target_names = {sup: f"target_file_{_safe_filename(sup)}.xlsx"
                    for sup in set(routes.values())}
    drafts, cost = await outreach_service.generate_drafts(
        run_id, r["company_id"], rows, routes, target_names)
    return {"drafts": drafts, "cost_usd": cost}


@router.get("/preprocess/runs/{run_id}/outreach")
async def get_outreach(run_id: UUID):
    return {"drafts": await outreach_service.list_drafts(run_id)}


@router.patch("/preprocess/runs/{run_id}/outreach/{draft_id}")
async def edit_outreach(run_id: UUID, draft_id: UUID, body: DraftEdit):
    draft = await outreach_service.update_draft(draft_id, body.subject, body.body)
    if not draft:
        raise HTTPException(404, "draft not found")
    return draft


@router.post("/preprocess/runs/{run_id}/outreach/{draft_id}/approve")
async def approve_outreach(run_id: UUID, draft_id: UUID):
    """Sign-off, not a real send — no SMTP integration in this demo."""
    draft = await outreach_service.approve_draft(draft_id)
    if not draft:
        raise HTTPException(404, "draft not found")
    return draft


# ── Download (Phase 3) ───────────────────────────────────────────────────────
@router.get("/preprocess/runs/{run_id}/files")
async def list_files(run_id: UUID):
    r = await _run_row(run_id)
    art = r["artifacts"] or {}
    return {"working_file": art.get("working_file"), "targets": art.get("targets", [])}


@router.get("/preprocess/runs/{run_id}/download/{name}")
async def download(run_id: UUID, name: str):
    r = await _run_row(run_id)
    art = r["artifacts"] or {}
    rd = run_dir(run_id)
    if name == art.get("working_file"):
        path = rd / name
    elif name in art.get("targets", []):
        path = rd / "targets" / name
    else:
        raise HTTPException(404, "file not found for this run")
    if not path.exists():
        raise HTTPException(404, "file missing on disk")
    return FileResponse(
        path, filename=name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
