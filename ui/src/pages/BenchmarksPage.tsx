import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import StatusBadge from "../components/StatusBadge";

interface RsiRow {
  id: string;
  label: string;
  file: string;
  decision: string;
  cost: string;
  at?: string;
  precision: number;
  recall: number;
  f1: number;
  exact: number;
  dev_f1: number;
  holdout_f1: number;
  tp: number;
  fp: number;
  fn: number;
  pages: number;
}

interface Tier1Mode {
  mode: string;
  indexed_vectors: number;
  cluster_hit1: number;
  cluster_hit3?: number;
  cluster_hit5: number;
  cluster_mrr: number;
  dup_pollution_at5: number;
  wrong_plan_top1: number;
  wrong_year_top1: number;
  by_category?: Record<string, { n: number; cluster_hit1: number; cluster_hit5: number; dup_slots: number }>;
  sample_misses?: { id: string; category: string; query: string; expected: string; got_top1?: string | null }[];
}

interface Tier1EvalQuery {
  id: string;
  category: string;
  query: string;
  target_path: string;
  canonical_path: string;
  cluster_key: string;
  notes?: string;
}

interface BenchmarksPayload {
  rsi_progression: RsiRow[];
  chunk_gate?: {
    at?: string;
    groups_evaluated?: number;
    total_pdfs_scanned?: number;
    total_pdfs_skipped_dup?: number;
    total_logical_tables?: number;
    total_table_dups_collapsed?: number;
    total_quarantined?: number;
    total_chunks_accepted?: number;
    est_tokens_p50?: number;
    est_tokens_p95?: number;
  } | null;
  resolved_chunks?: {
    at?: string;
    before_chunks?: number;
    after_chunks?: number;
    near_dup_clusters?: number;
    near_dup_chunks_collapsed?: number;
    reduction_pct?: number;
    total_sources_preserved?: number;
  } | null;
  tier1_eval?: {
    at?: string;
    corpus_pdfs?: number;
    canonical_longest_vectors?: number;
    docs_with_first3_text?: number;
    eval_queries?: number;
    modes?: Tier1Mode[];
  } | null;
  tier1_eval_set?: {
    at?: string;
    count?: number;
    queries?: Tier1EvalQuery[];
  } | null;
  budget?: {
    spent_usd: number;
    calls: number;
    budget_cap_usd: number;
    by_model: Record<string, number>;
    extracted_pdfs: number;
  };
}

function Bar({ value, color }: { value: number; color: string }) {
  const pct = Math.max(0, Math.min(100, Math.round(value * 100)));
  return (
    <div className="flex items-center gap-2">
      <div className="h-2.5 w-28 overflow-hidden rounded-full bg-slate-100">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="w-11 text-right font-mono text-xs text-slate-700">{(value * 100).toFixed(1)}%</span>
    </div>
  );
}

function decisionTone(d: string) {
  if (d === "HYBRID" || d === "ACCEPT" || d === "LIVE") return "success";
  if (d === "ROLLBACK") return "danger";
  return "neutral";
}

export default function BenchmarksPage() {
  const [data, setData] = useState<BenchmarksPayload | null>(null);
  const [error, setError] = useState("");
  const [running, setRunning] = useState<string>("");
  const [log, setLog] = useState<string[]>([]);
  const [evalCat, setEvalCat] = useState<string>("all");
  const [evalSearch, setEvalSearch] = useState<string>("");

  const load = () =>
    apiGet<BenchmarksPayload>("/api/benchmarks")
      .then((d) => {
        setData(d);
        setError("");
      })
      .catch((e) => setError(String(e)));

  useEffect(() => {
    load();
  }, []);

  const addLog = (msg: string) =>
    setLog((prev) => [`[${new Date().toLocaleTimeString()}] ${msg}`, ...prev].slice(0, 12));

  const pollTemporal = async (url: string, label: string) => {
    for (let i = 0; i < 120; i++) {
      await new Promise((r) => setTimeout(r, 2000));
      const st = await apiGet<{ status?: string }>(`${url}`);
      if (st.status && st.status !== "RUNNING") {
        addLog(`${label}: ${st.status}`);
        return st.status;
      }
    }
    addLog(`${label}: still running in background (check Workflows)`);
    return "RUNNING";
  };

  const runRsi = async () => {
    setRunning("rsi");
    addLog("Running live Student v5 benchmark on 135-page gold set ($0)...");
    try {
      await apiPost("/api/benchmarks/run-rsi", {});
      addLog("Live Student v5 benchmark completed.");
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning("");
    }
  };

  const runChunkGate = async () => {
    setRunning("chunk_gate");
    addLog("Starting Temporal ChunkGateWorkflow (groups 01-17, $0)...");
    try {
      const res = await apiPost<{ started: string }>("/temporal-api/chunk-gate", { groups: "01-17", max_rows: 25 });
      addLog(`Started ${res.started}`);
      await pollTemporal(`/temporal-api/chunk-gate/${encodeURIComponent(res.started)}`, res.started);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning("");
    }
  };

  const runResolver = async () => {
    setRunning("resolver");
    addLog("Running near-duplicate chunk resolver ($0)...");
    try {
      await apiPost("/api/resolve-chunks", {});
      addLog("Near-duplicate chunk resolution completed.");
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning("");
    }
  };

  const runTier1 = async () => {
    setRunning("tier1");
    addLog("Starting Temporal Tier1EvalWorkflow (4,429 PDFs, $0)...");
    try {
      const res = await apiPost<{ started: string }>("/temporal-api/tier1-eval", { with_pymupdf: true });
      addLog(`Started ${res.started}`);
      await pollTemporal(`/temporal-api/tier1-eval/${encodeURIComponent(res.started)}`, res.started);
      await load();
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning("");
    }
  };

  const runAllDemo = async () => {
    setRunning("all");
    setError("");
    try {
      addLog("=== Starting Full Automated $0 Demo Benchmark Suite ===");
      await apiPost("/api/benchmarks/run-rsi", {});
      addLog("1/4 Live Table RSI v5 Eval done.");
      await load();

      const cg = await apiPost<{ started: string }>("/temporal-api/chunk-gate", { groups: "01-17", max_rows: 25 });
      await pollTemporal(`/temporal-api/chunk-gate/${encodeURIComponent(cg.started)}`, "2/4 ChunkGateWorkflow");
      await load();

      await apiPost("/api/resolve-chunks", {});
      addLog("3/4 Near-Dup Chunk Resolver done.");
      await load();

      const t1 = await apiPost<{ started: string }>("/temporal-api/tier1-eval", { with_pymupdf: true });
      await pollTemporal(`/temporal-api/tier1-eval/${encodeURIComponent(t1.started)}`, "4/4 Tier1EvalWorkflow");
      await load();
      addLog("=== Full Demo Suite Completed ===");
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning("");
    }
  };

  const hybrid = data?.rsi_progression.find((r) => r.id === "hybrid");
  const studentV5 = data?.rsi_progression.find((r) => r.id === "v5");
  const routedT1 = data?.tier1_eval?.modes?.[data.tier1_eval.modes.length - 1];

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Automated Table & RAG Benchmarks</h1>
          <p className="text-sm text-slate-500">
            1-click live demo runner for Student–Teacher table extraction, chunk quality gate, near-dup resolution, and Tier-1 routing.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            disabled={!!running}
            onClick={runAllDemo}
            className="rounded-md bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {running === "all" ? "Running Demo Suite…" : "Run Full Demo Suite ($0)"}
          </button>
          <button
            disabled={!!running}
            onClick={runRsi}
            className="rounded-md border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
          >
            {running === "rsi" ? "Running RSI…" : "Re-run Table RSI (135p)"}
          </button>
          <button
            disabled={!!running}
            onClick={runChunkGate}
            className="rounded-md border border-indigo-300 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-50"
          >
            {running === "chunk_gate" ? "Running Gate…" : "Run Chunk Gate"}
          </button>
          <button
            disabled={!!running}
            onClick={runResolver}
            className="rounded-md border border-purple-300 bg-purple-50 px-3 py-2 text-xs font-semibold text-purple-800 hover:bg-purple-100 disabled:opacity-50"
          >
            {running === "resolver" ? "Resolving…" : "Run Near-Dup Resolver"}
          </button>
          <button
            disabled={!!running}
            onClick={runTier1}
            className="rounded-md border border-teal-300 bg-teal-50 px-3 py-2 text-xs font-semibold text-teal-800 hover:bg-teal-100 disabled:opacity-50"
          >
            {running === "tier1" ? "Running Tier-1…" : "Run Tier-1 Eval"}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">{error}</div>
      )}

      {log.length > 0 && (
        <div className="rounded-lg border border-slate-200 bg-slate-900 p-3 font-mono text-xs text-emerald-300">
          {log.map((l, i) => (
            <div key={i}>{l}</div>
          ))}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-4 shadow-sm">
              <div className="text-xs font-medium uppercase text-emerald-800">Hybrid Student+Teacher</div>
              <div className="mt-1 text-2xl font-bold text-emerald-700">
                {hybrid ? `${(hybrid.f1 * 100).toFixed(1)}% F1` : "—"}
              </div>
              <div className="mt-0.5 text-xs text-emerald-700">
                {hybrid ? `${(hybrid.recall * 100).toFixed(1)}% recall · ${(hybrid.exact * 100).toFixed(1)}% exact` : ""}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Zero-Cost Student (v5)</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {studentV5 ? `${(studentV5.f1 * 100).toFixed(1)}% F1` : "—"}
              </div>
              <div className="mt-0.5 text-xs text-slate-500">
                {studentV5 ? `${(studentV5.exact * 100).toFixed(1)}% exact · $0 compute` : ""}
              </div>
            </div>
            <div className="rounded-lg border border-teal-200 bg-teal-50/40 p-4 shadow-sm">
              <div className="text-xs font-medium uppercase text-teal-800">Tier-1 Router (4,429 PDFs)</div>
              <div className="mt-1 text-2xl font-bold text-teal-700">
                {routedT1 ? `${(routedT1.cluster_hit5 * 100).toFixed(1)}% @5` : "—"}
              </div>
              <div className="mt-0.5 text-xs text-teal-700">
                {routedT1
                  ? `${(routedT1.cluster_hit1 * 100).toFixed(1)}% @1 · ${(routedT1.dup_pollution_at5 * 100).toFixed(1)}% dup`
                  : ""}
              </div>
            </div>
            <div className="rounded-lg border border-blue-200 bg-blue-50/40 p-4 shadow-sm">
              <div className="text-xs font-medium uppercase text-blue-800">Total Paid API Spend</div>
              <div className="mt-1 text-2xl font-bold text-blue-700">
                ${(data.budget?.spent_usd ?? 0).toFixed(2)}
                <span className="text-sm font-normal text-blue-600"> / ${data.budget?.budget_cap_usd ?? 100}</span>
              </div>
              <div className="mt-0.5 text-xs text-blue-700">
                {data.budget?.extracted_pdfs ?? 0} PDFs extracted locally ($0)
              </div>
            </div>
          </div>

          <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  1. Table Detection RSI Progression (135-Page Stratified Gold Benchmark)
                </h2>
                <p className="text-xs text-slate-500">
                  Accept/rollback dev+holdout gate across all 6 corpus layout templates (`v0` → `v5` at $0, then Hybrid Teacher).
                </p>
              </div>
              <a href="#/gold" className="text-xs font-medium text-blue-600 hover:underline">
                Inspect Gold Set →
              </a>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-slate-50 uppercase text-slate-600">
                  <tr>
                    <th className="border-b px-3 py-2">Iteration</th>
                    <th className="border-b px-3 py-2">Gate</th>
                    <th className="border-b px-3 py-2">Precision</th>
                    <th className="border-b px-3 py-2">Recall</th>
                    <th className="border-b px-3 py-2">All F1</th>
                    <th className="border-b px-3 py-2">Exact Page</th>
                    <th className="border-b px-3 py-2 text-right">Dev / Holdout F1</th>
                    <th className="border-b px-3 py-2 text-right">Cost</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.rsi_progression.map((r) => (
                    <tr key={r.id} className={r.id === "hybrid" || r.id === "v5" ? "bg-emerald-50/40 font-medium" : ""}>
                      <td className="px-3 py-2 text-slate-900">{r.label}</td>
                      <td className="px-3 py-2">
                        <StatusBadge tone={decisionTone(r.decision)}>{r.decision}</StatusBadge>
                      </td>
                      <td className="px-3 py-2 font-mono">{(r.precision * 100).toFixed(1)}%</td>
                      <td className="px-3 py-2 font-mono">{(r.recall * 100).toFixed(1)}%</td>
                      <td className="px-3 py-2">
                        <Bar value={r.f1} color={r.decision === "ROLLBACK" ? "bg-red-400" : "bg-emerald-600"} />
                      </td>
                      <td className="px-3 py-2">
                        <Bar value={r.exact} color="bg-blue-600" />
                      </td>
                      <td className="px-3 py-2 text-right font-mono text-slate-600">
                        {(r.dev_f1 * 100).toFixed(1)}% / {(r.holdout_f1 * 100).toFixed(1)}%
                      </td>
                      <td className="px-3 py-2 text-right font-mono text-slate-700">{r.cost}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-bold text-slate-900">2. Chunk Quality Gate & Dedup Funnel ($0)</h2>
                <div className="flex gap-3 text-xs">
                  <a href="#/chunks" className="text-blue-600 hover:underline">
                    Chunks →
                  </a>
                  <a href="#/resolved" className="text-indigo-600 hover:underline">
                    Resolved →
                  </a>
                </div>
              </div>
              {data.chunk_gate ? (
                <div className="space-y-2.5 text-xs">
                  <div className="flex items-center justify-between rounded bg-slate-50 px-3 py-2">
                    <span>Logical Tables Audited ({data.chunk_gate.total_pdfs_scanned} PDFs)</span>
                    <span className="font-mono font-bold text-slate-900">
                      {(data.chunk_gate.total_logical_tables ?? 0).toLocaleString()}
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded bg-blue-50/70 px-3 py-2">
                    <span>Exact Duplicate Tables Collapsed</span>
                    <span className="font-mono font-bold text-blue-700">
                      -{(data.chunk_gate.total_table_dups_collapsed ?? 0).toLocaleString()}
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded bg-amber-50/70 px-3 py-2">
                    <span>Noisy / Small / Contextless Tables Quarantined</span>
                    <span className="font-mono font-bold text-amber-700">
                      -{(data.chunk_gate.total_quarantined ?? 0).toLocaleString()}
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded bg-emerald-50/70 px-3 py-2">
                    <span>Ready Chunks (Longest-PDF Cluster Dedup)</span>
                    <span className="font-mono font-bold text-emerald-700">
                      {(data.chunk_gate.total_chunks_accepted ?? 0).toLocaleString()} (p50 {data.chunk_gate.est_tokens_p50} / p95{" "}
                      {data.chunk_gate.est_tokens_p95} tok)
                    </span>
                  </div>
                  {data.resolved_chunks && (
                    <div className="flex items-center justify-between rounded bg-indigo-50/80 px-3 py-2">
                      <span>After Near-Dup Resolution ({data.resolved_chunks.near_dup_clusters} clusters)</span>
                      <span className="font-mono font-bold text-indigo-800">
                        {(data.resolved_chunks.after_chunks ?? 0).toLocaleString()} (-{data.resolved_chunks.reduction_pct}%)
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-xs text-slate-500">Run Chunk Gate to populate funnel.</div>
              )}
            </section>

            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-bold text-slate-900">3. Tier-1 Router Eval (4,429 PDFs, 80 Queries)</h2>
                <span className="font-mono text-xs text-slate-500">
                  {data.tier1_eval?.canonical_longest_vectors ?? 0} canonical vectors
                </span>
              </div>
              {data.tier1_eval?.modes ? (
                <div className="space-y-3">
                  {data.tier1_eval.modes.map((m) => (
                    <div key={m.mode} className="rounded border border-slate-200 p-3 text-xs">
                      <div className="mb-1.5 flex items-center justify-between">
                        <span className="font-semibold text-slate-900">{m.mode}</span>
                        <span className="font-mono text-[11px] text-slate-500">
                          {m.indexed_vectors.toLocaleString()} vecs · Dup@5:{" "}
                          <strong className={m.dup_pollution_at5 === 0 ? "text-emerald-700" : "text-red-600"}>
                            {(m.dup_pollution_at5 * 100).toFixed(2)}%
                          </strong>
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-2">
                        <div>
                          <div className="text-[11px] text-slate-500">Cluster@1</div>
                          <Bar value={m.cluster_hit1} color="bg-teal-600" />
                        </div>
                        <div>
                          <div className="text-[11px] text-slate-500">Cluster@5</div>
                          <Bar value={m.cluster_hit5} color="bg-indigo-600" />
                        </div>
                      </div>
                      <div className="mt-1.5 flex gap-4 font-mono text-[11px] text-slate-600">
                        <span>MRR: {m.cluster_mrr.toFixed(3)}</span>
                        <span>Wrong Plan@1: {m.wrong_plan_top1}</span>
                        <span>Wrong Year@1: {m.wrong_year_top1}</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-slate-500">Run Tier-1 Eval to populate metrics.</div>
              )}
            </section>
          </div>

          {data.tier1_eval_set?.queries && (
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    4. Tier-1 Eval Queries ({data.tier1_eval_set.queries.length} Queries across 6 Categories)
                  </h2>
                  <p className="text-xs text-slate-500">
                    Stratified eval set from <code className="font-mono">dedup/tier1-eval-set.json</code> testing exact CMS plans, state Medicaid, shorter duplicate-cluster aliases, near-dups, first-3-page content, and plan-year disambiguation.
                  </p>
                </div>
                <input
                  className="w-56 rounded border border-slate-300 px-2.5 py-1 text-xs"
                  placeholder="Filter eval queries…"
                  value={evalSearch}
                  onChange={(e) => setEvalSearch(e.target.value)}
                />
              </div>

              {routedT1?.by_category && (
                <div className="mb-3 flex flex-wrap gap-1.5 text-xs">
                  <button
                    onClick={() => setEvalCat("all")}
                    className={`rounded-full border px-2.5 py-0.5 font-mono ${
                      evalCat === "all" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    all ({data.tier1_eval_set.queries.length})
                  </button>
                  {Object.entries(routedT1.by_category).map(([cat, st]) => (
                    <button
                      key={cat}
                      onClick={() => setEvalCat(cat)}
                      className={`rounded-full border px-2.5 py-0.5 font-mono ${
                        evalCat === cat ? "border-teal-700 bg-teal-700 text-white" : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      {cat} ({st.n}) · @1 {Math.round(st.cluster_hit1 * 100)}% · @5 {Math.round(st.cluster_hit5 * 100)}%
                    </button>
                  ))}
                </div>
              )}

              <div className="max-h-96 overflow-auto rounded border border-slate-200">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="sticky top-0 bg-slate-50 uppercase text-slate-600">
                    <tr>
                      <th className="border-b px-3 py-2">ID</th>
                      <th className="border-b px-3 py-2">Category</th>
                      <th className="border-b px-3 py-2">Eval Query</th>
                      <th className="border-b px-3 py-2">Expected Canonical PDF</th>
                      <th className="border-b px-3 py-2">Status (Routed)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(() => {
                      const missIds = new Set((routedT1?.sample_misses ?? []).map((m) => m.id));
                      const ql = evalSearch.trim().toLowerCase();
                      return data.tier1_eval_set.queries
                        .filter((q) => (evalCat === "all" || q.category === evalCat) && (!ql || q.query.toLowerCase().includes(ql) || q.canonical_path.toLowerCase().includes(ql)))
                        .map((q) => {
                          const missed = missIds.has(q.id);
                          const canonName = q.canonical_path.split("/").slice(-1)[0];
                          const targetName = q.target_path.split("/").slice(-1)[0];
                          return (
                            <tr key={q.id} className={missed ? "bg-red-50/50" : "hover:bg-slate-50"}>
                              <td className="px-3 py-2 font-mono text-slate-500">{q.id}</td>
                              <td className="px-3 py-2">
                                <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700">
                                  {q.category}
                                </span>
                              </td>
                              <td className="px-3 py-2 text-slate-900">
                                <div>{q.query}</div>
                                {q.notes && <div className="text-[11px] text-slate-400">{q.notes}</div>}
                              </td>
                              <td className="px-3 py-2 font-mono text-[11px] text-slate-700">
                                <div>{canonName}</div>
                                {canonName !== targetName && (
                                  <div className="text-teal-700">alias for: {targetName}</div>
                                )}
                              </td>
                              <td className="px-3 py-2">
                                <StatusBadge tone={missed ? "danger" : "success"}>
                                  {missed ? "MISS@5" : "HIT@5"}
                                </StatusBadge>
                              </td>
                            </tr>
                          );
                        });
                    })()}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {data.budget && (
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="mb-2 text-base font-bold text-slate-900">5. Live Paid API Cost Accounting</h2>
              <div className="flex flex-wrap items-center gap-4 text-xs text-slate-700">
                <span>
                  Budget used: <strong>${data.budget.spent_usd.toFixed(4)}</strong> / ${data.budget.budget_cap_usd.toFixed(2)}
                </span>
                <span>
                  Total cached LLM calls: <strong>{data.budget.calls}</strong>
                </span>
                {Object.entries(data.budget.by_model).map(([m, cnt]) => (
                  <span key={m} className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 font-mono">
                    {m}: {cnt} calls
                  </span>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </main>
  );
}
