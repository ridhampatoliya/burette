"""Phase 3 smoke test — pull synthetic events, run discovery, print the graph.

Proves the Claude client + schema + prompt work end-to-end. Does NOT write to DB
(that's the Phase 4 agent). Needs ANTHROPIC_API_KEY in backend/.env.

Run:  python -m scripts.try_discover
"""
import asyncio
import json

import asyncpg

from app.claude.client import discover
from app.config import settings

COMPANY_NAME = "Acme Corp (synthetic)"


async def load_events() -> list[dict]:
    conn = await asyncpg.connect(settings.database_url)
    await conn.set_type_codec(
        "jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog"
    )
    try:
        rows = await conn.fetch(
            """SELECT e.occurred_at, a.display_name AS actor, e.source, e.action,
                      e.object_ref, e.tool, e.body_text, e.metadata
               FROM event e
               JOIN company c ON c.id = e.company_id
               LEFT JOIN actor a ON a.id = e.actor_id
               WHERE c.name = $1
               ORDER BY e.occurred_at""",
            COMPANY_NAME,
        )
        return [dict(r) for r in rows]
    finally:
        await conn.close()


def main() -> None:
    events = asyncio.run(load_events())
    print(f"Loaded {len(events)} events. Calling Opus 4.8...\n")

    result = discover(events)
    g = result.graph

    print(f"PROCESS: {g.process_name}  (confidence {g.confidence:.2f})")
    print(f"SUMMARY: {g.summary}\n")
    print("STEPS:")
    for s in g.steps:
        flag = "  ⟵ BOTTLENECK" if s.is_bottleneck else ""
        dur = f"{s.avg_duration_hours:.0f}h" if s.avg_duration_hours else "-"
        print(f"  {s.seq}. {s.label}  [{s.owner_hint} / {s.tool}]  "
              f"vol={s.volume} dur={dur}{flag}")
    print("\nEDGES (handoff waits):")
    for e in g.edges:
        w = f"{e.avg_wait_hours:.0f}h" if e.avg_wait_hours else "-"
        print(f"  {e.from_seq} → {e.to_seq}: wait {w}")

    print(f"\nTokens: in={result.tokens_in} out={result.tokens_out}  "
          f"cost=${result.cost_usd:.4f}")


if __name__ == "__main__":
    main()
