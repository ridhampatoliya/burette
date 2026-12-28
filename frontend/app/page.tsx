"use client";
import { useEffect, useState } from "react";

import * as api from "@/lib/api";
import ProcessMap from "@/components/ProcessMap";
import CandidateCards from "@/components/CandidateCards";
import { Button, Card, Spinner } from "@/components/ui";

export default function Home() {
  const [companies, setCompanies] = useState<api.Company[]>([]);
  const [cid, setCid] = useState("");
  const [graph, setGraph] = useState<api.Graph | null>(null);
  const [cands, setCands] = useState<api.Candidate[]>([]);
  const [busy, setBusy] = useState("");

  useEffect(() => {
    api.getCompanies().then((cs) => {
      setCompanies(cs);
      if (cs[0]) setCid(cs[0].id);
    });
  }, []);

  useEffect(() => {
    if (!cid) return;
    api.getProcess(cid).then(setGraph).catch(() => setGraph(null));
    api.getCandidates(cid).then(setCands).catch(() => setCands([]));
  }, [cid]);

  async function runDiscover() {
    setBusy("discover");
    try {
      await api.discover(cid);
      setGraph(await api.getProcess(cid));
    } finally {
      setBusy("");
    }
  }

  async function runAnalyze() {
    setBusy("analyze");
    try {
      await api.analyze(cid);
      setCands(await api.getCandidates(cid));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="mx-auto max-w-6xl">
      <div className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Discovery</h1>
        <p className="mt-0.5 text-sm text-neutral-500">
          Map the process, find the stall, surface what to automate.
        </p>
      </div>

      <Card className="mb-6 flex flex-wrap items-center gap-3 p-4">
        <select
          value={cid}
          onChange={(e) => setCid(e.target.value)}
          aria-label="Company"
          className="rounded-md border border-neutral-300 bg-white px-3 py-1.5 text-sm"
        >
          {companies.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        <Button onClick={runDiscover} disabled={!cid || busy !== ""}>
          {busy === "discover" && <Spinner />}
          {busy === "discover" ? "Discovering…" : "Run discovery"}
        </Button>
        <Button
          variant="outline"
          onClick={runAnalyze}
          disabled={!cid || !graph || busy !== ""}
        >
          {busy === "analyze" && <Spinner />}
          {busy === "analyze" ? "Analyzing…" : "Find automations"}
        </Button>
        {graph && (
          <span className="ml-auto text-xs text-neutral-500">
            {graph.process.name} · confidence {(graph.process.confidence * 100).toFixed(0)}%
          </span>
        )}
      </Card>

      <section className="mb-8">
        <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-neutral-400">
          Process map
        </h2>
        {graph ? (
          <ProcessMap graph={graph} />
        ) : (
          <Card className="grid h-[300px] place-items-center border-dashed text-sm text-neutral-400">
            No process yet — click &ldquo;Run discovery&rdquo;.
          </Card>
        )}
      </section>

      <section>
        <h2 className="mb-2 text-xs font-semibold uppercase tracking-wider text-neutral-400">
          Automation candidates
        </h2>
        {cands.length ? (
          <CandidateCards items={cands} />
        ) : (
          <Card className="grid h-[120px] place-items-center border-dashed text-sm text-neutral-400">
            No candidates yet — click &ldquo;Find automations&rdquo;.
          </Card>
        )}
      </section>
    </div>
  );
}
