import type { Candidate } from "@/lib/api";

const EFFORT: Record<string, string> = {
  low: "text-emerald-400 border-emerald-800 bg-emerald-950/40",
  medium: "text-amber-400 border-amber-800 bg-amber-950/40",
  high: "text-rose-400 border-rose-800 bg-rose-950/40",
};

export default function CandidateCards({ items }: { items: Candidate[] }) {
  return (
    <div className="space-y-3">
      {items.map((c) => (
        <div key={c.rank} className="rounded-xl border border-slate-800 bg-slate-900 p-4">
          <div className="flex items-center gap-3">
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-slate-800 text-sm font-bold text-teal-300">
              {c.rank}
            </span>
            <h3 className="flex-1 text-sm font-semibold text-slate-100">{c.title}</h3>
            <span
              className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                EFFORT[c.effort] ?? "text-slate-400 border-slate-700"
              }`}
            >
              {c.effort} effort
            </span>
            {c.hours_saved_wk != null && (
              <span className="shrink-0 text-xs font-semibold text-teal-400">
                ~{Math.round(c.hours_saved_wk)}h/wk
              </span>
            )}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-slate-400">{c.rationale}</p>
        </div>
      ))}
    </div>
  );
}
