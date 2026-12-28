"""Anthropic client wrapper for the discovery agent.

- Model: Opus 4.8 (the brain — process graph synthesis is the core value).
- Adaptive thinking on; effort defaults to 'high' (good for hard reasoning).
- Structured output via messages.parse() → schema-valid ProcessGraph, no parse errors.
- Returns usage + computed cost so the agent (Phase 4) can log it to agent_run.
"""
from dataclasses import dataclass

import anthropic

from app.claude.prompts import (
    RECOMMEND_BLOCKS,
    SYSTEM_BLOCKS,
    build_events_message,
    build_graph_message,
)
from app.claude.schemas import Candidates, ProcessGraph
from app.config import settings

MODEL = "claude-opus-4-8"

# Opus 4.8 pricing ($/token). Base in/out + cache write (1.25x) / read (0.1x).
_IN = 5.0 / 1_000_000
_OUT = 25.0 / 1_000_000
_CACHE_WRITE = 6.25 / 1_000_000
_CACHE_READ = 0.5 / 1_000_000

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not settings.anthropic_api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set — add it to backend/.env before running discovery"
            )
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _client


@dataclass
class DiscoveryResult:
    graph: ProcessGraph
    tokens_in: int
    tokens_out: int
    cost_usd: float


def discover(events: list[dict]) -> DiscoveryResult:
    """Send an event batch to Claude, get back a validated ProcessGraph."""
    resp = client().messages.parse(
        model=MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        system=SYSTEM_BLOCKS,
        messages=[{"role": "user", "content": build_events_message(events)}],
        output_format=ProcessGraph,
    )
    u = resp.usage
    cost = _cost(u)
    return DiscoveryResult(
        graph=resp.parsed_output,
        tokens_in=(u.input_tokens or 0),
        tokens_out=(u.output_tokens or 0),
        cost_usd=cost,
    )


@dataclass
class RecommendResult:
    candidates: Candidates
    tokens_in: int
    tokens_out: int
    cost_usd: float


def recommend(name: str, confidence: float, steps: list[dict],
              edges: list[dict]) -> RecommendResult:
    """Given a stored process graph, get top-3 automation candidates."""
    resp = client().messages.parse(
        model=MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},
        system=RECOMMEND_BLOCKS,
        messages=[{"role": "user",
                   "content": build_graph_message(name, confidence, steps, edges)}],
        output_format=Candidates,
    )
    u = resp.usage
    return RecommendResult(
        candidates=resp.parsed_output,
        tokens_in=(u.input_tokens or 0),
        tokens_out=(u.output_tokens or 0),
        cost_usd=_cost(u),
    )


def _cost(u) -> float:
    inp = u.input_tokens or 0
    out = u.output_tokens or 0
    cw = getattr(u, "cache_creation_input_tokens", 0) or 0
    cr = getattr(u, "cache_read_input_tokens", 0) or 0
    return round(inp * _IN + out * _OUT + cw * _CACHE_WRITE + cr * _CACHE_READ, 6)
