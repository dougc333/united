import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import StatusBadge from "../components/StatusBadge";
import type { TemporalQueue, TemporalWorkflow } from "../types";

type SubTab = "workflows" | "queues" | "schema";

function usePoll<T>(url: string, ms = 3000): { data: T | null; error: string } {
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
  const [tab, setTab] = useState<SubTab>("workflows");
  const workflows = usePoll<TemporalWorkflow[]>("/api/workflows", 3000);
  const queues = usePoll<TemporalQueue[]>("/api/queues", 3000);
  const schema = usePoll<unknown>("/api/schema", 60000);

  const terminate = (wid: string) => {
    if (!window.confirm(`Terminate workflow ${wid}?`)) return;
    apiPost(`/api/workflows/${encodeURIComponent(wid)}/terminate`).catch((e) =>
      alert(`Temporal API error: ${e instanceof Error ? e.message : String(e)}`)
    );
  };

  return (
    <main className="mx-auto max-w-6xl space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Temporal Workflows</h1>
          <p className="text-sm text-slate-500">
            Served by <code className="font-mono text-xs">temporal/api.py</code> (port 8780) over{" "}
            <code className="font-mono text-xs">/api</code>.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {(["workflows", "queues", "schema"] as SubTab[]).map((t) => (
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
        </div>
      </div>

      {workflows.error && (
        <div className="rounded-md border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          Temporal API unavailable ({workflows.error}). Start it with{" "}
          <code className="font-mono text-xs">bin/py -m uvicorn api:app --app-dir temporal --port 8780</code>.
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
        <pre className="overflow-auto rounded-lg border border-slate-200 bg-white p-4 font-mono text-xs shadow-sm">
          {schema.data ? JSON.stringify(schema.data, null, 2) : "Loading…"}
        </pre>
      )}
    </main>
  );
}
