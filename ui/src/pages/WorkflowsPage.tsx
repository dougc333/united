import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import StatusBadge from "../components/StatusBadge";
import type { TemporalQueue, TemporalWorkflow } from "../types";

type SubTab = "workflows" | "queues" | "schema";

interface Step1Summary {
  available: boolean;
  generated_at?: string;
  router_version?: string;
  dedup_stream?: {
    total_docs: number;
    canonical_docs: number;
    whole_doc_duplicates_skipped: number;
    total_raw_pages: number;
    canonical_unique_pages: number;
    duplicate_pages_skipped: number;
    blank_pages_skipped: number;
    dedup_reduction_pct: number;
  };
  scan_coverage?: {
    canonical_pages_scanned: number;
    canonical_pages_unscanned: number;
    vector_bomb_pages_guarded: number;
    rotated_pages_transformed: number;
    precomputed_docling_unique_pages: number;
    precomputed_docling_table_pages: number;
  };
  by_route_category?: Array<{
    category: string;
    pages: number;
    pct: number;
    pdfs: number;
    docling_already_covered: number;
  }>;
  multi_label_flags?: {
    blank_form_pages: number;
    blank_form_pdfs: number;
    kff_ey_figure_pages: number;
    kff_ey_figure_pdfs: number;
  };
  by_prefilter_state?: Array<{ state: string; pages: number; pct: number; pdfs: number }>;
  by_structural_stratum?: Array<{
    stratum: string;
    pages: number;
    pct: number;
    pdfs: number;
    docling_already_covered: number;
  }>;
}

interface Step1LiveState {
  phase?: string;
  chunks_total?: number;
  chunks_done?: number;
  pdfs_scanned?: number;
  canonical_pages_scanned?: number;
  pending_canonical_pages?: number;
  failed?: number;
}

function usePoll<T>(url: string | null, ms = 3000): { data: T | null; error: string } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!url) {
      setData(null);
      setError("");
      return;
    }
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
  const [tab, setTab] = useState<SubTab>("workflows");
  const [forceRescan, setForceRescan] = useState(false);
  const [starting, setStarting] = useState(false);

  const workflows = usePoll<TemporalWorkflow[]>("/api/workflows", 3000);
  const queues = usePoll<TemporalQueue[]>("/api/queues", 3000);
  const schema = usePoll<unknown>("/api/schema", 60000);
  const step1Summary = usePoll<Step1Summary>("/api/step1-united/summary", 4000);

  const runningStep1 = (workflows.data ?? []).find(
    (w) => w.type === "step1_united" && w.status === "RUNNING"
  );
  const step1Live = usePoll<Step1LiveState>(
    runningStep1 ? `/api/workflows/${encodeURIComponent(runningStep1.id)}/state` : null,
    2000
  );

  const startStep1 = () => {
    setStarting(true);
    apiPost("/api/workflows/step1_united/start", { force: forceRescan })
      .catch((e) =>
        alert(`Failed starting step1_united: ${e instanceof Error ? e.message : String(e)}`)
      )
      .finally(() => setStarting(false));
  };

  const terminate = (wid: string) => {
    if (!window.confirm(`Terminate workflow ${wid}?`)) return;
    apiPost(`/api/workflows/${encodeURIComponent(wid)}/terminate`).catch((e) =>
      alert(`Temporal API error: ${e instanceof Error ? e.message : String(e)}`)
    );
  };

  const ds = step1Summary.data?.dedup_stream;
  const sc = step1Summary.data?.scan_coverage;

  return (
    <main className="mx-auto max-w-6xl space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Temporal Workflows</h1>
          <p className="text-sm text-slate-500">
            Local Temporal server (<code className="font-mono text-xs">temporal-server/start.sh</code> on{" "}
            <code className="font-mono text-xs">127.0.0.1:7243</code>) · Web UI{" "}
            <a
              href="http://127.0.0.1:8243"
              target="_blank"
              rel="noreferrer"
              className="text-blue-600 underline"
            >
              127.0.0.1:8243
            </a>
          </p>
        </div>
        <div className="flex items-center gap-2">
          {(["workflows", "queues", "schema"] as SubTab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium capitalize ${
                tab === t
                  ? "bg-slate-900 text-white"
                  : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {/* step1_united Control & Corpus Summary Card */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-semibold text-slate-900">
                <code className="font-mono text-sm">step1_united</code> — Non-Duplicate Page Stream &amp; Stage 1 Router
              </h2>
              {runningStep1 ? (
                <StatusBadge tone="info">RUNNING</StatusBadge>
              ) : step1Summary.data?.available ? (
                <StatusBadge tone="success">READY</StatusBadge>
              ) : (
                <StatusBadge tone="neutral">NOT RUN</StatusBadge>
              )}
            </div>
            <p className="text-xs text-slate-500">
              Filters <code className="font-mono">dedup/page_dedup.db</code> to emit only unique non-duplicate pages (
              <code className="font-mono">is_canonical_page = 1</code>) and scans Stage 1 PyMuPDF geometry into{" "}
              <code className="font-mono">rsi/data/corpus.db</code> ($0 API cost).
            </p>
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-1.5 text-xs text-slate-600 cursor-pointer">
              <input
                type="checkbox"
                checked={forceRescan}
                onChange={(e) => setForceRescan(e.target.checked)}
              />
              Force rescan
            </label>
            <button
              onClick={startStep1}
              disabled={starting || Boolean(runningStep1)}
              className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {runningStep1 ? "Running step1_united..." : "▶ Run step1_united"}
            </button>
          </div>
        </div>

        {runningStep1 && step1Live.data && (
          <div className="rounded border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
            <strong>{runningStep1.id}</strong> · phase: <code className="font-mono">{step1Live.data.phase}</code> ·
            chunks: <strong>{step1Live.data.chunks_done ?? 0}</strong> / {step1Live.data.chunks_total ?? 0} · unique
            pages scanned:{" "}
            <strong>{(step1Live.data.canonical_pages_scanned ?? 0).toLocaleString()}</strong> /{" "}
            {(step1Live.data.pending_canonical_pages ?? 0).toLocaleString()}
          </div>
        )}

        {ds && sc && (
          <div className="space-y-3 pt-1">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
              <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                <div className="text-slate-500">Canonical Docs</div>
                <div className="text-base font-bold text-slate-900">
                  {ds.canonical_docs.toLocaleString()}{" "}
                  <span className="text-xs font-normal text-slate-500">/ {ds.total_docs.toLocaleString()}</span>
                </div>
                <div className="text-[11px] text-slate-500">
                  -{ds.whole_doc_duplicates_skipped} whole-doc dups
                </div>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                <div className="text-slate-500">Unique Non-Dup Pages</div>
                <div className="text-base font-bold text-emerald-700">
                  {ds.canonical_unique_pages.toLocaleString()}
                </div>
                <div className="text-[11px] text-slate-500">
                  -{ds.duplicate_pages_skipped.toLocaleString()} dup · -{ds.blank_pages_skipped.toLocaleString()} blank (
                  {ds.dedup_reduction_pct}% saved)
                </div>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                <div className="text-slate-500">Stage 1 Scanned</div>
                <div className="text-base font-bold text-slate-900">
                  {sc.canonical_pages_scanned.toLocaleString()}
                </div>
                <div className="text-[11px] text-slate-500">
                  {sc.vector_bomb_pages_guarded} vector bombs guarded · {sc.rotated_pages_transformed} rotated
                </div>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-2.5">
                <div className="text-slate-500">Existing Docling Overlap</div>
                <div className="text-base font-bold text-slate-900">
                  {sc.precomputed_docling_unique_pages.toLocaleString()}
                </div>
                <div className="text-[11px] text-slate-500">
                  {sc.precomputed_docling_table_pages.toLocaleString()} unique pages w/ tables
                </div>
              </div>
            </div>

            {step1Summary.data?.by_route_category && (
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-slate-50 text-[11px] uppercase text-slate-600">
                    <tr>
                      <th className="border-b px-3 py-1.5">Category (route_category)</th>
                      <th className="border-b px-3 py-1.5 text-right">Unique Pages</th>
                      <th className="border-b px-3 py-1.5 text-right">Corpus %</th>
                      <th className="border-b px-3 py-1.5 text-right">Canonical PDFs</th>
                      <th className="border-b px-3 py-1.5 text-right">Precomputed Docling</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {step1Summary.data.by_route_category.map((row) => {
                      const flags = step1Summary.data?.multi_label_flags;
                      const note =
                        row.category === "prose_or_skip" && flags
                          ? ` (incl. ${flags.blank_form_pages.toLocaleString()} blank forms)`
                          : row.category === "kff_ey_figures"
                          ? " (candidate pool)"
                          : "";
                      return (
                        <tr key={row.category} className="hover:bg-slate-50">
                          <td className="px-3 py-1.5">
                            <code className="font-mono font-semibold text-slate-900">{row.category}</code>
                            {note && <span className="text-slate-500">{note}</span>}
                          </td>
                          <td className="px-3 py-1.5 text-right font-medium">{row.pages.toLocaleString()}</td>
                          <td className="px-3 py-1.5 text-right">{row.pct.toFixed(2)}%</td>
                          <td className="px-3 py-1.5 text-right">{row.pdfs.toLocaleString()}</td>
                          <td className="px-3 py-1.5 text-right text-slate-600">
                            {row.docling_already_covered.toLocaleString()}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {workflows.error && (
        <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          Temporal server unavailable ({workflows.error}). Start it with{" "}
          <code className="font-mono text-xs">./temporal-server/start.sh</code>.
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
                <th className="border-b px-4 py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(workflows.data ?? []).map((w) => (
                <tr key={w.id + w.start} className="hover:bg-slate-50">
                  <td className="px-4 py-2 font-mono text-xs">{w.id}</td>
                  <td className="px-4 py-2">{w.type}</td>
                  <td className="px-4 py-2">
                    <StatusBadge tone={statusTone(w.status)}>{w.status}</StatusBadge>
                  </td>
                  <td className="px-4 py-2 font-mono text-xs">{w.queue}</td>
                  <td className="px-4 py-2 text-xs text-slate-600">{new Date(w.start).toLocaleString()}</td>
                  <td className="px-4 py-2">
                    {w.status === "RUNNING" ? (
                      <button
                        className="rounded border border-red-300 px-2 py-0.5 text-xs text-red-700 hover:bg-red-50"
                        onClick={() => terminate(w.id)}
                      >
                        terminate
                      </button>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                </tr>
              ))}
              {!(workflows.data ?? []).length && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-sm text-slate-500">
                    No Temporal workflows found.
                  </td>
                </tr>
              )}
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
                    {q.workflow_pollers.length + q.activity_pollers.length === 0 && (
                      <StatusBadge tone="danger">no worker</StatusBadge>
                    )}
                  </td>
                  <td className="px-4 py-2">{q.backlog}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "schema" && (
        <pre className="overflow-x-auto rounded-lg border border-slate-200 bg-slate-900 p-4 font-mono text-xs text-slate-100">
          {JSON.stringify(schema.data, null, 2)}
        </pre>
      )}
    </main>
  );
}
