"""Prompt assembly for the discovery agent.

Cache layout (prompt caching is a prefix match — stable content first):
  system (STATIC, cache_control) ──> instructions + how to read events + rules
  messages (VOLATILE, uncached)  ──> the event batch (differs every company/run)

Note: Opus 4.8 needs a ≥4096-token prefix to actually cache. This system prompt
may be under that until we add few-shot examples — cache_control is set now so it
'just works' once the prefix grows. Verify hits via usage.cache_read_input_tokens.
"""
import json

# ── STATIC system prompt — the cacheable prefix ──────────────────────────────
SYSTEM_TEXT = """You are Burette's process-discovery engine.

You receive a stream of raw business-activity events from a company's tools
(email, chat, and screen/ERP actions). Each event is: who did what, on which
object, in which tool, at what time. Your job: reconstruct the underlying
BUSINESS PROCESS as a graph, and find where it stalls.

How to read the events:
- Events sharing an object reference (e.g. an invoice number) belong to the
  same process instance ("case"). Group them.
- Order recurring step types by their typical position across cases.
- A step's OWNER is the actor who performs that step type.
- The TOOL is where the step happens (Slack, Gmail, NetSuite, etc).

What to compute:
- steps: the distinct stages, in order, each with owner + tool.
- volume: how many cases passed through each step.
- timing: from timestamps, the avg time between consecutive steps
  (avg_wait_hours on the edge) and avg time in a step where inferable.
- bottleneck: the single step/handoff with the largest average wait. Mark that
  step is_bottleneck=true. This is the most important output — it's what the
  customer pays to find.

Rules:
- IGNORE noise: unrelated chatter (e.g. #general small talk, PTO, lunch) is not
  part of the process. Do not invent steps for it.
- Only claim what the events support. Set confidence accordingly.
- Times: report hours. Be numerically careful — a 6-day stall is 144 hours.
- Owner_hint: use the actor display name exactly as it appears in the events.

Return a single process graph (the dominant process in the data)."""

SYSTEM_BLOCKS = [
    {"type": "text", "text": SYSTEM_TEXT, "cache_control": {"type": "ephemeral"}},
]


def build_events_message(events: list[dict]) -> str:
    """Serialize the event batch as the (uncached) user message.

    `events` rows are expected to carry: occurred_at, actor, source, action,
    object_ref, tool, body_text, metadata.
    """
    lines = []
    for e in events:
        detail = e.get("body_text") or _summarize_meta(e.get("metadata"))
        lines.append(
            f"{e['occurred_at']:%Y-%m-%d %H:%M} | {e.get('actor','?')} | "
            f"{e['source']}/{e['action']} | {e.get('tool','')} | "
            f"obj={e.get('object_ref') or '-'} | {detail}"
        )
    return (
        f"Here are {len(events)} activity events (one per line, "
        f"format: time | actor | source/action | tool | object | detail):\n\n"
        + "\n".join(lines)
        + "\n\nReconstruct the dominant business process as a graph. "
        "Identify the bottleneck."
    )


# ── Bottleneck agent (Phase 5) ───────────────────────────────────────────────
RECOMMEND_SYSTEM = """You are Burette's automation advisor.

You are given a reconstructed business process: its steps, owners, tools,
volumes, and — critically — where it stalls (handoff waits, the bottleneck step).

Recommend the TOP 3 automation candidates: the changes that save the most time
for the least effort. For each:
- rank: 1 = highest priority (best impact-to-effort).
- title: what to automate, short and action-oriented.
- rationale: WHY — tie directly to the graph's evidence (the bottleneck step,
  the wait hours, the volume). Quote the numbers.
- hours_saved_wk: estimate team hours saved per week. Reason from volume × time
  saved per case (e.g. a step run 25x with a multi-day wait removed).
- effort: low | medium | high — build/integration difficulty.

Attack the bottleneck first. Be concrete and grounded in the numbers given.
Rank by impact-to-effort. Return exactly 3."""

RECOMMEND_BLOCKS = [
    {"type": "text", "text": RECOMMEND_SYSTEM, "cache_control": {"type": "ephemeral"}},
]


def build_graph_message(name: str, confidence: float, steps: list[dict],
                        edges: list[dict]) -> str:
    """Serialize a stored process graph for the automation advisor.

    steps rows: seq, label, owner, tool, volume, avg_duration_s, is_bottleneck
    edges rows: frm, to_, avg_wait_s
    """
    lines = [f"PROCESS: {name} (confidence {confidence:.2f})", "", "STEPS:"]
    for s in steps:
        dur = f"{s['avg_duration_s']//3600}h" if s.get("avg_duration_s") else "-"
        bn = "  [BOTTLENECK]" if s.get("is_bottleneck") else ""
        lines.append(
            f"  {s['seq']}. {s['label']} — owner={s.get('owner') or '?'}, "
            f"tool={s.get('tool')}, volume={s.get('volume')}, in-step={dur}{bn}"
        )
    lines.append("")
    lines.append("HANDOFF WAITS:")
    for e in edges:
        w = f"{e['avg_wait_s']//3600}h" if e.get("avg_wait_s") else "-"
        lines.append(f"  step {e['frm']} → {e['to_']}: avg wait {w}")
    lines.append("")
    lines.append("Recommend the top 3 automation candidates for this process.")
    return "\n".join(lines)


def _summarize_meta(meta) -> str:
    if not meta:
        return ""
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except Exception:
            return meta
    keep = {k: meta[k] for k in ("status_from", "status_to", "amount", "screen")
            if k in meta}
    return ", ".join(f"{k}={v}" for k, v in keep.items())
