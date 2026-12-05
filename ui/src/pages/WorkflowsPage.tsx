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
  const cats = usePoll<TemporalCategory[]>("/temporal-api/categories", 2500);
  const queues = usePoll<TemporalQueue[]>("/temporal-api/queues", 3000);
  const workflows = usePoll<TemporalWorkflow[]>("/temporal-api/workflows", 3000);
  const schema = usePoll<unknown>("/temporal-api/schema", 60000);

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
