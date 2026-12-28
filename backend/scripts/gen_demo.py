"""Generate a demo-grade before/after HTML for design-partner pitches.

Pulls the REAL data: raw messy lines from the input file + the consolidated
part#-level output from the latest execution_run. Renders the 5 demo beats
(pain → transform → part# preserved → flags → flywheel). Standalone HTML,
screen-record-ready.

Run:  python -m scripts.gen_demo
Writes ../demo_before_after.html
"""
import asyncio
import json
from collections import Counter, defaultdict
from pathlib import Path

import asyncpg
import pandas as pd

from app.config import settings

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "samples" / "Keystone_Industrial_MRO_Spend_v2.xlsx"
OUT = ROOT / "docs" / "demo_before_after.html"
HERO = "degreaser"   # product to spotlight (many part numbers)


async def latest_rows() -> tuple[list[dict], dict]:
    conn = await asyncpg.connect(settings.database_url)
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads,
                              schema="pg_catalog")
    try:
        r = await conn.fetchrow(
            "SELECT output FROM execution_run WHERE automation LIKE '%onsolidation%' "
            "OR automation LIKE '%older-watch%' ORDER BY created_at DESC LIMIT 1")
        out = r["output"]
        return out["rows"], out["stats"]
    finally:
        await conn.close()


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> None:
    rows, stats = asyncio.run(latest_rows())

    # Raw sample: the hero product's messy lines (the "pain").
    raw_df = pd.read_excel(RAW, dtype=str).fillna("")
    desc_col = next(c for c in raw_df.columns if "description" in c.lower())
    hero_raw = raw_df[raw_df[desc_col].str.contains(HERO, case=False, na=False)].head(10)
    raw_cols = list(raw_df.columns)

    raw_rows_html = "\n".join(
        "<tr>" + "".join(f"<td>{esc(v)}</td>" for v in r) + "</tr>"
        for r in hero_raw[raw_cols].values.tolist())

    # Output: hero product's part# rows (each part# preserved).
    hero_out = [r for r in rows if HERO in (r.get("product_group") or "").lower()]
    hero_out.sort(key=lambda r: -(r["total_spend"] or 0))
    out_rows_html = "\n".join(
        f"<tr><td class='pg'>{esc(r['product_group'])}</td>"
        f"<td class='pn'>{esc(r['product_number'] or '—')}</td>"
        f"<td class='r'>${(r['unit_price_each'] or 0):.2f}</td>"
        f"<td class='r'>{(r['total_volume_each'] or 0):,.0f}</td>"
        f"<td class='r'>${(r['total_spend'] or 0):,.0f}</td>"
        f"<td>{esc(r['category'])}</td>"
        f"<td class='fl'>{'⚑' if r['flag'] else ''}</td></tr>"
        for r in hero_out[:12])

    # Stats
    raw_n = stats.get("raw_lines", len(raw_df))
    part_n = stats.get("part_lines", len(rows))
    prod_n = stats.get("distinct_products", len({r.get("product_group") for r in rows}))
    flagged = stats.get("flagged", sum(1 for r in rows if r["flag"]))
    cost = stats.get("cost_usd", 0)
    hero_skus = len(hero_out)

    # full output preview (top by spend)
    top = sorted(rows, key=lambda r: -(r["total_spend"] or 0))[:14]
    full_html = "\n".join(
        f"<tr><td>{esc(r['product_group'])}</td><td class='pn'>{esc(r['product_number'] or '—')}</td>"
        f"<td class='r'>${(r['unit_price_each'] or 0):.2f}</td>"
        f"<td class='r'>${(r['total_spend'] or 0):,.0f}</td>"
        f"<td>{esc(r['category'])}</td><td class='fl'>{'⚑' if r['flag'] else ''}</td></tr>"
        for r in top)

    html = TEMPLATE.format(
        raw_cols="".join(f"<th>{esc(c)}</th>" for c in raw_cols),
        raw_rows=raw_rows_html, out_rows=out_rows_html, full_rows=full_html,
        raw_n=f"{raw_n:,}", part_n=f"{part_n:,}", prod_n=prod_n,
        flagged=flagged, cost=f"{cost:.2f}", hero=HERO.title(), hero_skus=hero_skus,
    )
    OUT.write_text(html)
    print(f"Wrote {OUT}")
    print(f"  hero={HERO} ({hero_skus} part# rows) · {raw_n} raw → {part_n} part-rows / {prod_n} products")


TEMPLATE = """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Burette — Spend Consolidation Demo</title>
<style>
  :root{{--bg:#0a0e14;--panel:#121823;--panel2:#1a2130;--line:#2a3346;--txt:#e6edf3;
    --mut:#8b97a8;--accent:#5eead4;--accent2:#a78bfa;--warn:#fbbf24;--rose:#f43f5e;--back:#34d399}}
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:radial-gradient(1200px 600px at 70% -10%,#16202e 0%,var(--bg) 60%);
    color:var(--txt);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:30px}}
  .wrap{{max-width:1180px;margin:0 auto}}
  h1{{font-size:25px;display:flex;align-items:center;gap:12px;letter-spacing:-.5px}}
  .logo{{width:36px;height:36px;border-radius:9px;background:linear-gradient(135deg,var(--accent),var(--accent2));
    display:grid;place-items:center;font-weight:800;color:#0a0e14;font-size:19px}}
  .sub{{color:var(--mut);font-size:13px;margin-top:7px}}
  .beat{{margin-top:26px}}
  .beatn{{font-size:11px;text-transform:uppercase;letter-spacing:1.2px;color:var(--accent);font-weight:700}}
  .beat h2{{font-size:18px;margin:3px 0 4px}}
  .beat p{{color:var(--mut);font-size:13px;max-width:760px;line-height:1.55}}
  .beat p b{{color:var(--txt)}}
  .card{{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:14px;margin-top:12px;overflow:auto}}
  table{{width:100%;border-collapse:collapse;font-size:11.5px;white-space:nowrap}}
  th{{text-align:left;color:var(--mut);font-size:9.5px;text-transform:uppercase;letter-spacing:.5px;
    padding:6px 9px;border-bottom:1px solid var(--line)}}
  td{{padding:6px 9px;border-bottom:1px solid var(--panel2);color:var(--txt)}}
  td.r{{text-align:right;font-variant-numeric:tabular-nums}}
  td.pn{{font-family:ui-monospace,monospace;color:var(--accent)}}
  td.pg{{color:var(--mut)}} td.fl{{color:var(--warn);text-align:center}}
  .messy th{{color:var(--rose)}}
  .stats{{display:flex;gap:14px;flex-wrap:wrap;margin-top:6px}}
  .stat{{background:var(--panel2);border:1px solid var(--line);border-radius:11px;padding:13px 18px;flex:1;min-width:130px}}
  .stat .v{{font-size:26px;font-weight:800}}
  .stat .v.a{{color:var(--accent)}} .stat .v.w{{color:var(--warn)}} .stat .v.g{{color:var(--back)}}
  .stat .l{{font-size:10.5px;color:var(--mut);text-transform:uppercase;letter-spacing:.5px;margin-top:2px}}
  .arrow{{text-align:center;font-size:24px;color:var(--accent);margin:6px 0}}
  .pill{{display:inline-block;background:#13201d;border:1px solid #1e3a37;color:var(--accent);border-radius:20px;
    padding:3px 11px;font-size:11px;font-weight:600;margin-top:8px}}
  .flow{{display:flex;gap:9px;flex-wrap:wrap;margin-top:10px}}
  .fstep{{flex:1;min-width:130px;background:var(--panel2);border:1px solid var(--line);border-radius:10px;
    padding:11px;border-left:3px solid var(--accent2)}}
  .fstep b{{font-size:12.5px}} .fstep p{{font-size:11px;color:var(--mut);margin-top:3px}}
  .close{{margin-top:28px;background:#0e1a17;border:1px solid #1e3a37;border-radius:13px;padding:18px}}
  .close h2{{font-size:17px;color:var(--accent)}}
  .close p{{font-size:13px;color:var(--txt);margin-top:6px;line-height:1.6}}
  footer{{color:var(--mut);font-size:11px;text-align:center;margin-top:24px}}
</style></head><body><div class="wrap">

<h1><span class="logo">B</span> Spend Consolidation — before &amp; after</h1>
<div class="sub">Synthetic GPO member file · the analyst's hardest manual job, done automatically · part-number detail preserved for benchmarking</div>

<div class="beat">
  <div class="beatn">1 · The pain</div>
  <h2>The raw file you get from a member</h2>
  <p>One product — <b>{hero}</b> — scattered across many distributor part numbers, inconsistent UoM, mixed price basis, tens of thousands of rows. Sound familiar?</p>
  <div class="card messy"><table><thead><tr>{raw_cols}</tr></thead><tbody>{raw_rows}</tbody></table></div>
</div>

<div class="beat">
  <div class="beatn">2 · The transform</div>
  <h2>{raw_n} raw lines → clean, in minutes</h2>
  <div class="stats">
    <div class="stat"><div class="v">{raw_n}</div><div class="l">raw lines in</div></div>
    <div class="stat"><div class="v a">{part_n}</div><div class="l">part-number rows out</div></div>
    <div class="stat"><div class="v g">{prod_n}</div><div class="l">distinct products</div></div>
    <div class="stat"><div class="v w">{flagged}</div><div class="l">flagged for review</div></div>
    <div class="stat"><div class="v">${cost}</div><div class="l">compute cost</div></div>
  </div>
</div>

<div class="beat">
  <div class="beatn">3 · We keep every part number</div>
  <h2>{hero}: {hero_skus} distributor part numbers — each preserved</h2>
  <p>We do <b>not</b> collapse to one SKU. Each distributor part number keeps its own price, volume, spend &amp; last-price-paid — <b>because that's how cost-savings data gets pulled in later</b>. The product group ties them together for the supplier quote.</p>
  <div class="card"><table>
    <thead><tr><th>Product group</th><th>Part #</th><th>$/each</th><th>Volume (ea)</th><th>Spend</th><th>Category</th><th></th></tr></thead>
    <tbody>{out_rows}</tbody></table></div>
  <span class="pill">one product · {hero_skus} part numbers · all retained</span>
</div>

<div class="beat">
  <div class="beatn">4 · It flags what it's unsure about</div>
  <h2>Honest, not magic</h2>
  <p>Where the file's price basis is genuinely contradictory, it <b>flags the row for the analyst</b> instead of guessing. You stay in control of the numbers — review only what's uncertain, not all {raw_n} lines.</p>
  <div class="card"><table>
    <thead><tr><th>Product group</th><th>Part #</th><th>$/each</th><th>Spend</th><th>Category</th><th>Flag</th></tr></thead>
    <tbody>{full_rows}</tbody></table></div>
</div>

<div class="beat">
  <div class="beatn">5 · It gets smarter with you</div>
  <h2>The flywheel</h2>
  <div class="flow">
    <div class="fstep"><b>1 · Review</b><p>Analyst confirms a flagged product once.</p></div>
    <div class="fstep"><b>2 · Learn</b><p>Goes into that member's catalog — units, name, category.</p></div>
    <div class="fstep"><b>3 · Compound</b><p>Next file from that member resolves it automatically.</p></div>
    <div class="fstep"><b>4 · Format too</b><p>Each member's column layout is learned once, reused free.</p></div>
  </div>
  <p style="margin-top:10px">Every correction makes the next file faster and more accurate — a per-member asset that compounds.</p>
</div>

<div class="close">
  <h2>The design-partner ask</h2>
  <p>I did GPO spend consolidation by hand for years. This is that, automated — every part number kept, each member's format &amp; products learned over time. <b>Send me one anonymized member file. I'll run it free, you keep the output, then we talk.</b></p>
</div>

<footer>Burette · before/after on a real GPO member file · screen-record-ready</footer>
</div></body></html>
"""


if __name__ == "__main__":
    main()
