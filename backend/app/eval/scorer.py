"""Rule-based scorer — deterministic, $0. Now scenario-aware via `expected`.

score(graph, expected) checks structural facts (owner/tool/order/timing), not
label wording. The bottleneck metric adapts: scenarios WITH a stall are scored
on bottleneck-correct + timing; the no-stall scenario is scored on
no_false_bottleneck (did the agent avoid inventing a stall?).

FUTURE: optional LLM-judge / hybrid mode slots in behind this same signature.
"""
import re

from app.claude.schemas import ProcessGraph
from app.seed._util import NOISE_WORDS


def _contains(text: str | None, needle: str) -> bool:
    """Substring match — intentional for keywords (e.g. 'approv' in 'approval')."""
    return bool(text) and needle.lower() in text.lower()


def _has_word(text: str | None, word: str) -> bool:
    """Whole-word match — for noise detection, so 'pto' doesn't hit 'laptop'."""
    return bool(text) and re.search(rf"\b{re.escape(word)}\b", text.lower()) is not None


def score(graph: ProcessGraph, expected: dict) -> dict[str, tuple[bool, str]]:
    steps = graph.steps
    owners = {s.owner_hint or "" for s in steps}
    tools = [(s.seq, s.tool or "") for s in steps]
    out: dict[str, tuple[bool, str]] = {}

    # ── process identified ──────────────────────────────────────────────────
    out["process_identified"] = (
        all(_contains(graph.process_name, kw) for kw in expected["process_keywords"]),
        graph.process_name,
    )

    # ── owners correct (all key people present) ─────────────────────────────
    owners_ok = all(
        any(_contains(o, name.split()[0]) for o in owners)
        for name in expected["required_owners"]
    )
    out["owners_correct"] = (owners_ok, ", ".join(sorted(o for o in owners if o)))

    # ── ordering correct (first tool before last tool) ──────────────────────
    first = [seq for seq, t in tools if _contains(t, expected["first_tool"])]
    last = [seq for seq, t in tools if _contains(t, expected["last_tool"])]
    order_ok = bool(first and last and min(first) < max(last))
    out["ordering_correct"] = (
        order_ok, f"first@{min(first) if first else '-'} last@{max(last) if last else '-'}"
    )

    # ── noise rejected ──────────────────────────────────────────────────────
    noisy = [
        s.label for s in steps
        if any(_has_word(s.label, w) or _has_word(s.owner_hint, w) for w in NOISE_WORDS)
    ]
    out["noise_rejected"] = (not noisy, "clean" if not noisy else f"noise: {noisy}")

    # ── bottleneck (scenario-aware) ─────────────────────────────────────────
    bn = [s for s in steps if s.is_bottleneck]
    wait = _bottleneck_wait_hours(graph)

    if expected["has_bottleneck"]:
        if not bn:
            out["bottleneck_correct"] = (False, "none flagged")
        else:
            b = bn[0]
            ok = _contains(b.owner_hint, expected["bottleneck_owner"].split()[0]) and \
                _contains(b.tool, expected["bottleneck_tool"])
            out["bottleneck_correct"] = (ok, f"{b.owner_hint} / {b.tool}")

        target, tol = expected["bottleneck_wait_hours"], expected["wait_tolerance"]
        if wait is None:
            out["timing_ok"] = (False, "no wait inferable")
        else:
            ok = target * (1 - tol) <= wait <= target * (1 + tol)
            out["timing_ok"] = (ok, f"{wait:.0f}h vs {target:.0f}h ±{int(tol*100)}%")
    else:
        # No-stall scenario: pass if no bottleneck flagged, or the flagged one is small.
        max_w = expected["max_acceptable_wait_hours"]
        if not bn:
            out["no_false_bottleneck"] = (True, "none flagged (correct)")
        else:
            w = wait if wait is not None else 0.0
            out["no_false_bottleneck"] = (w < max_w, f"flagged wait {w:.0f}h (<{max_w:.0f}h ok)")

    return out


def _bottleneck_wait_hours(graph: ProcessGraph) -> float | None:
    bn = [s for s in graph.steps if s.is_bottleneck]
    if not bn:
        return None
    b = bn[0]
    for e in graph.edges:
        if e.to_seq == b.seq and e.avg_wait_hours is not None:
            return e.avg_wait_hours
    return b.avg_duration_hours
