"use client";
import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, ChevronDown, Download, ArrowLeft, RefreshCw, Check, AlertTriangle, Mail, Sparkles } from "lucide-react";

import * as api from "@/lib/api";
import { Button, Card, StatusPill, Spinner, money } from "@/components/ui";

const SUPPLIERS = ["Fastenal", "Rexel", "Uline", "Staples", "Grainger", "Unassigned"];
const keyOf = (f: api.Flag) => f.product_number || f.product_cluster || "";

export default function RunDetail() {
  const runId = useParams().runId as string;
  const router = useRouter();
  const qc = useQueryClient();

  const runQ = useQuery({
    queryKey: ["run", runId],
    queryFn: () => api.getRun(runId),
    refetchInterval: (q) => (q.state.data?.status === "done" || q.state.data?.status === "failed" ? false : 2000),
  });
  const done = runQ.data?.status === "done";
  const flagsQ = useQuery({ queryKey: ["flags", runId], queryFn: () => api.getFlags(runId), enabled: done });
  const routingQ = useQuery({ queryKey: ["routing", runId], queryFn: () => api.getRouting(runId), enabled: done });
  const filesQ = useQuery({ queryKey: ["files", runId], queryFn: () => api.getFiles(runId), enabled: done });
  const outreachQ = useQuery({ queryKey: ["outreach", runId], queryFn: () => api.getOutreach(runId), enabled: done });

  const [units, setUnits] = useState<Record<string, number>>({});
  const [correctedU, setCorrectedU] = useState<Record<string, number>>({});
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [routeOpen, setRouteOpen] = useState<Record<string, boolean>>({});
  const [routeSel, setRouteSel] = useState<Record<string, string>>({});
  const [savedR, setSavedR] = useState<Record<string, string>>({});
  const [draftEdits, setDraftEdits] = useState<Record<string, { subject: string; body: string }>>({});

  const correctMut = useMutation({ mutationFn: (v: api.Flag & { pack: number }) =>
    api.correctUnits(runId, { product_number: v.product_number, product_cluster: v.product_cluster, units_per_pack: v.pack, category: v.category }) });
  const routeMut = useMutation({ mutationFn: (v: { category: string; supplier: string }) =>
    api.overrideRoute(runId, v) });
  const rerunMut = useMutation({ mutationFn: () => api.rerun(runId),
    onSuccess: (d) => router.push(`/preprocess/${d.run_id}`) });
  const generateOutreachMut = useMutation({
    mutationFn: () => api.generateOutreach(runId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outreach", runId] }),
  });
  const saveDraftMut = useMutation({
    mutationFn: (v: { id: string; subject: string; body: string }) =>
      api.updateOutreach(runId, v.id, { subject: v.subject, body: v.body }),
  });
  const approveDraftMut = useMutation({
    mutationFn: (id: string) => api.approveOutreach(runId, id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outreach", runId] }),
  });

  const flags = flagsQ.data?.flagged ?? [];
  const packOf = (k: string, f: api.Flag) => units[k] ?? f.units_per_uom ?? 1;
  const remaining = flags.filter((f) => !(keyOf(f) in correctedU)).length;
  const corrections = Object.keys(correctedU).length + Object.keys(savedR).length;

  async function confirmUnits(f: api.Flag) {
    const k = keyOf(f); if (!k) return;
    await correctMut.mutateAsync({ ...f, pack: packOf(k, f) });
    setCorrectedU((c) => ({ ...c, [k]: packOf(k, f) }));
  }
  async function saveRoute(cat: string, sup: string) {
    await routeMut.mutateAsync({ category: cat, supplier: sup });
    setSavedR((s) => ({ ...s, [cat]: sup }));
  }

  return (
    <div className="mx-auto max-w-5xl">
      <div className="mb-5 flex items-center gap-3">
        <Link href="/preprocess" aria-label="Back to runs" className="text-neutral-400 hover:text-neutral-700"><ArrowLeft className="h-4 w-4" /></Link>
        <div className="flex-1">
          <h1 className="text-lg font-semibold tracking-tight">{runQ.data?.file ?? "Run"}</h1>
          <p className="text-xs text-neutral-500">Verify flags, routing &amp; outreach → re-run → download</p>
        </div>
        {runQ.data && <StatusPill status={runQ.data.status} stage={runQ.data.stage} />}
      </div>

      {runQ.data && !done && (
        <Card className="p-4 text-sm text-neutral-600">
          {runQ.data.status === "failed"
            ? <span className="flex items-center gap-2 text-rose-600"><AlertTriangle className="h-4 w-4" /> {runQ.data.error}</span>
            : <span className="flex items-center gap-2"><Spinner /> Processing… {runQ.data.stage}</span>}
        </Card>
      )}

      {done && (
        <>
          {/* stats + re-run */}
          <Card className="mb-5 flex flex-wrap items-center gap-6 p-4">
            <Stat label="raw lines" value={runQ.data?.rows_in?.toLocaleString()} />
            <Stat label="products" value={runQ.data?.stats?.distinct_products} accent />
            <Stat label="verticals" value={routingQ.data?.routing.length} />
            <Stat label="flags to verify" value={remaining} amber />
            <span className="text-xs text-neutral-400">
              one approver per vertical, not an analyst — agents clean, route &amp; draft outreach
            </span>
            <div className="ml-auto">
              <Button onClick={() => rerunMut.mutate()} disabled={rerunMut.isPending}>
                {rerunMut.isPending ? <Spinner /> : <RefreshCw className="h-4 w-4" />}
                Apply {corrections} corrections &amp; re-run
              </Button>
            </div>
          </Card>

          {/* 1. FLAGS */}
          <Section n={1} title="Verify flagged products" />
          <Card className="mb-6 overflow-hidden">
            <table className="w-full text-sm">
              <Thead cols={["Product", "Part #", "Category", "$/each", "Flag", "Units/pack"]} />
              <tbody>
                {flags.map((f, i) => {
                  const k = keyOf(f);
                  return (
                    <FlagRow key={i} f={f} done={k in correctedU} pack={packOf(k, f)}
                      open={expanded[k]} corrected={correctedU[k]} busy={correctMut.isPending}
                      onToggle={() => setExpanded((e) => ({ ...e, [k]: !e[k] }))}
                      onUnits={(v) => setUnits((u) => ({ ...u, [k]: v }))}
                      onConfirm={() => confirmUnits(f)} />
                  );
                })}
                {flags.length === 0 && <tr><td colSpan={6} className="px-4 py-6 text-center text-neutral-400">No flags — clean run.</td></tr>}
              </tbody>
            </table>
          </Card>

          {/* 2. ROUTING */}
          <Section n={2} title="Review routing (category → supplier)" />
          <Card className="mb-6 overflow-hidden">
            <table className="w-full text-sm">
              <Thead cols={["Category", "Spend", "Supplier", ""]} align={["left", "right", "left", "right"]} />
              <tbody>
                {routingQ.data?.routing.map((r, i) => (
                  <RouteCategoryRow key={i} r={r} open={routeOpen[r.category]}
                    supplier={routeSel[r.category] ?? r.supplier}
                    saved={savedR[r.category] === (routeSel[r.category] ?? r.supplier)}
                    busy={routeMut.isPending}
                    onToggle={() => setRouteOpen((s) => ({ ...s, [r.category]: !s[r.category] }))}
                    onSupplier={(v) => setRouteSel((s) => ({ ...s, [r.category]: v }))}
                    onSave={() => saveRoute(r.category, routeSel[r.category] ?? r.supplier)} />
                ))}
              </tbody>
            </table>
          </Card>

          {/* 3. SUPPLIER OUTREACH */}
          <Section n={3} title="Draft & approve supplier outreach" />
          <Card className="mb-6 p-4">
            <div className="mb-3 flex items-center justify-between">
              <p className="text-xs text-neutral-500">
                One email per supplier, drafted from this run&apos;s real spend — the
                approver edits and signs off, agents wrote the first pass.
              </p>
              <Button
                variant="outline"
                onClick={() => generateOutreachMut.mutate()}
                disabled={generateOutreachMut.isPending}
              >
                {generateOutreachMut.isPending ? <Spinner /> : <Sparkles className="h-4 w-4" />}
                {outreachQ.data?.drafts.length ? "Redraft emails" : "Draft outreach emails"}
              </Button>
            </div>
            {!outreachQ.data?.drafts.length && !generateOutreachMut.isPending && (
              <p className="py-6 text-center text-sm text-neutral-400">
                No drafts yet — click &ldquo;Draft outreach emails&rdquo;.
              </p>
            )}
            <div className="flex flex-col gap-3">
              {outreachQ.data?.drafts.map((d) => (
                <OutreachCard
                  key={d.id}
                  d={d}
                  edit={draftEdits[d.id] ?? { subject: d.subject, body: d.body }}
                  onChange={(v) => setDraftEdits((e) => ({ ...e, [d.id]: v }))}
                  onBlurSave={() => {
                    const v = draftEdits[d.id];
                    if (v) saveDraftMut.mutate({ id: d.id, subject: v.subject, body: v.body });
                  }}
                  onApprove={() => approveDraftMut.mutate(d.id)}
                  busy={approveDraftMut.isPending}
                />
              ))}
            </div>
          </Card>

          {/* 4. DOWNLOAD */}
          <Section n={4} title="Download & finish in Excel" />
          <Card className="flex flex-wrap gap-3 p-4">
            {filesQ.data?.working_file && (
              <a href={api.downloadUrl(runId, filesQ.data.working_file)} download>
                <Button><Download className="h-4 w-4" /> Working file</Button>
              </a>
            )}
            {filesQ.data?.targets.map((t) => (
              <a key={t} href={api.downloadUrl(runId, t)} download>
                <Button variant="outline"><Download className="h-4 w-4" /> {t.replace("target_file_", "").replace(".xlsx", "")}</Button>
              </a>
            ))}
          </Card>
        </>
      )}
    </div>
  );
}

function Stat({ label, value, accent, amber }: { label: string; value?: number | string; accent?: boolean; amber?: boolean }) {
  return (
    <div>
      <div className={`text-xl font-semibold ${accent ? "text-indigo-600" : amber ? "text-amber-600" : "text-neutral-900"}`}>{value ?? "—"}</div>
      <div className="text-xs text-neutral-500">{label}</div>
    </div>
  );
}
function Section({ n, title }: { n: number; title: string }) {
  return <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-neutral-400">{n} · {title}</h2>;
}
function Thead({ cols, align }: { cols: string[]; align?: string[] }) {
  return (
    <thead className="border-b border-neutral-200 bg-neutral-50 text-xs font-medium text-neutral-500">
      <tr>{cols.map((c, i) => <th key={i} className={`px-4 py-2.5 text-${align?.[i] ?? "left"}`}>{c}</th>)}</tr>
    </thead>
  );
}

function FlagRow({ f, done, pack, open, corrected, busy, onToggle, onUnits, onConfirm }: {
  f: api.Flag; done: boolean; pack: number; open: boolean; corrected?: number;
  busy: boolean; onToggle: () => void; onUnits: (v: number) => void; onConfirm: () => void;
}) {
  const cl = f.conflict_lines;
  return (
    <>
      <tr className={`border-b border-neutral-100 ${!done ? "bg-amber-50/40" : ""}`}>
        <td className="px-4 py-2.5 font-medium text-neutral-800">
          <button onClick={onToggle} aria-label={open ? "Collapse price bases" : "Expand price bases"}
            aria-expanded={open} className="mr-1.5 align-middle text-neutral-400 hover:text-neutral-700">
            {open ? <ChevronDown className="inline h-3.5 w-3.5" /> : <ChevronRight className="inline h-3.5 w-3.5" />}
          </button>
          {f.product_group}
          {cl.length > 0 && <span className="ml-2 text-[11px] font-normal text-neutral-400">{cl.length} price bases</span>}
        </td>
        <td className="px-4 py-2.5 font-mono text-xs text-neutral-500">{f.product_number ?? "—"}</td>
        <td className="px-4 py-2.5 text-neutral-600">{f.category}</td>
        <td className="px-4 py-2.5 text-right tabular-nums text-neutral-700">{f.unit_price_each != null ? `$${f.unit_price_each.toFixed(2)}` : "—"}</td>
        <td className="px-4 py-2.5 text-xs text-amber-700">{f.flag}</td>
        <td className="px-4 py-2.5">
          {done ? <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-600"><Check className="h-3.5 w-3.5" /> saved ({corrected})</span> : (
            <div className="flex items-center gap-2">
              <input type="number" value={pack} onChange={(e) => onUnits(Number(e.target.value))}
                aria-label="Units per pack"
                className="w-20 rounded-md border border-neutral-300 px-2 py-1 text-xs" />
              <Button onClick={onConfirm} disabled={busy} className="px-2.5 py-1 text-xs">Confirm</Button>
            </div>
          )}
        </td>
      </tr>
      {open && (
        <tr className="bg-neutral-50/70">
          <td colSpan={6} className="px-10 py-3">
            <div className="mb-2 text-[11px] text-neutral-500">
              Conflicting price bases — set <b>units/pack</b> so the pack-priced rows (high $) collapse to match the per-each rows (low $):
            </div>
            <table className="text-xs">
              <thead className="text-neutral-400">
                <tr>
                  <th className="pr-8 text-left font-medium">UoM</th>
                  <th className="pr-8 text-right font-medium">Unit price (file)</th>
                  <th className="pr-8 text-right font-medium">Lines</th>
                  <th className="pr-8 text-right font-medium">Qty</th>
                  <th className="text-right font-medium text-emerald-600">÷ pack ({pack}) = per-each</th>
                </tr>
              </thead>
              <tbody>
                {cl.map((c, j) => (
                  <tr key={j}>
                    <td className="pr-8 text-neutral-700">{c.uom}</td>
                    <td className="pr-8 text-right tabular-nums text-neutral-700">${c.unit_price.toFixed(2)}</td>
                    <td className="pr-8 text-right tabular-nums text-neutral-400">{c.lines}</td>
                    <td className="pr-8 text-right tabular-nums text-neutral-400">{c.qty.toLocaleString()}</td>
                    <td className="text-right tabular-nums font-medium text-emerald-600">${(c.unit_price / (pack || 1)).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </td>
        </tr>
      )}
    </>
  );
}

function RouteCategoryRow({ r, open, supplier, saved, busy, onToggle, onSupplier, onSave }: {
  r: api.RouteRow; open: boolean; supplier: string; saved: boolean; busy: boolean;
  onToggle: () => void; onSupplier: (v: string) => void; onSave: () => void;
}) {
  return (
    <>
      <tr className={`border-b border-neutral-100 ${r.unassigned ? "bg-amber-50/40" : ""}`}>
        <td className="px-4 py-2.5 font-medium text-neutral-800">
          <button onClick={onToggle} aria-label={open ? "Collapse category products" : "Expand category products"}
            aria-expanded={open} className="mr-1.5 align-middle text-neutral-400 hover:text-neutral-700">
            {open ? <ChevronDown className="inline h-3.5 w-3.5" /> : <ChevronRight className="inline h-3.5 w-3.5" />}
          </button>
          {r.category}
          {r.unassigned && <span className="ml-2 text-[11px] font-normal text-amber-600">unassigned</span>}
          <span className="ml-2 text-[11px] font-normal text-neutral-400">{r.product_count} products</span>
        </td>
        <td className="px-4 py-2.5 text-right tabular-nums text-neutral-600">{money(r.spend)}</td>
        <td className="px-4 py-2.5">
          <select value={supplier} onChange={(e) => onSupplier(e.target.value)}
            aria-label={`Supplier for ${r.category}`}
            className="rounded-md border border-neutral-300 bg-white px-2 py-1 text-xs">
            {SUPPLIERS.map((s) => <option key={s}>{s}</option>)}
          </select>
        </td>
        <td className="px-4 py-2.5 text-right">
          {saved ? <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-600"><Check className="h-3.5 w-3.5" /> saved</span>
            : <Button onClick={onSave} disabled={busy} className="px-2.5 py-1 text-xs">Save</Button>}
        </td>
      </tr>
      {open && (
        <tr className="bg-neutral-50/70">
          <td colSpan={4} className="px-10 py-3">
            <div className="mb-2 text-[11px] text-neutral-500">
              Products in <b>{r.category}</b>, by spend — the top <b className="text-emerald-600">{r.top80_count}</b> make up ~80% of spend.
              Check the big items belong here before routing to <b>{supplier}</b>.
            </div>
            <table className="text-xs">
              <thead className="text-neutral-400"><tr>
                <th className="pr-8 text-left font-medium">Product</th>
                <th className="pr-8 text-left font-medium">Part #</th>
                <th className="text-right font-medium">Spend</th>
              </tr></thead>
              <tbody>
                {r.products.map((p, j) => (
                  <tr key={j} className={j + 1 === r.top80_count ? "border-b-2 border-emerald-300" : ""}>
                    <td className={`pr-8 ${j < r.top80_count ? "text-neutral-800" : "text-neutral-400"}`}>{p.product_group}</td>
                    <td className="pr-8 font-mono text-neutral-500">{p.product_number ?? "—"}</td>
                    <td className={`text-right tabular-nums ${j < r.top80_count ? "text-neutral-700" : "text-neutral-400"}`}>{money(p.spend)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {r.product_count > r.products.length && (
              <div className="mt-1 text-[10px] text-neutral-400">…{r.product_count - r.products.length} more below the top 80%</div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

function OutreachCard({ d, edit, onChange, onBlurSave, onApprove, busy }: {
  d: api.OutreachDraft; edit: { subject: string; body: string };
  onChange: (v: { subject: string; body: string }) => void;
  onBlurSave: () => void; onApprove: () => void; busy: boolean;
}) {
  const approved = d.status === "approved";
  return (
    <div className={`rounded-lg border p-3.5 ${approved ? "border-emerald-200 bg-emerald-50/40" : "border-neutral-200"}`}>
      <div className="mb-2 flex items-center gap-3">
        <Mail className="h-4 w-4 shrink-0 text-neutral-400" aria-hidden="true" />
        <span className="font-medium text-neutral-800">{d.supplier}</span>
        <span className="text-xs text-neutral-400">
          {d.product_count} products · {money(d.spend)}
        </span>
        <span className="ml-auto">
          {approved ? (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-600">
              <Check className="h-3.5 w-3.5" /> approved — ready to send
            </span>
          ) : (
            <Button onClick={onApprove} disabled={busy} className="px-2.5 py-1 text-xs">Approve</Button>
          )}
        </span>
      </div>
      <label className="mb-1 block text-[11px] font-medium text-neutral-500" htmlFor={`subject-${d.id}`}>
        Subject
      </label>
      <input
        id={`subject-${d.id}`}
        type="text"
        value={edit.subject}
        disabled={approved}
        onChange={(e) => onChange({ ...edit, subject: e.target.value })}
        onBlur={onBlurSave}
        className="mb-2 w-full rounded-md border border-neutral-300 px-2.5 py-1.5 text-sm disabled:bg-neutral-50 disabled:text-neutral-500"
      />
      <label className="mb-1 block text-[11px] font-medium text-neutral-500" htmlFor={`body-${d.id}`}>
        Body
      </label>
      <textarea
        id={`body-${d.id}`}
        value={edit.body}
        disabled={approved}
        onChange={(e) => onChange({ ...edit, body: e.target.value })}
        onBlur={onBlurSave}
        rows={5}
        className="w-full resize-y rounded-md border border-neutral-300 px-2.5 py-1.5 text-sm leading-relaxed disabled:bg-neutral-50 disabled:text-neutral-500"
      />
    </div>
  );
}
