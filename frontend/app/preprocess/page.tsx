"use client";
import { useRef, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { UploadCloud, ArrowRight, Inbox } from "lucide-react";

import * as api from "@/lib/api";
import { Button, Card, StatusPill, Spinner } from "@/components/ui";

export default function Preprocess() {
  const qc = useQueryClient();
  const [cid, setCid] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const companies = useQuery({ queryKey: ["companies"], queryFn: api.getCompanies });
  const company = cid || companies.data?.find((c) => c.name.includes("Veridian"))?.id
    || companies.data?.[0]?.id || "";

  const runs = useQuery({
    queryKey: ["runs", company],
    queryFn: () => api.listRuns(company),
    enabled: !!company,
    refetchInterval: (q) =>
      (q.state.data ?? []).some((r) => ["queued", "running"].includes(r.status)) ? 2500 : false,
  });

  const upload = useMutation({
    mutationFn: (file: File) => api.startPreprocess(company, file),
    onSuccess: () => {
      if (fileRef.current) fileRef.current.value = "";
      qc.invalidateQueries({ queryKey: ["runs", company] });
    },
  });

  return (
    <div className="mx-auto max-w-5xl">
      <div className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Pre-processing runs</h1>
        <p className="mt-0.5 text-sm text-neutral-500">
          Upload a member spend file — it&apos;s cleaned, categorized, and routed automatically.
        </p>
      </div>

      <Card className="mb-6 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={company}
            onChange={(e) => setCid(e.target.value)}
            aria-label="Company"
            className="rounded-md border border-neutral-300 bg-white px-3 py-1.5 text-sm"
          >
            {companies.data?.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
          <input
            ref={fileRef}
            type="file"
            accept=".xlsx,.xls,.csv"
            aria-label="Member spend file"
            className="text-sm text-neutral-600 file:mr-3 file:rounded-md file:border file:border-neutral-300 file:bg-white file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-neutral-700 hover:file:bg-neutral-50"
          />
          <Button
            onClick={() => { const f = fileRef.current?.files?.[0]; if (f) upload.mutate(f); }}
            disabled={!company || upload.isPending}
          >
            {upload.isPending ? <Spinner /> : <UploadCloud className="h-4 w-4" />}
            {upload.isPending ? "Uploading" : "Process file"}
          </Button>
          {upload.isError && <span className="text-sm text-rose-600">Upload failed</span>}
        </div>
      </Card>

      <Card className="overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-neutral-200 bg-neutral-50 text-xs font-medium text-neutral-500">
            <tr>
              <th className="px-4 py-2.5 text-left">File</th>
              <th className="px-4 py-2.5 text-left">Status</th>
              <th className="px-4 py-2.5 text-right">Rows</th>
              <th className="px-4 py-2.5 text-right">Flags</th>
              <th className="px-4 py-2.5 text-left">Created</th>
              <th className="px-4 py-2.5"></th>
            </tr>
          </thead>
          <tbody>
            {runs.isLoading && (
              <tr><td colSpan={6} className="px-4 py-10 text-center text-neutral-400">
                <Spinner className="mx-auto" />
              </td></tr>
            )}
            {runs.data?.map((r) => (
              <tr key={r.run_id} className="border-b border-neutral-100 last:border-0 hover:bg-neutral-50">
                <td className="px-4 py-2.5 font-medium text-neutral-800">{r.file ?? "—"}</td>
                <td className="px-4 py-2.5"><StatusPill status={r.status} stage={r.stage} /></td>
                <td className="px-4 py-2.5 text-right tabular-nums text-neutral-600">{r.rows_in?.toLocaleString() ?? "—"}</td>
                <td className="px-4 py-2.5 text-right tabular-nums text-neutral-600">{r.rows_flagged ?? "—"}</td>
                <td className="px-4 py-2.5 text-neutral-500">{new Date(r.created_at).toLocaleString()}</td>
                <td className="px-4 py-2.5 text-right">
                  {r.status === "done" && (
                    <a href={`/preprocess/${r.run_id}`}
                      className="inline-flex items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-700">
                      Review <ArrowRight className="h-3.5 w-3.5" />
                    </a>
                  )}
                </td>
              </tr>
            ))}
            {runs.data?.length === 0 && !runs.isLoading && (
              <tr><td colSpan={6} className="px-4 py-14 text-center text-neutral-400">
                <Inbox className="mx-auto mb-2 h-6 w-6" />
                No runs yet — upload a member file to start.
              </td></tr>
            )}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
