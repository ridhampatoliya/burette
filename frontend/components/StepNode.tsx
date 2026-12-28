import { Handle, Position } from "@xyflow/react";

type Data = {
  seq: number; label: string; owner: string | null;
  tool: string | null; volume: number | null; isBottleneck: boolean;
};

export default function StepNode({ data }: { data: Data }) {
  const bn = data.isBottleneck;
  return (
    <div
      className={`w-64 rounded-xl border px-4 py-3 ${
        bn
          ? "border-rose-500 bg-rose-950/30 shadow-[0_0_0_1px_rgb(244,63,94)]"
          : "border-slate-700 bg-slate-900"
      }`}
    >
      <Handle type="target" position={Position.Top} className="!bg-slate-500" />
      <div className="text-[10px] uppercase tracking-wider text-slate-500">
        Step {data.seq}{bn && <span className="text-rose-400"> · bottleneck</span>}
      </div>
      <div className="mt-0.5 text-sm font-semibold text-slate-100">{data.label}</div>
      <div className="mt-1 text-xs text-slate-400">
        {data.owner ?? "?"} · {data.tool ?? "-"}
      </div>
      <div className="mt-1 text-[11px] text-slate-500">volume {data.volume ?? "-"}</div>
      <Handle type="source" position={Position.Bottom} className="!bg-slate-500" />
    </div>
  );
}
