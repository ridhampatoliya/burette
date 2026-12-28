"""Generate a standalone HTML view of the latest execution run, with download
buttons for the actual synthetic input + delivered output files.

Run:  python -m scripts.run_execution   (produces a run)
      python -m scripts.gen_execution_html   (renders it)

Writes ../execution_workflow.html (repo root).
"""
import asyncio
import json
from pathlib import Path

import asyncpg

from app.config import settings

OUT = Path(__file__).resolve().parents[2] / "execution_workflow.html"


async def latest_run() -> dict:
    conn = await asyncpg.connect(settings.database_url)
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads,
                              schema="pg_catalog")
    try:
        row = await conn.fetchrow(
            """SELECT e.automation, e.status, e.rows_in, e.rows_flagged,
                      e.input, e.output, e.cost_usd, e.approved_by, c.name AS company
               FROM execution_run e LEFT JOIN company c ON c.id = e.company_id
               ORDER BY e.created_at DESC LIMIT 1"""
        )
        return dict(row) if row else None
    finally:
        await conn.close()


def build_html(run: dict) -> str:
    raw = run["input"]
    out = run["output"]
    rows = out["rows"]
    data_js = json.dumps({"raw": raw, "cleaned": rows}, ensure_ascii=False)

    body_rows = "\n".join(
        f"""<tr class="{'flagged' if r.get('flag') else ''}">
          <td class="mut">{_esc(r['raw_description'])}</td>
          <td><b>{_esc(r['product_name'])}</b></td>
          <td class="c">{r['uom']}</td>
          <td class="c"><span class="src {r['uom_source']}">{r['uom_source'].replace('_',' ')}</span></td>
          <td class="r">{r['unit_price']:.2f}</td>
          <td class="r">{r['annual_spend']:,.0f}</td>
          <td>{_esc(r['category'])}</td>
          <td class="flag">{_esc(r.get('flag') or '')}</td>
        </tr>"""
        for r in rows
    )

    return _TEMPLATE.format(
        company=_esc(run["company"]), automation=_esc(run["automation"]),
        status=run["status"], rows_in=run["rows_in"], rows_flagged=run["rows_flagged"],
        clean=run["rows_in"] - run["rows_flagged"], cost=f"{float(run['cost_usd']):.4f}",
        approved_by=_esc(run.get("approved_by") or "—"),
        summary=_esc(out.get("summary", "")), body_rows=body_rows, data_js=data_js,
    )


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Burette — Execution Workflow</title>
<style>
  :root{{--bg:#0a0e14;--panel:#121823;--panel2:#1a2130;--line:#2a3346;--txt:#e6edf3;
    --mut:#8b97a8;--accent:#5eead4;--accent2:#a78bfa;--warn:#fbbf24;--rose:#f43f5e;--back:#34d399}}
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{background:radial-gradient(1200px 600px at 70% -10%,#16202e 0%,var(--bg) 60%);
    color:var(--txt);font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:28px}}
  .wrap{{max-width:1180px;margin:0 auto}}
  h1{{font-size:24px;display:flex;align-items:center;gap:12px;letter-spacing:-.5px}}
  .logo{{width:34px;height:34px;border-radius:9px;background:linear-gradient(135deg,var(--accent),var(--accent2));
    display:grid;place-items:center;font-weight:800;color:#0a0e14;font-size:18px}}
  .sub{{color:var(--mut);font-size:13px;margin-top:6px}}
  .card{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px;margin-top:18px}}
  h2{{font-size:12px;text-transform:uppercase;letter-spacing:1.2px;color:var(--mut);margin-bottom:14px;font-weight:600}}
  /* workflow */
  .flow{{display:flex;gap:10px;flex-wrap:wrap}}
  .stage{{flex:1;min-width:150px;background:var(--panel2);border:1px solid var(--line);border-radius:11px;
    padding:13px;border-top:3px solid var(--accent2);position:relative}}
  .stage .n{{font-size:10px;text-transform:uppercase;letter-spacing:.5px;color:var(--mut)}}
  .stage h3{{font-size:13px;margin:4px 0 5px}}
  .stage p{{font-size:11.5px;color:var(--mut);line-height:1.45}}
  .stage.gate{{border-top-color:var(--warn)}} .stage.done{{border-top-color:var(--back)}}
  .stage .chk{{position:absolute;top:11px;right:12px;font-size:13px}}
  /* stats */
  .stats{{display:flex;gap:22px;flex-wrap:wrap;margin-top:4px}}
  .stat .v{{font-size:22px;font-weight:700}}
  .stat .l{{font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.5px}}
  .stat .v.flag{{color:var(--warn)}} .stat .v.ok{{color:var(--back)}}
  /* downloads */
  .dl{{display:flex;gap:9px;flex-wrap:wrap}}
  .dl button{{background:var(--panel2);border:1px solid var(--line);color:var(--txt);border-radius:9px;
    padding:9px 13px;font-size:12.5px;cursor:pointer;font-weight:600;display:flex;align-items:center;gap:7px}}
  .dl button:hover{{border-color:var(--accent);background:#202a3a}}
  .dl .ico{{color:var(--accent)}}
  .dl .raw .ico{{color:var(--mut)}}
  /* table */
  .tbl{{width:100%;border-collapse:collapse;font-size:12px;margin-top:4px}}
  .tbl th{{text-align:left;color:var(--mut);font-size:10px;text-transform:uppercase;letter-spacing:.5px;
    padding:7px 8px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--panel)}}
  .tbl td{{padding:7px 8px;border-bottom:1px solid var(--panel2);vertical-align:top}}
  .tbl td.c{{text-align:center}} .tbl td.r{{text-align:right;font-variant-numeric:tabular-nums}}
  .tbl td.mut{{color:var(--mut)}} .tbl tr.flagged{{background:#1e160a}}
  .tbl td.flag{{color:var(--warn);font-size:11px}}
  .src{{font-size:10px;padding:1px 6px;border-radius:5px;border:1px solid var(--line)}}
  .src.provided{{color:var(--back);border-color:#13351f}}
  .src.from_description{{color:var(--accent);border-color:#1e3a37}}
  .src.inferred{{color:var(--warn);border-color:#3a2e10}}
  .pill{{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.5px;padding:3px 9px;border-radius:20px}}
  .pill.approved{{background:#13351f;color:var(--back)}}
  .summary{{font-size:12.5px;color:var(--mut);line-height:1.6;background:var(--panel2);border:1px solid var(--line);
    border-radius:10px;padding:12px 14px;margin-top:6px}}
  .tblscroll{{max-height:520px;overflow:auto;border:1px solid var(--line);border-radius:10px}}
  footer{{color:var(--mut);font-size:11.5px;text-align:center;margin-top:22px}}
</style></head>
<body><div class="wrap">
  <h1><span class="logo">B</span> Execution Workflow</h1>
  <div class="sub">{automation} · {company} · this is the agent <b>doing the work</b>, not suggesting it</div>

  <div class="card"><h2>Workflow</h2>
    <div class="flow">
      <div class="stage"><div class="n">1 · Input</div><h3>Messy file received</h3>
        <p>{rows_in} raw procurement lines — UoMs missing/buried, mixed price formats, part numbers.</p></div>
      <div class="stage"><div class="n">2 · Execute</div><h3>Agent normalizes</h3>
        <p>Parses UoMs, cleans prices, computes spend, categorizes — the analyst's manual work.</p></div>
      <div class="stage gate"><div class="n">3 · Guardrail</div><h3>Flags for review</h3>
        <p>{rows_flagged} rows flagged (inferred UoMs, non-USD, ambiguous) — conservative, never silent.</p></div>
      <div class="stage gate"><div class="n">4 · Human gate</div><h3>Analyst approves</h3>
        <p>Nothing delivered until a human signs off. Approved by {approved_by}.</p></div>
      <div class="stage done"><div class="n">5 · Delivered</div><h3>Clean file out <span class="chk">✅</span></h3>
        <p>Status <span class="pill approved">{status}</span> — hours of work in one pass.</p></div>
    </div>
  </div>

  <div class="card"><h2>Result</h2>
    <div class="stats">
      <div class="stat"><div class="v">{rows_in}</div><div class="l">rows in</div></div>
      <div class="stat"><div class="v ok">{clean}</div><div class="l">clean</div></div>
      <div class="stat"><div class="v flag">{rows_flagged}</div><div class="l">flagged</div></div>
      <div class="stat"><div class="v">${cost}</div><div class="l">cost</div></div>
    </div>
    <div class="summary">{summary}</div>
  </div>

  <div class="card"><h2>Download the actual files (synthetic validation data)</h2>
    <div class="dl">
      <button class="raw" onclick="dl('raw','csv')"><span class="ico">⬇</span> Raw input · CSV</button>
      <button class="raw" onclick="dl('raw','json')"><span class="ico">⬇</span> Raw input · JSON</button>
      <button onclick="dl('cleaned','csv')"><span class="ico">⬇</span> Cleaned output · CSV</button>
      <button onclick="dl('cleaned','json')"><span class="ico">⬇</span> Cleaned output · JSON</button>
      <button onclick="dlFlagged()"><span class="ico">⬇</span> Flagged-only · CSV</button>
    </div>
  </div>

  <div class="card"><h2>Before → After ({rows_in} lines · flagged rows highlighted)</h2>
    <div class="tblscroll"><table class="tbl">
      <thead><tr><th>Raw description (input)</th><th>Product (cleaned)</th><th>UoM</th><th>UoM source</th>
        <th>Unit $</th><th>Annual spend</th><th>Category</th><th>Flag</th></tr></thead>
      <tbody>{body_rows}</tbody>
    </table></div>
  </div>

  <footer>Burette execution proof · data embedded below · open in any browser</footer>
</div>
<script>
const DATA = {data_js};
function toCSV(arr){{
  if(!arr.length) return '';
  const keys=[...new Set(arr.flatMap(o=>Object.keys(o)))];
  const esc=v=>{{v=(v==null?'':String(v)); return /[",\\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;}};
  return keys.join(',')+'\\n'+arr.map(o=>keys.map(k=>esc(o[k])).join(',')).join('\\n');
}}
function save(name, text, type){{
  const b=new Blob([text],{{type}}); const u=URL.createObjectURL(b);
  const a=document.createElement('a'); a.href=u; a.download=name; a.click(); URL.revokeObjectURL(u);
}}
function dl(which, fmt){{
  const arr=DATA[which]; const base=which==='raw'?'raw_procurement_input':'cleaned_output';
  if(fmt==='json') save(base+'.json', JSON.stringify(arr,null,2), 'application/json');
  else save(base+'.csv', toCSV(arr), 'text/csv');
}}
function dlFlagged(){{
  const f=DATA.cleaned.filter(r=>r.flag); save('flagged_for_review.csv', toCSV(f), 'text/csv');
}}
</script>
</body></html>
"""


async def main() -> None:
    run = await latest_run()
    if not run:
        print("No execution run found — run: python -m scripts.run_execution")
        return
    OUT.write_text(build_html(run))
    print(f"Wrote {OUT}")
    print(f"  {run['automation']} · {run['rows_in']} rows · {run['rows_flagged']} flagged · {run['status']}")


if __name__ == "__main__":
    asyncio.run(main())
