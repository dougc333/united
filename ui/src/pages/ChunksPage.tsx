import React, { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import StatusBadge from "../components/StatusBadge";

type SubTab = "scorecard" | "chunks" | "dups" | "quarantine";

interface GroupGateStats {
  pdfs_scanned: number;
  pdfs_skipped_dup: number;
  logical_tables: number;
  table_dups_collapsed: number;
  quarantined: number;
  chunks_accepted: number;
  chunks_with_heading: number;
}

interface GateSummary {
  available: boolean;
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
  drop_reasons?: Record<string, number>;
  by_group?: Record<string, GroupGateStats>;
}

interface DupClusterInfo {
  key: string;
  group: string;
  dup_id: string;
  signals: string;
  canonical_path: string;
  canonical_pages: number;
  members: { path: string; pages: number }[];
}

interface ReadyChunk {
  chunk_id: string;
  group: string;
  pdf: string;
  source: string;
  file: string;
  kind: string;
  pages: [number, number];
  context_above: string;
  has_footnote: boolean;
  est_tokens: number;
  also_in: string[];
  dup_cluster?: DupClusterInfo | null;
  text: string;
}

interface QuarantineItem {
  group: string;
  pdf: string;
  source: string;
  file: string;
  pages: [number, number];
  reason: string;
  stats: { rows?: number; cols?: number; chars?: number; empty_ratio?: number };
  md_text?: string;
}

export default function ChunksPage() {
  const [tab, setTab] = useState<SubTab>("scorecard");
  const [summary, setSummary] = useState<GateSummary | null>(null);
  const [error, setError] = useState("");

  const [groupFilter, setGroupFilter] = useState("");
  const [query, setQuery] = useState("");
  const [reasonFilter, setReasonFilter] = useState("");
  const [page, setPage] = useState(0);

  const [chunks, setChunks] = useState<{ total: number; items: ReadyChunk[] }>({ total: 0, items: [] });
  const [openClusters, setOpenClusters] = useState<Record<string, boolean>>({});
  const [quarantine, setQuarantine] = useState<{ total: number; items: QuarantineItem[] }>({ total: 0, items: [] });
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
    apiGet<NonNullable<typeof verify>>(`/api/chunk-record?store=ready&chunk_id=${encodeURIComponent(chunkId)}`)
      .then(setVerify)
      .catch((e) => setError(String(e)));

  const PAGE_SIZE = 30;

  useEffect(() => {
    apiGet<GateSummary>("/api/chunk-gate-summary")
      .then((d) => {
        setSummary(d);
        setError("");
      })
      .catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    if (tab !== "chunks" && tab !== "dups") return;
    const params = new URLSearchParams({
      offset: String(page * PAGE_SIZE),
      limit: String(PAGE_SIZE),
    });
    if (tab === "dups") params.set("only_dups", "true");
    if (groupFilter) params.set("group", groupFilter);
    if (query.trim()) params.set("q", query.trim());
    apiGet<{ total: number; items: ReadyChunk[] }>(`/api/chunks?${params.toString()}`)
      .then(setChunks)
      .catch((e) => setError(String(e)));
  }, [tab, groupFilter, query, page]);

  useEffect(() => {
    if (tab !== "quarantine") return;
    const params = new URLSearchParams({
      offset: String(page * PAGE_SIZE),
      limit: String(PAGE_SIZE),
    });
    if (groupFilter) params.set("group", groupFilter);
    if (reasonFilter) params.set("reason", reasonFilter);
    apiGet<{ total: number; items: QuarantineItem[] }>(`/api/chunk-quarantine?${params.toString()}`)
      .then(setQuarantine)
      .catch((e) => setError(String(e)));
  }, [tab, groupFilter, reasonFilter, page]);

  const groups = Object.keys(summary?.by_group ?? {}).sort();
  const reasons = Object.keys(summary?.drop_reasons ?? {}).filter((r) => !r.startsWith("dup_"));

  const openGroupTab = (g: string, target: SubTab) => {
    setGroupFilter(g);
    setPage(0);
    setTab(target);
  };

  return (
    <main className="mx-auto max-w-6xl space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Chunk Quality Gate</h1>
          <p className="text-sm text-slate-500">
            Automated table audit, deduplication, and context-anchored RAG chunks
            {summary?.at ? ` · last run ${new Date(summary.at).toLocaleString()}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {(["scorecard", "chunks", "dups", "quarantine"] as SubTab[]).map((t) => (
            <button
              key={t}
              onClick={() => {
                setTab(t);
                setPage(0);
              }}
              className={`rounded-md px-3 py-1.5 text-sm font-medium capitalize ${
                tab === t
                  ? "bg-slate-900 text-white"
                  : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {t === "chunks" ? "Ready Chunks" : t === "dups" ? "Dups Collapsed" : t}
            </button>
          ))}
          <a
            href="#/workflows"
            className="rounded-md bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-800"
          >
            Run Gate
          </a>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-800">{error}</div>
      )}

      {summary && !summary.available && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-5 text-sm text-amber-900">
          No chunk-gate report found yet. Run <strong>Chunk Quality Gate</strong> from{" "}
          <a href="#/workflows" className="font-semibold underline">
            Workflows
          </a>{" "}
          or <code className="font-mono text-xs">python3 src/chunk_gate.py --all</code>.
        </div>
      )}

      {summary?.available && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Accepted Chunks</div>
              <div className="mt-1 text-2xl font-bold text-emerald-700">
                {(summary.total_chunks_accepted ?? 0).toLocaleString()}
              </div>
            </div>
            <button
              onClick={() => openGroupTab("", "dups")}
              className="rounded-lg border border-blue-200 bg-white p-3.5 text-left shadow-sm transition hover:bg-blue-50/60"
              title="Click to review all collapsed exact duplicate tables"
            >
              <div className="text-xs font-medium uppercase text-slate-500">Dups Collapsed →</div>
              <div className="mt-1 text-2xl font-bold text-blue-700 underline decoration-blue-300 underline-offset-4">
                {(summary.total_table_dups_collapsed ?? 0).toLocaleString()}
              </div>
            </button>
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Quarantined</div>
              <div className="mt-1 text-2xl font-bold text-amber-700">
                {(summary.total_quarantined ?? 0).toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Logical Tables</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {(summary.total_logical_tables ?? 0).toLocaleString()}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="text-xs font-medium uppercase text-slate-500">Tokens (p50 / p95)</div>
              <div className="mt-1 text-2xl font-bold text-slate-900">
                {summary.est_tokens_p50 ?? 0} / {summary.est_tokens_p95 ?? 0}
              </div>
            </div>
          </div>

          {tab === "scorecard" && (
            <div className="space-y-4">
              {summary.drop_reasons && (
                <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs">
                  <span className="font-semibold text-slate-700">Drop reasons:</span>
                  {Object.entries(summary.drop_reasons).map(([k, v]) => (
                    <button
                      key={k}
                      onClick={() => {
                        if (k === "dup_table_exact") {
                          openGroupTab("", "dups");
                        } else if (!k.startsWith("dup_")) {
                          setReasonFilter(k);
                          setGroupFilter("");
                          setPage(0);
                          setTab("quarantine");
                        }
                      }}
                      className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 font-mono text-slate-700 hover:bg-slate-100"
                    >
                      {k}: {v.toLocaleString()}
                    </button>
                  ))}
                </div>
              )}

              <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
                <table className="w-full border-collapse text-left text-sm">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-600">
                    <tr>
                      <th className="border-b px-4 py-2">Group</th>
                      <th className="border-b px-3 py-2 text-right">PDFs</th>
                      <th className="border-b px-3 py-2 text-right">Tables</th>
                      <th className="border-b px-3 py-2 text-right">Dups Collapsed</th>
                      <th className="border-b px-3 py-2 text-right">Quarantined</th>
                      <th className="border-b px-3 py-2 text-right">Accepted Chunks</th>
                      <th className="border-b px-4 py-2">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {groups.map((g) => {
                      const s = summary.by_group![g];
                      return (
                        <tr key={g} className="hover:bg-slate-50">
                          <td className="px-4 py-2 font-mono text-xs text-slate-800">{g}</td>
                          <td className="px-3 py-2 text-right text-xs text-slate-600">
                            {s.pdfs_scanned}
                            {s.pdfs_skipped_dup > 0 && (
                              <span className="text-slate-400"> (-{s.pdfs_skipped_dup} dup)</span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-right">{s.logical_tables.toLocaleString()}</td>
                          <td className="px-3 py-2 text-right">
                            {s.table_dups_collapsed > 0 ? (
                              <button
                                className="font-semibold text-blue-700 hover:underline"
                                onClick={() => openGroupTab(g, "dups")}
                              >
                                {s.table_dups_collapsed.toLocaleString()} →
                              </button>
                            ) : (
                              <span className="text-slate-400">0</span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-right text-amber-700">{s.quarantined.toLocaleString()}</td>
                          <td className="px-3 py-2 text-right font-semibold text-emerald-700">
                            {s.chunks_accepted.toLocaleString()}
                          </td>
                          <td className="px-4 py-2 text-xs">
                            <div className="flex items-center gap-2">
                              <button
                                className="text-emerald-700 hover:underline"
                                onClick={() => openGroupTab(g, "chunks")}
                              >
                                chunks
                              </button>
                              {s.quarantined > 0 && (
                                <button
                                  className="text-amber-700 hover:underline"
                                  onClick={() => openGroupTab(g, "quarantine")}
                                >
                                  quarantine ({s.quarantined})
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
            </div>
          )}

          {(tab === "chunks" || tab === "dups") && (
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
                  placeholder="Search chunk text or PDF name…"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setPage(0);
                  }}
                />
                <span className="text-xs text-slate-500">
                  Showing {chunks.items.length} of {chunks.total.toLocaleString()}{" "}
                  {tab === "dups" ? "duplicate groups (sorted by most copies collapsed)" : "chunks"}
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
                {chunks.items.map((c) => (
                  <div key={c.chunk_id} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <code className="font-semibold text-slate-800">{c.chunk_id}</code>
                        <StatusBadge tone="success">{c.est_tokens} tok</StatusBadge>
                        {c.also_in.length > 0 && (
                          <StatusBadge tone="info">+{c.also_in.length} deduped copies</StatusBadge>
                        )}
                        {c.dup_cluster && (
                          <button
                            type="button"
                            onClick={() =>
                              setOpenClusters((prev) => ({ ...prev, [c.chunk_id]: !prev[c.chunk_id] }))
                            }
                            className="rounded-full border border-teal-300 bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-800 hover:bg-teal-100"
                          >
                            Cluster ({c.dup_cluster.members.length} PDFs · longest {c.dup_cluster.canonical_pages}p) — {openClusters[c.chunk_id] ? "hide" : "browse"}
                          </button>
                        )}
                        {c.has_footnote && <StatusBadge tone="neutral">footnote</StatusBadge>}
                      </div>
                      <div className="flex items-center gap-2">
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
                    {tab === "dups" && c.also_in.length > 0 && (
                      <div className="mb-2.5 rounded border border-blue-100 bg-blue-50/50 p-2.5 text-xs">
                        <div className="font-semibold text-blue-900">
                          Collapsed {c.also_in.length} exact duplicate {c.also_in.length === 1 ? "table" : "tables"} into this canonical chunk:
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1.5 font-mono text-[11px] text-blue-800">
                          {c.also_in.map((src) => (
                            <span key={src} className="rounded border border-blue-200 bg-white px-1.5 py-0.5">
                              {src}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                    {c.dup_cluster && openClusters[c.chunk_id] && (
                      <div className="mb-2.5 rounded border border-teal-200 bg-teal-50/60 p-2.5 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-teal-900">
                            Duplicate cluster #{c.dup_cluster.dup_id} ({c.dup_cluster.signals}) — indexed longest PDF ({c.dup_cluster.canonical_pages}p); {c.dup_cluster.members.length - 1} shorter duplicate(s) unindexed:
                          </span>
                          <a
                            href={`#/duplicates/${encodeURIComponent(c.dup_cluster.group)}`}
                            className="font-medium text-teal-800 underline"
                          >
                            Open in Duplicates →
                          </a>
                        </div>
                        <div className="mt-1.5 space-y-1 font-mono text-[11px]">
                          {c.dup_cluster.members.map((m) => (
                            <div key={m.path} className="flex items-center justify-between gap-2 rounded bg-white px-2 py-1">
                              <span className="truncate text-slate-700">
                                {m.path === c.dup_cluster!.canonical_path && (
                                  <span className="mr-1.5 font-bold text-emerald-700">[indexed · longest]</span>
                                )}
                                {m.path.split("/").slice(-1)[0]} ({m.pages}p)
                              </span>
                              <button
                                type="button"
                                className="text-blue-600 hover:underline"
                                onClick={() =>
                                  setPreview({
                                    source: m.path,
                                    page: 1,
                                    title: `${m.path.split("/").slice(-1)[0]} (${m.pages}p — unindexed cluster member)`,
                                  })
                                }
                              >
                                Browse PDF
                              </button>
                            </div>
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
                              title="Click to inspect stored chunk in dedup/chunks-ready.jsonl"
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
                ))}
              </div>
            </div>
          )}

          {tab === "quarantine" && (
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
                <select
                  className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                  value={reasonFilter}
                  onChange={(e) => {
                    setReasonFilter(e.target.value);
                    setPage(0);
                  }}
                >
                  <option value="">All drop reasons</option>
                  {reasons.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
                <span className="text-xs text-slate-500">
                  {quarantine.total.toLocaleString()} quarantined items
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
                    disabled={(page + 1) * PAGE_SIZE >= quarantine.total}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-slate-50 uppercase text-slate-600">
                    <tr>
                      <th className="border-b px-4 py-2">Reason</th>
                      <th className="border-b px-4 py-2">Group / PDF</th>
                      <th className="border-b px-3 py-2">File / Page</th>
                      <th className="border-b px-3 py-2">Grid Stats</th>
                      <th className="border-b px-4 py-2">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {quarantine.items.map((q, idx) => (
                      <React.Fragment key={`${q.pdf}-${q.file}-${idx}`}>
                        <tr className="hover:bg-slate-50">
                          <td className="px-4 py-2">
                            <StatusBadge tone="danger">{q.reason}</StatusBadge>
                          </td>
                          <td className="px-4 py-2 font-mono">
                            <div className="text-slate-800">{q.pdf}</div>
                            <div className="text-[11px] text-slate-400">{q.group}</div>
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-700">
                            {q.file} (p.{q.pages[0]})
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-600">
                            {q.stats.rows ?? 0}r × {q.stats.cols ?? 0}c · {q.stats.chars ?? 0} chars ·{" "}
                            {Math.round((q.stats.empty_ratio ?? 0) * 100)}% empty
                          </td>
                          <td className="px-4 py-2">
                            <button
                              className="text-blue-600 hover:underline"
                              onClick={() =>
                                setPreview({
                                  source: q.source,
                                  page: q.pages[0],
                                  title: `${q.pdf} (${q.file}, p.${q.pages[0]} — ${q.reason})`,
                                })
                              }
                            >
                              View PDF page
                            </button>
                          </td>
                        </tr>
                        {q.md_text && (
                          <tr className="bg-slate-50/70">
                            <td colSpan={5} className="px-4 py-2">
                              <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded border border-slate-200 bg-white p-2.5 font-mono text-[11px] text-slate-700">
                                {q.md_text}
                              </pre>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    ))}
                  </tbody>
                </table>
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
