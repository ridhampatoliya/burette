// Burette API client.
const BASE = process.env.NEXT_PUBLIC_API ?? "http://localhost:8000";

export type Company = { id: string; name: string; plan: string };
export type Step = {
  seq: number; label: string; tool: string | null; volume: number | null;
  avg_duration_s: number | null; is_bottleneck: boolean; owner: string | null;
};
export type Edge = { frm: number; to_: number; avg_wait_s: number | null };
export type Graph = {
  process: { id: string; name: string; confidence: number };
  steps: Step[]; edges: Edge[];
};
export type Candidate = {
  rank: number; title: string; rationale: string;
  hours_saved_wk: number | null; effort: string; status: string;
};

async function j(r: Response) {
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

export const getCompanies = (): Promise<Company[]> =>
  fetch(`${BASE}/companies`).then(j);
export const discover = (id: string) =>
  fetch(`${BASE}/companies/${id}/discover`, { method: "POST" }).then(j);
export const getProcess = (id: string): Promise<Graph> =>
  fetch(`${BASE}/companies/${id}/process`).then(j);
export const analyze = (id: string) =>
  fetch(`${BASE}/companies/${id}/analyze`, { method: "POST" }).then(j);
export const getCandidates = (id: string): Promise<Candidate[]> =>
  fetch(`${BASE}/companies/${id}/candidates`).then(j);

// ── Pre-processing runs (the approver web app) ──
export type PreRun = {
  run_id: string; status: string; stage: string | null; file: string | null;
  rows_in: number | null; rows_flagged: number | null; cost_usd: number | null;
  has_working_file: boolean; target_count: number; error: string | null;
  created_at: string;
};
export type PreRunDetail = PreRun & { stats: Record<string, number> | null };
export type ConflictLine = { uom: string; unit_price: number; lines: number; qty: number };
export type Flag = {
  product_group: string; product_number: string | null; product_cluster: string | null;
  category: string; units_per_uom: number | null; unit_price_each: number | null;
  total_spend: number | null; flag: string; conflict_lines: ConflictLine[];
};
export type CatProduct = { product_group: string; product_number: string | null; spend: number };
export type RouteRow = {
  category: string; supplier: string; spend: number; unassigned: boolean;
  product_count: number; top80_count: number; products: CatProduct[];
};

export const startPreprocess = (companyId: string, file: File): Promise<{ run_id: string }> => {
  const fd = new FormData();
  fd.append("file", file);
  return fetch(`${BASE}/companies/${companyId}/preprocess`, { method: "POST", body: fd }).then(j);
};
export const listRuns = (companyId: string): Promise<PreRun[]> =>
  fetch(`${BASE}/companies/${companyId}/preprocess/runs`).then(j);
export const getRun = (runId: string): Promise<PreRunDetail> =>
  fetch(`${BASE}/preprocess/runs/${runId}`).then(j);
export const getFlags = (runId: string): Promise<{ flagged: Flag[]; count: number }> =>
  fetch(`${BASE}/preprocess/runs/${runId}/flags`).then(j);
export const correctUnits = (
  runId: string,
  body: { product_number?: string | null; product_cluster?: string | null; units_per_pack: number; category?: string },
) => fetch(`${BASE}/preprocess/runs/${runId}/correct`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
}).then(j);
export const getRouting = (runId: string): Promise<{ routing: RouteRow[] }> =>
  fetch(`${BASE}/preprocess/runs/${runId}/routing`).then(j);
export const overrideRoute = (runId: string, body: { category: string; supplier: string }) =>
  fetch(`${BASE}/preprocess/runs/${runId}/routing`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  }).then(j);
export const rerun = (runId: string): Promise<{ run_id: string }> =>
  fetch(`${BASE}/preprocess/runs/${runId}/rerun`, { method: "POST" }).then(j);
export const getFiles = (runId: string): Promise<{ working_file: string | null; targets: string[] }> =>
  fetch(`${BASE}/preprocess/runs/${runId}/files`).then(j);
export const downloadUrl = (runId: string, name: string) =>
  `${BASE}/preprocess/runs/${runId}/download/${encodeURIComponent(name)}`;

// ── Supplier outreach (agent drafts the email that goes with the target file) ──
export type OutreachDraft = {
  id: string; run_id: string; supplier: string; product_count: number;
  spend: number; subject: string; body: string; status: "draft" | "approved";
  created_at: string; approved_at: string | null;
};

export const generateOutreach = (runId: string): Promise<{ drafts: OutreachDraft[]; cost_usd: number }> =>
  fetch(`${BASE}/preprocess/runs/${runId}/outreach`, { method: "POST" }).then(j);
export const getOutreach = (runId: string): Promise<{ drafts: OutreachDraft[] }> =>
  fetch(`${BASE}/preprocess/runs/${runId}/outreach`).then(j);
export const updateOutreach = (
  runId: string, draftId: string, body: { subject?: string; body?: string },
): Promise<OutreachDraft> =>
  fetch(`${BASE}/preprocess/runs/${runId}/outreach/${draftId}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  }).then(j);
export const approveOutreach = (runId: string, draftId: string): Promise<OutreachDraft> =>
  fetch(`${BASE}/preprocess/runs/${runId}/outreach/${draftId}/approve`, { method: "POST" }).then(j);
