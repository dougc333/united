import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import ProgressBar from "../components/ProgressBar";
import StatusBadge from "../components/StatusBadge";
import type { TemporalCategory, TemporalQueue, TemporalWorkflow } from "../types";

type SubTab = "categories" | "queues" | "workflows" | "schema";

function usePoll<T>(url: string, ms = 2500): { data: T | null; error: string } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const load = () =>
      apiGet<T>(url)
        .then((d) => {
          if (active) {
            setData(d);
            setError("");
          }
        })
        .catch((e) => {
          if (active) setError(String(e));
        });
    load();
    const timer = setInterval(load, ms);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [url, ms]);
  return { data, error };
}

function statusTone(status?: string) {
  if (status === "COMPLETED") return "success";
  if (status === "RUNNING") return "info";
  if (status === "FAILED" || status === "TERMINATED") return "danger";
  return "neutral";
}

export default function WorkflowsPage() {
  const [tab, setTab] = useState<SubTab>("categories");
  const [extGroups, setExtGroups] = useState("06,07,08,09,10,11,12");
  const [extEngine, setExtEngine] = useState("pymupdf");
  const [extForce, setExtForce] = useState(false);
  const [extRsi, setExtRsi] = useState(true);
  const [extModel, setExtModel] = useState("fireworks:accounts/fireworks/models/deepseek-v4p1-flash");
  const [extMaxUsd, setExtMaxUsd] = useState("5.00");
  const [extBusy, setExtBusy] = useState(false);
  const [extWid, setExtWid] = useState<string | null>(null);
  const [extState, setExtState] = useState<{
    status?: string;
    state?: {
      phase?: string;
      done?: number;
      total?: number;
      tables?: number;
      errors?: number;
      skipped?: number;
      rsi_repair?: { uncertain_total?: number; repaired?: number; errors?: number; sample_error?: string; spent_usd?: number; out_file?: string; reason?: string } | null;
    };
  } | null>(null);
  const [cgGroups, setCgGroups] = useState("01-17");
  const [cgMaxRows, setCgMaxRows] = useState("25");
  const [cgBusy, setCgBusy] = useState(false);
  const [cgWid, setCgWid] = useState<string | null>(null);
  const [cgState, setCgState] = useState<{
    status?: string;
    state?: {
      phase?: string;
      report?: {
        total_logical_tables?: number;
        total_table_dups_collapsed?: number;
        total_quarantined?: number;
        total_chunks_accepted?: number;
        est_tokens_p50?: number;
        est_tokens_p95?: number;
      } | null;
    };
  } | null>(null);
  const [t1Busy, setT1Busy] = useState(false);
  const [t1Wid, setT1Wid] = useState<string | null>(null);
  const [t1State, setT1State] = useState<{
    status?: string;
    state?: {
      phase?: string;
      report?: {
        corpus_pdfs?: number;
        canonical_longest_vectors?: number;
        docs_with_first3_text?: number;
        modes?: { mode: string; cluster_hit1: number; cluster_hit5: number; cluster_mrr: number; dup_pollution_at5: number }[];
      } | null;
    };
  } | null>(null);
  const cats = usePoll<TemporalCategory[]>("/temporal-api/categories", 2500);
  const queues = usePoll<TemporalQueue[]>("/temporal-api/queues", 3000);
  const workflows = usePoll<TemporalWorkflow[]>("/temporal-api/workflows", 3000);
  const schema = usePoll<unknown>("/temporal-api/schema", 60000);

  useEffect(() => {
    if (!extWid) return;
    let live = true;
    const poll = () =>
      apiGet<NonNullable<typeof extState>>(`/temporal-api/extract-tables/${encodeURIComponent(extWid)}`)
        .then((d) => { if (live) setExtState(d); })
        .catch(() => {});
    poll();
    const t = setInterval(poll, 2000);
    return () => { live = false; clearInterval(t); };
  }, [extWid]);

  useEffect(() => {
    if (!cgWid) return;
    let live = true;
    const poll = () =>
      apiGet<NonNullable<typeof cgState>>(`/temporal-api/chunk-gate/${encodeURIComponent(cgWid)}`)
        .then((d) => { if (live) setCgState(d); })
        .catch(() => {});
    poll();
    const t = setInterval(poll, 2000);
    return () => { live = false; clearInterval(t); };
  }, [cgWid]);

  const startChunkGate = async () => {
    setCgBusy(true);
    try {
      const res = await apiPost<{ started: string }>("/temporal-api/chunk-gate", {
        groups: cgGroups,
        max_rows: parseInt(cgMaxRows, 10) || 25,
      });
      setCgWid(res.started);
      setCgState({ status: "RUNNING", state: { phase: "starting" } });
    } catch (e) {
      alert(`Could not start chunk gate: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setCgBusy(false);
    }
  };

  useEffect(() => {
    if (!t1Wid) return;
    let live = true;
    const poll = () =>
      apiGet<NonNullable<typeof t1State>>(`/temporal-api/tier1-eval/${encodeURIComponent(t1Wid)}`)
        .then((d) => { if (live) setT1State(d); })
        .catch(() => {});
    poll();
    const t = setInterval(poll, 2000);
    return () => { live = false; clearInterval(t); };
  }, [t1Wid]);

  const startTier1Eval = async () => {
    setT1Busy(true);
    try {
      const res = await apiPost<{ started: string }>("/temporal-api/tier1-eval", { with_pymupdf: true });
      setT1Wid(res.started);
      setT1State({ status: "RUNNING", state: { phase: "starting" } });
    } catch (e) {
      alert(`Could not start Tier-1 eval: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setT1Busy(false);
    }
  };

  const startTableExtract = async () => {
    setExtBusy(true);
    try {
      const res = await apiPost<{ started: string }>("/temporal-api/extract-tables", {
        groups: extGroups,
        engine: extEngine,
        force: extForce,
        rsi_repair: extRsi,
        model: extModel,
        max_usd: parseFloat(extMaxUsd) || 5.0,
      });
      setExtWid(res.started);
      setExtState({ status: "RUNNING", state: { phase: "starting" } });
    } catch (e) {
      alert(`Could not start table extraction: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setExtBusy(false);
    }
  };

  const runAction = (path: string) =>
    apiPost(path).catch((e) => alert(`Temporal API error: ${e instanceof Error ? e.message : String(e)}`));

  const openReview = async (c: TemporalCategory) => {
    try {
      const { url } = await apiPost<{ url: string }>(`/temporal-api/categories/${c.id}/review`);
      window.location.assign(url);
    } catch (e) {
      alert(`Could not start review server for ${c.name}: ${e instanceof Error ? e.message : String(e)}`);
    }
  };

  return (
    <main className="mx-auto max-w-6xl space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Temporal Workflows</h1>
          <p className="text-sm text-slate-500">Proxied from `temporal/api.py` (port 8780) via `/temporal-api`.</p>
        </div>
        <div className="flex items-center gap-2">
          {(["categories", "queues", "workflows", "schema"] as SubTab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium capitalize ${
                tab === t ? "bg-slate-900 text-white" : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {t}
            </button>
          ))}
          <button
            className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-700"
            onClick={() => window.confirm("Start every category workflow?") && runAction("/temporal-api/start-all")}
          >
            Run all
          </button>
        </div>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="font-semibold text-slate-900">Table Extraction + RSI (Temporal)</span>
          <label className="flex items-center gap-1.5 text-xs text-slate-600">
            Groups
            <input
              className="w-40 rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
              value={extGroups}
              onChange={(e) => setExtGroups(e.target.value)}
              placeholder="06,07,08,09,10,11,12"
            />
          </label>
          <select
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
            value={extEngine}
            onChange={(e) => setExtEngine(e.target.value)}
          >
            <option value="pymupdf">PyMuPDF (v5 + layout)</option>
            <option value="docling">Docling</option>
            <option value="both">Both (PyMuPDF + Docling)</option>
          </select>
          <label className="flex items-center gap-1 text-xs text-slate-600">
            <input type="checkbox" checked={extForce} onChange={(e) => setExtForce(e.target.checked)} />
            Force
          </label>
          <label className="flex items-center gap-1 text-xs font-medium text-slate-700">
            <input type="checkbox" checked={extRsi} onChange={(e) => setExtRsi(e.target.checked)} />
            RSI Teacher repair
          </label>
          {extRsi && (
            <>
              <input
                className="w-64 rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
                value={extModel}
                onChange={(e) => setExtModel(e.target.value)}
                title="fireworks:<model> (FIREWORKS_API_KEY), nous:<model> (NOUS_API_KEY), or gemini:<model> (GEMINI_API_KEY)"
              />
              <label className="flex items-center gap-1 text-xs text-slate-600">
                Max $
                <input
                  className="w-16 rounded border border-slate-300 px-1.5 py-1 font-mono text-xs text-slate-900"
                  value={extMaxUsd}
                  onChange={(e) => setExtMaxUsd(e.target.value)}
                />
              </label>
            </>
          )}
          <button
            className="rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
            disabled={extBusy}
            onClick={startTableExtract}
          >
            {extBusy ? "Starting…" : "Start Extraction + RSI"}
          </button>
        </div>
        {extWid && extState && (
          <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-2.5 text-xs text-slate-700">
            <StatusBadge tone={statusTone(extState.status)}>{extState.status ?? "RUNNING"}</StatusBadge>
            <code className="text-slate-500">{extWid}</code>
            <span>{extState.state?.phase}</span>
            {extState.state?.total ? (
              <div className="flex items-center gap-2">
                <ProgressBar done={extState.state.done ?? 0} total={extState.state.total} failed={extState.state.errors ?? 0} />
                <span>
                  {extState.state.done ?? 0}/{extState.state.total} PDFs · {extState.state.tables ?? 0} tables · {extState.state.skipped ?? 0} skipped
                </span>
              </div>
            ) : null}
            {extState.state?.rsi_repair && (
              <span className={extState.state.rsi_repair.sample_error ? "font-medium text-red-700" : "font-medium text-emerald-800"}>
                RSI: {extState.state.rsi_repair.repaired ?? 0}/{extState.state.rsi_repair.uncertain_total ?? 0} repaired ($
                {extState.state.rsi_repair.spent_usd ?? 0}){extState.state.rsi_repair.errors ? ` · ${extState.state.rsi_repair.errors} err` : ""} {extState.state.rsi_repair.reason ?? extState.state.rsi_repair.sample_error ?? ""}
              </span>
            )}
          </div>
        )}
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="font-semibold text-slate-900">Chunk Quality Gate (Temporal, $0)</span>
          <label className="flex items-center gap-1.5 text-xs text-slate-600">
            Groups
            <input
              className="w-32 rounded border border-slate-300 px-2 py-1 font-mono text-xs text-slate-900"
              value={cgGroups}
              onChange={(e) => setCgGroups(e.target.value)}
              placeholder="01-17 or all"
            />
          </label>
          <label className="flex items-center gap-1 text-xs text-slate-600">
            Max rows/chunk
            <input
              className="w-14 rounded border border-slate-300 px-1.5 py-1 font-mono text-xs text-slate-900"
              value={cgMaxRows}
              onChange={(e) => setCgMaxRows(e.target.value)}
            />
          </label>
          <button
            className="rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            disabled={cgBusy}
            onClick={startChunkGate}
          >
            {cgBusy ? "Starting…" : "Run Chunk Gate"}
          </button>
        </div>
        {cgWid && cgState && (
          <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-2.5 text-xs text-slate-700">
            <StatusBadge tone={statusTone(cgState.status)}>{cgState.status ?? "RUNNING"}</StatusBadge>
            <code className="text-slate-500">{cgWid}</code>
            <span>{cgState.state?.phase}</span>
            {cgState.state?.report && (
              <span className="font-medium text-indigo-800">
                {cgState.state.report.total_chunks_accepted ?? 0} accepted · {cgState.state.report.total_table_dups_collapsed ?? 0} dups collapsed · {cgState.state.report.total_quarantined ?? 0} quarantined (p50 {cgState.state.report.est_tokens_p50 ?? 0} / p95 {cgState.state.report.est_tokens_p95 ?? 0} tok)
              </span>
            )}
          </div>
        )}
      </div>

      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="font-semibold text-slate-900">Tier-1 Document Router Eval (Temporal, 4,429 PDFs, $0)</span>
          <span className="text-xs text-slate-500">First 3 pages + cluster aliases + longest-PDF dedup</span>
          <button
            className="rounded-md bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
            disabled={t1Busy}
            onClick={startTier1Eval}
          >
            {t1Busy ? "Starting…" : "Run Tier-1 Eval"}
          </button>
        </div>
        {t1Wid && t1State && (
          <div className="mt-3 space-y-1.5 border-t border-slate-100 pt-2.5 text-xs text-slate-700">
            <div className="flex flex-wrap items-center gap-3">
              <StatusBadge tone={statusTone(t1State.status)}>{t1State.status ?? "RUNNING"}</StatusBadge>
              <code className="text-slate-500">{t1Wid}</code>
              <span>{t1State.state?.phase}</span>
              {t1State.state?.report && (
                <span className="text-slate-500">
                  {t1State.state.report.docs_with_first3_text}/{t1State.state.report.corpus_pdfs} PDFs with 3p text →{" "}
                  {t1State.state.report.canonical_longest_vectors} canonical vectors
                </span>
              )}
            </div>
            {t1State.state?.report?.modes && (
              <div className="flex flex-wrap gap-3 font-mono text-[11px] text-teal-900">
                {t1State.state.report.modes.map((m) => (
                  <span key={m.mode} className="rounded bg-teal-50 px-2 py-0.5">
                    {m.mode}: @1 {(m.cluster_hit1 * 100).toFixed(1)}% · @5 {(m.cluster_hit5 * 100).toFixed(1)}% · MRR {m.cluster_mrr.toFixed(3)} · Dup@5 {(m.dup_pollution_at5 * 100).toFixed(1)}%
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {cats.error && (
        <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          Temporal API unavailable ({cats.error}). Start it with{" "}
          <code className="font-mono text-xs">bin/py -m uvicorn api:app --app-dir temporal --port 8780</code>.
        </div>
      )}

      {tab === "categories" && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-600">
              <tr>
                <th className="border-b px-4 py-2">#</th>
                <th className="border-b px-4 py-2">Category</th>
                <th className="border-b px-4 py-2">PDFs</th>
                <th className="border-b px-4 py-2">Workflow</th>
                <th className="border-b px-4 py-2">Progress</th>
                <th className="border-b px-4 py-2">Pass / Fail</th>
                <th className="border-b px-4 py-2">QC Approved</th>
                <th className="border-b px-4 py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(cats.data ?? []).map((c) => {
                const s = c.state ?? {};
                const live = c.workflow_status === "RUNNING";
                return (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2 font-mono text-xs text-slate-500">{c.rank}</td>
                    <td className="px-4 py-2 font-medium text-slate-800">{c.name}</td>
                    <td className="px-4 py-2">{c.pdfs}</td>
                    <td className="px-4 py-2">
                      <StatusBadge tone={statusTone(c.workflow_status)}>{c.workflow_status || "not run"}</StatusBadge>{" "}
                      <span className="text-xs text-slate-500">{s.phase}</span>
                    </td>
                    <td className="px-4 py-2">
                      {s.total ? (
                        <div className="flex items-center gap-2">
                          <ProgressBar done={s.done ?? 0} total={s.total} failed={s.failed ?? 0} />
                          <span className="text-xs text-slate-600">
                            {s.done}/{s.total}
                          </span>
                        </div>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-2 text-xs text-slate-700">
                      {s.total ? `${s.passed ?? 0} / ${s.failed ?? 0}` : c.qc.harness_pass != null ? `${c.qc.harness_pass} pass` : "—"}
                    </td>
                    <td className="px-4 py-2 text-xs">
                      <div>{c.qc.approved_pages != null ? `${c.qc.approved_pages}/${c.qc.approvable_pages} pages` : "—"}</div>
                      {c.review_url ? (
                        <a className="text-blue-600 hover:underline" href={c.review_url}>
                          open review
                        </a>
                      ) : (
                        <button className="text-blue-600 hover:underline" onClick={() => openReview(c)}>
                          start review
                        </button>
                      )}
                    </td>
                    <td className="px-4 py-2">
                      <div className="flex items-center gap-1.5">
                        {live ? (
                          <>
                            <button className="rounded border px-2 py-0.5 text-xs" onClick={() => runAction(`/temporal-api/categories/${c.id}/pause`)}>
                              pause
                            </button>
                            <button className="rounded border px-2 py-0.5 text-xs" onClick={() => runAction(`/temporal-api/categories/${c.id}/resume`)}>
                              resume
                            </button>
                          </>
                        ) : (
                          <button className="rounded border px-2 py-0.5 text-xs hover:bg-slate-100" onClick={() => runAction(`/temporal-api/categories/${c.id}/start`)}>
                            run
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {tab === "queues" && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-600">
              <tr>
                <th className="border-b px-4 py-2">Task Queue</th>
                <th className="border-b px-4 py-2">Workers (Workflow / Activity)</th>
                <th className="border-b px-4 py-2">Backlog</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(queues.data ?? []).map((q) => (
                <tr key={q.queue}>
                  <td className="px-4 py-2 font-mono text-xs">{q.queue}</td>
                  <td className="px-4 py-2">
                    {q.workflow_pollers.length} / {q.activity_pollers.length}{" "}
                    {q.workflow_pollers.length + q.activity_pollers.length === 0 && <StatusBadge tone="danger">no worker</StatusBadge>}
                  </td>
                  <td className="px-4 py-2">{q.backlog}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "workflows" && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="w-full border-collapse text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-600">
              <tr>
                <th className="border-b px-4 py-2">Workflow ID</th>
                <th className="border-b px-4 py-2">Type</th>
                <th className="border-b px-4 py-2">Status</th>
                <th className="border-b px-4 py-2">Queue</th>
                <th className="border-b px-4 py-2">Started</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(workflows.data ?? []).map((w) => (
                <tr key={w.id + w.start}>
                  <td className="px-4 py-2 font-mono text-xs">{w.id}</td>
                  <td className="px-4 py-2">{w.type}</td>
                  <td className="px-4 py-2">
                    <StatusBadge tone={statusTone(w.status)}>{w.status}</StatusBadge>
                  </td>
                  <td className="px-4 py-2 font-mono text-xs">{w.queue}</td>
                  <td className="px-4 py-2 text-xs text-slate-600">{new Date(w.start).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "schema" && (
        <pre className="overflow-auto rounded-lg border border-slate-200 bg-white p-4 font-mono text-xs shadow-sm">
          {schema.data ? JSON.stringify(schema.data, null, 2) : "Loading…"}
        </pre>
      )}
    </main>
  );
}
