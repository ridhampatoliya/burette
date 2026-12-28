"""HTTP API — the discovery loop, callable over REST.

Customer surface:  POST discover/analyze, GET process/candidates.
Admin surface:     GET /runs/{id} (status + cost).

Discovery/analyze run synchronously (the Claude call takes seconds). Phase 7
moves them behind a Redis queue if that latency becomes a problem.
"""
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app import db
from app.agents.bottleneck import run_bottleneck
from app.agents.discovery import run_discovery
from app.services.companies import get_company, list_companies
from app.services.graph import (
    latest_process,
    list_candidates,
    process_edges,
    process_steps,
)
from app.services.runs import get_run

router = APIRouter()


async def _require_company(company_id: UUID) -> None:
    async with db.acquire() as conn:
        if not await get_company(conn, company_id):
            raise HTTPException(404, "company not found")


@router.get("/companies")
async def companies():
    async with db.acquire() as conn:
        return await list_companies(conn)


@router.post("/companies/{company_id}/discover")
async def discover(company_id: UUID):
    """Run the discovery agent — reconstruct the process graph from events."""
    await _require_company(company_id)
    return await run_discovery(company_id)


@router.post("/companies/{company_id}/analyze")
async def analyze(company_id: UUID):
    """Run the bottleneck agent — produce top-3 automation candidates."""
    await _require_company(company_id)
    return await run_bottleneck(company_id)


@router.get("/companies/{company_id}/process")
async def process(company_id: UUID):
    """The reconstructed process graph (feeds the React Flow map)."""
    async with db.acquire() as conn:
        proc = await latest_process(conn, company_id)
        if not proc:
            raise HTTPException(404, "no process yet — POST .../discover first")
        steps = await process_steps(conn, proc["id"])
        edges = await process_edges(conn, proc["id"])
    return {"process": proc, "steps": steps, "edges": edges}


@router.get("/companies/{company_id}/candidates")
async def candidates(company_id: UUID):
    """Top automation candidates (the insight cards)."""
    async with db.acquire() as conn:
        rows = await list_candidates(conn, company_id)
    if not rows:
        raise HTTPException(404, "no candidates yet — POST .../analyze first")
    return rows


@router.get("/runs/{run_id}")
async def run(run_id: UUID):
    """Agent run status + cost (admin view)."""
    async with db.acquire() as conn:
        r = await get_run(conn, run_id)
    if not r:
        raise HTTPException(404, "run not found")
    return r
