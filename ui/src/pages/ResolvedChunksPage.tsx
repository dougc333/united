import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import StatusBadge from "../components/StatusBadge";

type SubTab = "chunks" | "comparison";

interface GroupDiff {
  before_chunks: number;
  after_chunks: number;
  near_dups_collapsed: number;
  total_sources: number;
}

interface ResolvedSummary {
  available: boolean;
  at?: string;
  before_chunks?: number;
  after_chunks?: number;
  near_dup_clusters?: number;
  near_dup_chunks_collapsed?: number;
  reduction_pct?: number;
  total_sources_preserved?: number;
  est_tokens_p50?: number;
  est_tokens_p95?: number;
  jaccard_min?: number;
  contain_min?: number;
  by_group?: Record<string, GroupDiff>;
}

interface MergedMember {
  chunk_id: string;
  source: string;
  exact_copies: number;
  similarity: number;
}

interface ResolvedChunk {
  chunk_id: string;
  group: string;
  pdf: string;
  source: string;
  file: string;
  pages: [number, number];
  est_tokens: number;
  near_dup_merged: number;
  extra_rows_added?: number;
  total_sources: number;
  sources: string[];
  merged_from: MergedMember[];
  text: string;
}

export default function ResolvedChunksPage() {
  const [tab, setTab] = useState<SubTab>("chunks");
  const [summary, setSummary] = useState<ResolvedSummary | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [groupFilter, setGroupFilter] = useState("");
  const [query, setQuery] = useState("");
  const [onlyMerged, setOnlyMerged] = useState(true);
  const [page, setPage] = useState(0);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [chunks, setChunks] = useState<{ total: number; items: ResolvedChunk[] }>({ total: 0, items: [] });
  const [preview, setPreview] = useState<{ source: string; page: number; title: string } | null>(null);
  const [verify, setVerify] = useState<{
    jsonl_path: string;
    jsonl_rel: string;
    line_number: number;
    table_md_path: string;
    layout_json_path: string;
    record: unknown;
  } | null>(null);

  const openVerify = (chunkId: string) =>
    apiGet<NonNullable<typeof verify>>(`/api/chunk-record?store=resolved&chunk_id=${encodeURIComponent(chunkId)}`)
      .then(setVerify)
      .catch((e) => setError(String(e)));

  const PAGE_SIZE = 30;

  const loadSummary = () =>
    apiGet<ResolvedSummary>("/api/resolved-summary")
      .then((d) => {
        setSummary(d);
        setError("");
      })
      .catch((e) => setError(String(e)));

  useEffect(() => {
    loadSummary();
  }, []);

  useEffect(() => {
    if (tab !== "chunks") return;
    const params = new URLSearchParams({
      offset: String(page * PAGE_SIZE),
      limit: String(PAGE_SIZE),
      only_merged: String(onlyMerged),
    });
    if (groupFilter) params.set("group", groupFilter);
    if (query.trim()) params.set("q", query.trim());
    apiGet<{ total: number; items: ResolvedChunk[] }>(`/api/resolved-chunks?${params.toString()}`)
      .then(setChunks)
      .catch((e) => setError(String(e)));
  }, [tab, groupFilter, query, onlyMerged, page, summary?.at]);

  const rerunResolve = async () => {
    setBusy(true);
    try {
      const rep = await apiPost<ResolvedSummary>("/api/resolve-chunks", {});
      setSummary(rep);
      setPage(0);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const groups = Object.keys(summary?.by_group ?? {}).sort();

  return (
    <main className="mx-auto max-w-6xl space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Resolved Chunks (Near-Duplicate Collapsed)</h1>
          <p className="text-sm text-slate-500">
            Post-processed from <code className="font-mono text-xs">chunks-ready.jsonl</code> (raw{" "}
            <a href="#/chunks" className="text-blue-600 underline">
              Chunks
            </a>{" "}
            preserved for before/after comparison)
            {summary?.at ? ` · ${new Date(summary.at).toLocaleString()}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setTab("chunks")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium ${
              tab === "chunks"
                ? "bg-slate-900 text-white"
                : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            Resolved Chunks
          </button>
          <button
            onClick={() => setTab("comparison")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium ${
              tab === "comparison"
                ? "bg-slate-900 text-white"
                : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
            }`}
          >
            Before vs After
          </button>
          <button
            disabled={busy}
            onClick={rerunResolve}
            className="rounded-md bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            {busy ? "Resolving…" : "Re-run Resolver"}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">{error}</div>
      )}

      {summary?.available && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Before (Exact Only)</div>
              <div className="mt-1 text-2xl font-bold text-slate-500">
                {(summary.before_chunks ?? 0).toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-emerald-800">After (Resolved)</div>
              <div className="mt-1 text-2xl font-bold text-emerald-700">
                {(summary.after_chunks ?? 0).toLocaleString()}
                <span className="ml-1.5 text-sm font-semibold text-emerald-600">
                  (-{summary.reduction_pct ?? 0}%)
                </span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Near-Dup Collapsed</div>
              <div className="mt-1 text-2xl font-bold text-indigo-700">
                {(summary.near_dup_chunks_collapsed ?? 0).toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Merged Clusters</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {(summary.near_dup_clusters ?? 0).toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Sources Preserved</div>
              <div className="mt-1 text-2xl font-bold text-blue-700">
                {(summary.total_sources_preserved ?? 0).toLocaleString()}
              </div>
            </div>
          </div>

          {tab === "comparison" && (
            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="border-b px-4 py-2">Group</th>
                    <th className="border-b px-3 py-2 text-right">Before (Chunks)</th>
                    <th className="border-b px-3 py-2 text-right">After (Resolved)</th>
                    <th className="border-b px-3 py-2 text-right">Near-Dups Collapsed</th>
                    <th className="border-b px-3 py-2 text-right">Total Sources</th>
                    <th className="border-b px-4 py-2">Inspect</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {groups.map((g) => {
                    const s = summary.by_group![g];
                    return (
                      <tr key={g} className="hover:bg-slate-50">
                        <td className="px-4 py-2 font-mono text-xs text-slate-800">{g}</td>
                        <td className="px-3 py-2 text-right text-slate-500">{s.before_chunks.toLocaleString()}</td>
                        <td className="px-3 py-2 text-right font-semibold text-emerald-700">
                          {s.after_chunks.toLocaleString()}
                        </td>
                        <td className="px-3 py-2 text-right text-indigo-700">
                          {s.near_dups_collapsed > 0 ? `-${s.near_dups_collapsed.toLocaleString()}` : "0"}
                        </td>
                        <td className="px-3 py-2 text-right text-blue-700">{s.total_sources.toLocaleString()}</td>
                        <td className="px-4 py-2 text-xs">
                          <button
                            className="text-indigo-700 hover:underline"
                            onClick={() => {
                              setGroupFilter(g);
                              setOnlyMerged(s.near_dups_collapsed > 0);
                              setPage(0);
                              setTab("chunks");
                            }}
                          >
                            view resolved
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {tab === "chunks" && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3 text-sm">
                <select
                  className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                  value={groupFilter}
                  onChange={(e) => {
                    setGroupFilter(e.target.value);
                    setPage(0);
                  }}
                >
                  <option value="">All groups</option>
                  {groups.map((g) => (
                    <option key={g} value={g}>
                      {g}
                    </option>
                  ))}
                </select>
                <input
                  className="w-64 rounded border border-slate-300 px-2.5 py-1 text-xs"
                  placeholder="Search resolved text or PDF…"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setPage(0);
                  }}
                />
                <label className="flex items-center gap-1.5 text-xs font-medium text-indigo-800">
                  <input
                    type="checkbox"
                    checked={onlyMerged}
                    onChange={(e) => {
                      setOnlyMerged(e.target.checked);
                      setPage(0);
                    }}
                  />
                  Only near-dup merged ({summary.near_dup_clusters ?? 0})
                </label>
                <span className="text-xs text-slate-500">
                  Showing {chunks.items.length} of {chunks.total.toLocaleString()}
                </span>
                <div className="ml-auto flex items-center gap-2 text-xs">
                  <button
                    className="rounded border px-2 py-1 disabled:opacity-40"
                    disabled={page === 0}
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                  >
                    Prev
                  </button>
                  <span>Page {page + 1}</span>
                  <button
                    className="rounded border px-2 py-1 disabled:opacity-40"
                    disabled={(page + 1) * PAGE_SIZE >= chunks.total}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </button>
                </div>
              </div>

              <div className="space-y-3">
                {chunks.items.map((c) => {
                  const isOpen = !!expanded[c.chunk_id];
                  return (
                    <div key={c.chunk_id} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          <code className="font-semibold text-slate-800">{c.chunk_id}</code>
                          <StatusBadge tone="success">{c.est_tokens} tok</StatusBadge>
                          <StatusBadge tone="info">{c.total_sources} sources</StatusBadge>
                          {c.near_dup_merged > 0 && (
                            <span className="rounded-full bg-indigo-100 px-2 py-0.5 font-semibold text-indigo-800">
                              +{c.near_dup_merged} near-dup merged
                            </span>
                          )}
                          {(c.extra_rows_added ?? 0) > 0 && (
                            <span className="rounded-full bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800">
                              +{c.extra_rows_added} rows recovered
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs text-slate-700 hover:bg-slate-50"
                            onClick={() => setExpanded((prev) => ({ ...prev, [c.chunk_id]: !prev[c.chunk_id] }))}
                          >
                            {isOpen ? "Hide sources" : `Show all ${c.total_sources} sources`}
                          </button>
                          <button
                            className="rounded border border-purple-300 bg-purple-50 px-2 py-0.5 text-xs font-medium text-purple-800 hover:bg-purple-100"
                            onClick={() => openVerify(c.chunk_id)}
                          >
                            Verify JSONL
                          </button>
                          <button
                            className="rounded border border-slate-300 px-2 py-0.5 text-xs text-blue-700 hover:bg-blue-50"
                            onClick={() =>
                              setPreview({
                                source: c.source,
                                page: c.pages[0],
                                title: `${c.pdf} (p.${c.pages[0]})`,
                              })
                            }
                          >
                            View PDF page
                          </button>
                        </div>
                      </div>

                      {isOpen && (
                        <div className="mb-3 rounded border border-indigo-100 bg-indigo-50/50 p-3 text-xs">
                          {c.merged_from.length > 0 && (
                            <div className="mb-2">
                              <div className="font-semibold text-indigo-900">Collapsed near-duplicate chunks:</div>
                              <ul className="mt-1 list-disc pl-5 font-mono text-[11px] text-indigo-800">
                                {c.merged_from.map((m) => (
                                  <li key={m.chunk_id}>
                                    {m.chunk_id} (sim {Math.round(m.similarity * 100)}%, {m.exact_copies} exact copies)
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                          <div className="font-semibold text-slate-700">All {c.sources.length} source PDFs:</div>
                          <div className="mt-1 flex flex-wrap gap-1.5 font-mono text-[11px] text-slate-600">
                            {c.sources.map((s) => (
                              <span key={s} className="rounded border border-slate-200 bg-white px-1.5 py-0.5">
                                {s}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      <div className="max-h-80 overflow-auto rounded bg-slate-50 p-3 font-mono text-xs">
                        {c.text.split("\n").map((line, i) => {
                          if (line.startsWith("Document:")) {
                            return (
                              <button
                                key={i}
                                type="button"
                                onClick={() => openVerify(c.chunk_id)}
                                className="block w-full text-left font-semibold text-sky-700 hover:underline"
                                title="Click to inspect stored chunk in dedup/chunks-resolved.jsonl"
                              >
                                {line}
                              </button>
                            );
                          }
                          if (line.startsWith("Section:")) {
                            return (
                              <button
                                key={i}
                                type="button"
                                onClick={() => openVerify(c.chunk_id)}
                                className="mt-0.5 block w-full whitespace-pre-wrap text-left font-medium text-purple-700 hover:underline"
                                title="Metadata context_above from layout.json — click to verify stored JSONL"
                              >
                                {line}
                              </button>
                            );
                          }
                          if (line.startsWith("Footnote:")) {
                            return (
                              <div key={i} className="mt-1 whitespace-pre-wrap font-medium text-amber-800">
                                {line}
                              </div>
                            );
                          }
                          return (
                            <div key={i} className="whitespace-pre-wrap text-slate-800">
                              {line || "\u00A0"}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </>
      )}

      {preview && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6"
          onClick={() => setPreview(null)}
        >
          <div
            className="max-h-[90vh] max-w-4xl overflow-auto rounded-lg bg-white p-4 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between gap-4">
              <div className="font-mono text-xs font-semibold text-slate-800">{preview.title}</div>
              <button
                className="rounded border px-2.5 py-1 text-xs hover:bg-slate-100"
                onClick={() => setPreview(null)}
              >
                Close
              </button>
            </div>
            <img
              src={`/api/render?path=${encodeURIComponent(preview.source)}&page=${preview.page}&scale=1.5`}
              alt={preview.title}
              className="mx-auto max-w-full rounded border border-slate-200"
            />
          </div>
        </div>
      )}
      {verify && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6"
          onClick={() => setVerify(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-4xl overflow-auto rounded-lg bg-white p-5 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between gap-4">
              <div>
                <div className="text-sm font-bold text-slate-900">Stored Chunk Verification</div>
                <div className="mt-0.5 font-mono text-xs text-purple-700">
                  {verify.jsonl_rel} : line {verify.line_number}
                </div>
              </div>
              <button
                className="rounded border px-2.5 py-1 text-xs hover:bg-slate-100"
                onClick={() => setVerify(null)}
              >
                Close
              </button>
            </div>
            <div className="mb-3 space-y-1 rounded border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-700">
              <div>
                <span className="font-semibold text-sky-700">JSONL path:</span> {verify.jsonl_path}:{verify.line_number}
              </div>
              <div>
                <span className="font-semibold text-purple-700">Metadata source:</span> {verify.layout_json_path}
              </div>
              <div>
                <span className="font-semibold text-emerald-700">Table source:</span> {verify.table_md_path}
              </div>
            </div>
            <pre className="max-h-[55vh] overflow-auto whitespace-pre-wrap rounded border border-slate-200 bg-slate-900 p-3 font-mono text-xs text-slate-100">
              {JSON.stringify(verify.record, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </main>
  );
}
