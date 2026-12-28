"use client";
import { ReactFlow, Background, Controls, MarkerType } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import type { Graph } from "@/lib/api";
import StepNode from "./StepNode";

const nodeTypes = { step: StepNode };

export default function ProcessMap({ graph }: { graph: Graph }) {
  const bnSeq = graph.steps.find((s) => s.is_bottleneck)?.seq;

  const nodes = graph.steps.map((s, i) => ({
    id: String(s.seq),
    type: "step",
    position: { x: 0, y: i * 160 },
    data: {
      seq: s.seq, label: s.label, owner: s.owner,
      tool: s.tool, volume: s.volume, isBottleneck: s.is_bottleneck,
    },
  }));

  const edges = graph.edges.map((e) => {
    const intoBn = e.to_ === bnSeq;
    const hrs = e.avg_wait_s != null ? Math.round(e.avg_wait_s / 3600) : null;
    return {
      id: `${e.frm}-${e.to_}`,
      source: String(e.frm),
      target: String(e.to_),
      label: hrs != null ? `${hrs}h wait` : "",
      animated: intoBn,
      style: { stroke: intoBn ? "#f43f5e" : "#475569", strokeWidth: intoBn ? 2.5 : 1.5 },
      labelStyle: { fill: intoBn ? "#fb7185" : "#94a3b8", fontSize: 11, fontWeight: 600 },
      labelBgStyle: { fill: "#0a0e14" },
      markerEnd: { type: MarkerType.ArrowClosed, color: intoBn ? "#f43f5e" : "#475569" },
    };
  });

  return (
    <div className="h-[600px] rounded-xl border border-slate-800 bg-[#0a0e14]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        proOptions={{ hideAttribution: true }}
      >
        <Background color="#1e293b" gap={20} />
        <Controls className="!bg-slate-800 !border-slate-700" />
      </ReactFlow>
    </div>
  );
}
