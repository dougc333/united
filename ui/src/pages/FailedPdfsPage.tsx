import React, { useEffect, useState } from "react";
import { apiGet, apiPost, apiPut } from "../api/client";

interface FailedPdf {
  document_id: string;
  failure: string;
  detail: string;
  group: string;
  source: string;
  pages: number | null;
  size_mb: number | null;
  finished: boolean;
  partial_tables: number;
  table_pages: number[];
  quarantined: boolean;
  timeout_s: number;
  split_dir: string;
  split_pages: number;
  splitting: boolean;
  split_error: boolean;
}

interface PageTable {
  file: string;
  md: string;
}

type View = "image" | "html";

export default function FailedPdfsPage() {
  const [rows, setRows] = useState<FailedPdf[]>([]);
  const [error, setError] = useState("");
  const [sel, setSel] = useState<FailedPdf | null>(null);
  const [page, setPage] = useState(1);
  const [view, setView] = useState<View>("image");
  const [tables, setTables] = useState<PageTable[]>([]);

  const load = () => apiGet<FailedPdf[]>("/api/failed-pdfs").then(setRows).catch((e) => setError(String(e)));
  useEffect(() => {
    load();
  }, []);
  const anySplitting = rows.some((r) => r.splitting);
  useEffect(() => {
    if (!anySplitting) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [anySplitting]);

  const setQuarantine = (r: FailedPdf, quarantined: boolean) =>
    apiPut("/api/failed-pdf-quarantine", { doc: r.document_id, quarantined }).then(load).catch((e) => setError(String(e)));
  const setTimeoutS = (r: FailedPdf, timeout_s: number) =>
    apiPut("/api/failed-pdf-timeout", { doc: r.document_id, timeout_s }).then(load).catch((e) => setError(String(e)));
  const split = (r: FailedPdf) => {
    if (r.split_pages > 0 && !r.splitting && r.split_pages >= (r.pages ?? 0)) return;
    apiPost("/api/failed-pdf-split", { doc: r.document_id }).then(load).catch((e) => setError(String(e)));
  };

  useEffect(() => {
    if (!sel) return;
    setTables([]);
    apiGet<PageTable[]>(`/api/failed-pdf-tables?doc=${encodeURIComponent(sel.document_id)}&page=${page}`)
      .then(setTables)
      .catch(() => setTables([]));
  }, [sel, page]);

  const open = (r: FailedPdf) => {
    setSel(r);
    setPage(r.table_pages[0] ?? 1);
    setView("image");
  };
  const go = (p: number) => sel?.pages && setPage(Math.min(Math.max(1, p), sel.pages));
  const src = sel ? encodeURIComponent(sel.source) : "";

  return (
    <div className="mx-auto max-w-[1500px] p-5">
      <h1 className="text-lg font-bold">Failed PDFs ({rows.length})</h1>
      <p className="mb-3 text-sm text-slate-600">
        extract_pdf activities that timed out (540 s) or crashed the process pool. Review them here before re-running with a longer timeout.
      </p>
      {error && <p className="text-sm text-red-600">{error}</p>}

      <table className="mb-5 w-full border-collapse text-sm">
        <thead>
          <tr className="border-b border-slate-300 text-left text-slate-500">
            <th className="py-1.5">PDF</th>
            <th>Pages</th>
            <th>MB</th>
            <th>Failure</th>
            <th>Extracted before failing</th>
            <th>Quarantine</th>
            <th>Split into pages</th>
            <th>Note</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.document_id}
              onClick={() => open(r)}
              className={`cursor-pointer border-b border-slate-200 hover:bg-slate-100 ${sel?.document_id === r.document_id ? "bg-blue-50" : ""}`}
            >
              <td className="py-1.5 font-medium">{r.document_id}</td>
              <td>{r.pages?.toLocaleString() ?? "missing"}</td>
              <td>{r.size_mb ?? ""}</td>
              <td>
                <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${r.failure === "timeout" ? "bg-amber-100 text-amber-800" : "bg-red-100 text-red-800"}`}>
                  {r.failure}
                </span>
              </td>
              <td>
                {r.finished ? "complete" : `${r.partial_tables} tables on ${r.table_pages.length} pages`}
              </td>
              <td onClick={(e) => e.stopPropagation()}>
                <button
                  className={`rounded border px-2 py-0.5 text-xs font-medium ${r.quarantined ? "border-red-300 bg-red-50 text-red-800" : "border-slate-300"}`}
                  onClick={() => setQuarantine(r, !r.quarantined)}
                >
                  {r.quarantined ? "Quarantined \u2013 unquarantine" : "Quarantine"}
                </button>
                <label className="ml-2 inline-flex items-center gap-1 text-xs text-slate-600" title="extract_pdf timeout for the next table run (default 540 s)">
                  timeout
                  <input
                    key={`${r.document_id}-${r.timeout_s}`}
                    type="number"
                    min={540}
                    step={60}
                    defaultValue={r.timeout_s}
                    onBlur={(e) => Number(e.target.value) !== r.timeout_s && setTimeoutS(r, Number(e.target.value))}
                    className="w-20 rounded border border-slate-300 px-1 py-0.5"
                  />
                  s
                </label>
              </td>
              <td onClick={(e) => e.stopPropagation()}>
                {r.splitting ? (
                  <span className="text-xs text-amber-700">
                    splitting… {r.split_pages}/{r.pages}
                  </span>
                ) : r.pages && r.split_pages >= r.pages ? (
                  <span className="text-xs text-green-700" title={r.split_dir}>
                    done: {r.split_pages} files in {r.split_dir}/
                  </span>
                ) : (
                  <span className="flex items-center gap-2">
                    <button className="rounded border border-slate-300 px-2 py-0.5 text-xs" onClick={() => split(r)}>
                      {r.split_pages > 0 ? `Resume (${r.split_pages}/${r.pages})` : "Split"}
                    </button>
                    {r.split_error && <span className="text-xs text-red-600">last run failed</span>}
                  </span>
                )}
              </td>
              <td className="text-slate-500">{r.detail}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {sel && (
        <div>
          <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
            <b>{sel.document_id}</b>
            <button className="rounded border px-2 py-1" onClick={() => go(page - 1)}>
              Prev
            </button>
            <input
              type="number"
              min={1}
              max={sel.pages ?? 1}
              value={page}
              onChange={(e) => go(Number(e.target.value) || 1)}
              className="w-20 rounded border px-2 py-1"
            />
            <span>/ {sel.pages}</span>
            <button className="rounded border px-2 py-1" onClick={() => go(page + 1)}>
              Next
            </button>
            <select value={view} onChange={(e) => setView(e.target.value as View)} className="rounded border px-2 py-1">
              <option value="image">PDF image</option>
              <option value="html">Page HTML (overlay)</option>
            </select>
            <a className="text-blue-600 underline" href={`/api/pdf?path=${src}`} target="_blank" rel="noreferrer">
              open PDF
            </a>
            {sel.table_pages.length > 0 && (
              <span className="flex flex-wrap items-center gap-1">
                pages with tables:
                {sel.table_pages.slice(0, 30).map((p) => (
                  <button key={p} onClick={() => setPage(p)} className={`rounded border px-1.5 text-xs ${p === page ? "bg-slate-900 text-white" : ""}`}>
                    {p}
                  </button>
                ))}
                {sel.table_pages.length > 30 && <span>+{sel.table_pages.length - 30} more</span>}
              </span>
            )}
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="h-[80vh] overflow-auto rounded border bg-white">
              {view === "image" ? (
                <img key={`${sel.document_id}-${page}`} src={`/api/render?path=${src}&page=${page}&scale=1.6`} alt={`page ${page}`} className="w-full" />
              ) : (
                <iframe key={`${sel.document_id}-${page}-h`} title="page html" src={`/api/pagehtml?path=${src}&page=${page}&mode=overlay`} className="h-full w-full" />
              )}
            </div>
            <div className="h-[80vh] overflow-auto rounded border bg-white p-3">
              <h2 className="mb-2 text-sm font-semibold">Tables already extracted on page {page}</h2>
              {tables.length === 0 && <p className="text-sm text-slate-500">None written for this page (the run failed before it, or the page has no table).</p>}
              {tables.map((t) => (
                <div key={t.file} className="mb-4">
                  <div className="text-xs text-slate-500">{t.file}</div>
                  <pre className="overflow-auto whitespace-pre text-xs">{t.md}</pre>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
