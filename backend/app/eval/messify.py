"""Degrade clean synthetic events to mimic messy real-world data.

Real ingestion is never as tidy as our generator: the same person appears under
different names, events go missing, message bodies and metadata fields are
absent, tool names vary. messify() injects those defects so the eval harness can
measure how much accuracy survives — BEFORE we wire up real OAuth/Playwright.

Operates on loaded event dicts (occurred_at, actor, source, action, object_ref,
tool, body_text, metadata) — same shape the agent consumes.
"""
import random


def _vary_name(name: str, rng: random.Random) -> str:
    """Inconsistent spellings of the same person — the identity-resolution stressor."""
    parts = name.split()
    if len(parts) < 2:
        return name
    first, last = parts[0], parts[-1]
    return rng.choice([
        name,                       # original (kept sometimes)
        f"{first[0]}. {last}",      # P. Rao
        f"{first} {last[0]}.",      # Priya R.
        name.lower(),               # priya rao
        f"{last}, {first}",         # Rao, Priya
        first,                      # Priya
        f"{first.lower()}.{last.lower()}",  # priya.rao (handle-ish)
    ])


def _typo_tool(tool: str, rng: random.Random) -> str:
    return rng.choice([tool, tool.lower(), tool.replace(" ", ""), tool.replace(" ", "_")])


def messify(
    events: list[dict],
    *,
    drop_events: float = 0.10,   # whole events missing (stream gaps)
    drop_body: float = 0.35,     # message text absent (metadata-first reality)
    drop_meta: float = 0.30,     # individual metadata fields missing
    vary_names: float = 0.50,    # same person, different spelling per occurrence
    typo_tools: float = 0.20,    # tool-name inconsistency
    seed: int = 7,
) -> list[dict]:
    rng = random.Random(seed)
    out: list[dict] = []
    for e in events:
        if rng.random() < drop_events:
            continue
        e = dict(e)
        if e.get("actor") and rng.random() < vary_names:
            e["actor"] = _vary_name(e["actor"], rng)
        if e.get("body_text") and rng.random() < drop_body:
            e["body_text"] = None
        if e.get("tool") and rng.random() < typo_tools:
            e["tool"] = _typo_tool(e["tool"], rng)
        meta = e.get("metadata")
        if isinstance(meta, dict) and meta:
            e["metadata"] = {k: v for k, v in meta.items() if rng.random() >= drop_meta}
        out.append(e)
    return out
