"""Pydantic schema for the discovery agent's output — the process graph.

Mirrors the process/process_step/process_edge tables in schema.sql, but shaped
as what the LLM returns. messages.parse() validates Claude's output against this,
so the discovery agent (Phase 4) always gets a schema-valid graph — no parse errors
feeding React Flow downstream.

JSON-schema note (per Anthropic structured-outputs limits): no numeric/length
constraints, no recursion. Optional values use `X | None` (anyOf with null). The
SDK strips anything unsupported and validates client-side.
"""
from typing import Literal

from pydantic import BaseModel, Field


class StepOut(BaseModel):
    seq: int = Field(description="1-based order of this step in the process")
    label: str = Field(description="Short human label, e.g. 'Manager approves invoice'")
    owner_hint: str = Field(
        description="Who performs this step — actor display name as seen in the events"
    )
    tool: str | None = Field(description="Tool/system used, e.g. 'NetSuite', 'Slack'")
    avg_duration_hours: float | None = Field(
        description="Avg time spent IN this step, if inferable from timestamps"
    )
    volume: int | None = Field(description="How many times this step was observed")
    is_bottleneck: bool = Field(
        description="True if this step is the primary stall in the process"
    )


class EdgeOut(BaseModel):
    from_seq: int = Field(description="seq of the source step")
    to_seq: int = Field(description="seq of the destination step")
    avg_wait_hours: float | None = Field(
        description="Avg wait on this handoff (gap between the two steps). "
        "High wait = stall signal."
    )


class ProcessGraph(BaseModel):
    process_name: str = Field(description="Name of the reconstructed process")
    confidence: float = Field(description="0..1 — how confident the reconstruction is")
    steps: list[StepOut]
    edges: list[EdgeOut]
    summary: str = Field(
        description="2-3 sentence plain-English summary: what the process is and where it stalls"
    )


# ── Bottleneck agent output (Phase 5) — top-3 automation candidates ──────────
class CandidateOut(BaseModel):
    rank: int = Field(description="1 = highest priority (best impact-to-effort)")
    title: str = Field(description="What to automate — short, action-oriented")
    rationale: str = Field(
        description="Why — grounded in the graph's bottleneck/wait/volume evidence"
    )
    hours_saved_wk: float | None = Field(
        description="Estimated team hours saved per week (volume × time saved)"
    )
    effort: Literal["low", "medium", "high"] = Field(
        description="Build/integration difficulty"
    )


class Candidates(BaseModel):
    candidates: list[CandidateOut] = Field(description="Exactly 3, ranked 1-3")
