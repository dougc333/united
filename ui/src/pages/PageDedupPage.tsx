import React, { useEffect, useMemo, useState } from "react";
import { apiGet } from "../api/client";
import ScrollablePdfViewer, { type ZoomMode } from "../components/ScrollablePdfViewer";
import type {
  ExactDocGroup,
  PageClusterDetailResponse,
  PageClusterRow,
  PageClustersResponse,
  PageDedupSummaryResponse,
} from "../types";

const ZOOM_STEPS = [30, 40, 50, 75, 100, 125, 150, 175, 200];
type SubMode = "exact_docs" | "page_clusters";
type KindFilter = "all" | "text" | "image_only" | "boilerplate_blank";

function fmtBytes(n: number): string {
  if (!n) return "0 B";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

function nextZoom(cur: ZoomMode, dir: 1 | -1): number {
  const numeric = cur === "page-width" ? 100 : cur;
  if (dir === 1) return ZOOM_STEPS.find((z) => z > numeric) ?? ZOOM_STEPS[ZOOM_STEPS.length - 1];
  return [...ZOOM_STEPS].reverse().find((z) => z < numeric) ?? ZOOM_STEPS[0];
}

interface SimpleItem {
  path: string;
  name: string;
  dir: string;
  crawl_url?: string;
  size_bytes: number;
  page_num: number;
  doc_pages: number;
  is_canonical: boolean;
  exists: boolean;
}

interface SimplePdfPaneProps {
  side: "Left" | "Right";
  items: SimpleItem[];
  index: number;
  onIndexChange: (idx: number) => void;
  page: number;
  jumpToken: number;
  onPageJump: (p: number) => void;
  onUserScrollPage: (p: number) => void;
  zoom: ZoomMode;
  onZoomChange: (z: ZoomMode) => void;
  otherPath?: string;
  otherPageOffset?: number;
  highlightDiffs: boolean;
  showPageInOption?: boolean;
}

function SimplePdfPane({
  side,
  items,
  index,
  onIndexChange,
  page,
  jumpToken,
  onPageJump,
  onUserScrollPage,
  zoom,
  onZoomChange,
  otherPath,
  otherPageOffset = 0,
  highlightDiffs,
  showPageInOption,
}: SimplePdfPaneProps) {
  const item = items[index];
  const total = items.length;

  return (
    <section className="flex min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <span
            className={`rounded px-1.5 py-0.5 text-[11px] font-bold uppercase tracking-wide ${
              side === "Left" ? "bg-indigo-100 text-indigo-800" : "bg-teal-100 text-teal-800"
            }`}
          >
            {side}
          </span>
          <button
            type="button"
            disabled={index <= 0}
            onClick={() => onIndexChange(Math.max(0, index - 1))}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40"
          >
            ← Prev
          </button>
          <span className="min-w-[46px] text-center font-mono text-xs font-semibold text-slate-700">
            {total ? `${index + 1} / ${total}` : "0 / 0"}
          </span>
          <button
            type="button"
            disabled={index >= total - 1}
            onClick={() => onIndexChange(Math.min(total - 1, index + 1))}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40"
          >
            Next →
          </button>
          <select
            value={index}
            onChange={(e) => onIndexChange(Number(e.target.value))}
            className="ml-1 max-w-[230px] truncate rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
          >
            {items.map((m, i) => (
              <option key={`${m.path}#${m.page_num}#${i}`} value={i}>
                #{i + 1} {m.is_canonical ? "★ " : ""}
                {m.name}
                {showPageInOption ? ` (p.${m.page_num})` : ` (${fmtBytes(m.size_bytes)})`}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onZoomChange(nextZoom(zoom, -1))}
            className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
          >
            −
          </button>
          <button
            type="button"
            onClick={() => onZoomChange(100)}
            className="min-w-[48px] rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
          >
            {zoom === "page-width" ? "Fit" : `${zoom}%`}
          </button>
          <button
            type="button"
            onClick={() => onZoomChange(nextZoom(zoom, 1))}
            className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => onZoomChange(30)}
            className={`rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${
              zoom === 30
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            30%
          </button>
          <button
            type="button"
            onClick={() => onZoomChange("page-width")}
            className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
              zoom === "page-width"
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            Fit
          </button>

          <span className="mx-1 h-4 w-px bg-slate-300" />

          <button
            type="button"
            disabled={page <= 1}
            onClick={() => onPageJump(Math.max(1, page - 1))}
            className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-40"
          >
            ‹
          </button>
          <label className="flex items-center gap-1 text-[11px] text-slate-500">
            p.
            <input
              type="number"
              min={1}
              max={item?.doc_pages || undefined}
              value={page}
              onChange={(e) => onPageJump(Math.max(1, Number(e.target.value) || 1))}
              className="w-11 rounded border border-slate-300 bg-white px-1 py-0.5 text-center font-mono text-xs text-slate-800"
            />
            {item?.doc_pages ? <span className="font-mono text-[10px] text-slate-400">/{item.doc_pages}</span> : null}
          </label>
          <button
            type="button"
            disabled={Boolean(item?.doc_pages && page >= item.doc_pages)}
            onClick={() => onPageJump(item?.doc_pages ? Math.min(item.doc_pages, page + 1) : page + 1)}
            className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-40"
          >
            ›
          </button>

          {item && (
            <a
              href={`/api/pdf?path=${encodeURIComponent(item.path)}#page=${page}`}
              target="_blank"
              rel="noreferrer"
              className="ml-1 rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
            >
              Open ↗
            </a>
          )}
        </div>
      </div>

      {item && (
        <div className="space-y-1 border-b border-slate-200 bg-white px-3 py-1.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="truncate font-semibold text-slate-900" title={item.path}>
              {item.name}
            </span>
            <div className="flex shrink-0 items-center gap-1.5">
              {item.is_canonical && (
                <span className="rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-blue-800">
                  canonical
                </span>
              )}
              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                p.{page}/{item.doc_pages}
              </span>
              <span className="font-mono text-[11px] font-medium text-slate-600">{fmtBytes(item.size_bytes)}</span>
            </div>
          </div>
          {item.crawl_url && (
            <div className="flex items-center gap-1.5 text-[11px]">
              <span className="shrink-0 rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-indigo-700">
                URL
              </span>
              <a
                href={item.crawl_url}
                target="_blank"
                rel="noreferrer"
                className="truncate font-mono text-indigo-700 hover:underline"
                title={item.crawl_url}
              >
                {item.crawl_url}
              </a>
            </div>
          )}
          <div className="flex items-center gap-1.5 text-[10px]">
            <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 font-mono font-semibold text-slate-500">
              FILE
            </span>
            <span className="truncate font-mono text-slate-500" title={item.path}>
              {item.path}
            </span>
          </div>
        </div>
      )}

      {item && item.exists ? (
        <ScrollablePdfViewer
          path={item.path}
          totalPages={item.doc_pages || 1}
          page={page}
          jumpToken={jumpToken}
          zoom={zoom}
          highlightDiffs={highlightDiffs}
          otherPath={otherPath}
          otherPageOffset={otherPageOffset}
          onUserScrollPage={onUserScrollPage}
        />
      ) : (
        <div className="flex h-[calc(100vh-240px)] min-h-[540px] w-full items-center justify-center bg-slate-200 text-sm text-slate-500">
          {item ? `PDF not found: ${item.path}` : "Select a group or cluster"}
        </div>
      )}
    </section>
  );
}

export default function PageDedupPage() {
  const [mode, setMode] = useState<SubMode>("exact_docs");
  const [summary, setSummary] = useState<PageDedupSummaryResponse | null>(null);
  const [error, setError] = useState("");

  // Exact whole-doc groups state
  const [docSearch, setDocSearch] = useState("");
  const [selectedDocHash, setSelectedDocHash] = useState("");
  const [docLeftIdx, setDocLeftIdx] = useState(0);
  const [docRightIdx, setDocRightIdx] = useState(1);
  const [docLeftPage, setDocLeftPage] = useState(1);
  const [docRightPage, setDocRightPage] = useState(1);
  const [docLeftJump, setDocLeftJump] = useState(0);
  const [docRightJump, setDocRightJump] = useState(0);

  // Repeated page clusters state
  const [kindFilter, setKindFilter] = useState<KindFilter>("all");
  const [clusterQuery, setClusterQuery] = useState("");
  const [clusterOffset, setClusterOffset] = useState(0);
  const [clustersResp, setClustersResp] = useState<PageClustersResponse | null>(null);
  const [selectedBodyHash, setSelectedBodyHash] = useState("");
  const [clusterDetail, setClusterDetail] = useState<PageClusterDetailResponse | null>(null);
  const [occLeftIdx, setOccLeftIdx] = useState(0);
  const [occRightIdx, setOccRightIdx] = useState(1);
  const [occLeftPage, setOccLeftPage] = useState(1);
  const [occRightPage, setOccRightPage] = useState(1);
  const [occLeftJump, setOccLeftJump] = useState(0);
  const [occRightJump, setOccRightJump] = useState(0);

  // Shared viewer settings
  const [zoomLeft, setZoomLeft] = useState<ZoomMode>("page-width");
  const [zoomRight, setZoomRight] = useState<ZoomMode>("page-width");
  const [syncZoom, setSyncZoom] = useState(true);
  const [highlightDiffs, setHighlightDiffs] = useState(true);

  useEffect(() => {
    apiGet<PageDedupSummaryResponse>("/api/page-dedup/summary")
      .then((res) => {
        setSummary(res);
        if (res.exact_doc_groups.length) setSelectedDocHash(res.exact_doc_groups[0].doc_hash);
      })
      .catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    if (mode !== "page_clusters") return;
    apiGet<PageClustersResponse>(
      `/api/page-dedup/clusters?kind=${encodeURIComponent(kindFilter)}&q=${encodeURIComponent(clusterQuery)}&limit=100&offset=${clusterOffset}`
    )
      .then((res) => {
        setClustersResp(res);
        if (res.clusters.length && !res.clusters.some((c) => c.body_hash === selectedBodyHash)) {
          setSelectedBodyHash(res.clusters[0].body_hash);
        }
      })
      .catch((e) => setError(String(e)));
  }, [mode, kindFilter, clusterQuery, clusterOffset]);

  useEffect(() => {
    if (!selectedBodyHash) return;
    apiGet<PageClusterDetailResponse>(`/api/page-dedup/cluster/${encodeURIComponent(selectedBodyHash)}`)
      .then((res) => {
        setClusterDetail(res);
        setOccLeftIdx(0);
        const rIdx = res.occurrences.length > 1 ? 1 : 0;
        setOccRightIdx(rIdx);
        setOccLeftPage(res.occurrences[0]?.page_num ?? 1);
        setOccRightPage(res.occurrences[rIdx]?.page_num ?? 1);
        setOccLeftJump((t) => t + 1);
        setOccRightJump((t) => t + 1);
      })
      .catch(() => setClusterDetail(null));
  }, [selectedBodyHash]);

  const filteredDocGroups = useMemo<ExactDocGroup[]>(() => {
    if (!summary) return [];
    const q = docSearch.trim().toLowerCase();
    if (!q) return summary.exact_doc_groups;
    return summary.exact_doc_groups.filter(
      (g) => g.name.toLowerCase().includes(q) || g.members.some((m) => m.path.toLowerCase().includes(q))
    );
  }, [summary, docSearch]);

  const activeDocGroupIdx = useMemo(() => {
    if (!filteredDocGroups.length) return -1;
    const i = filteredDocGroups.findIndex((g) => g.doc_hash === selectedDocHash);
    return i >= 0 ? i : 0;
  }, [filteredDocGroups, selectedDocHash]);

  const activeDocGroup: ExactDocGroup | null = activeDocGroupIdx >= 0 ? filteredDocGroups[activeDocGroupIdx] : null;

  useEffect(() => {
    if (!activeDocGroup) return;
    setDocLeftIdx(0);
    setDocRightIdx(activeDocGroup.members.length > 1 ? 1 : 0);
    setDocLeftPage(1);
    setDocRightPage(1);
    setDocLeftJump((t) => t + 1);
    setDocRightJump((t) => t + 1);
  }, [activeDocGroup?.doc_hash]);

  const handleZoomLeft = (z: ZoomMode) => {
    setZoomLeft(z);
    if (syncZoom) setZoomRight(z);
  };
  const handleZoomRight = (z: ZoomMode) => {
    setZoomRight(z);
    if (syncZoom) setZoomLeft(z);
  };

  if (error) {
    return (
      <main className="mx-auto max-w-4xl p-6">
        <div className="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-900">{error}</div>
      </main>
    );
  }

  if (!summary) {
    return <main className="mx-auto max-w-4xl p-6 text-sm text-slate-500">Loading page-dedup DB…</main>;
  }

  const pctSaved = ((100 * summary.redundant_pages_removable) / Math.max(summary.total_pages, 1)).toFixed(1);

  // Convert active exact-doc group members into SimpleItem[]
  const docItems: SimpleItem[] = (activeDocGroup?.members ?? []).map((m) => ({
    path: m.path,
    name: m.name,
    dir: m.dir,
    crawl_url: m.crawl_url,
    size_bytes: m.size_bytes,
    page_num: 1,
    doc_pages: activeDocGroup?.page_count ?? 0,
    is_canonical: m.is_canonical,
    exists: m.exists,
  }));

  // Convert active page-cluster occurrences into SimpleItem[]
  const occItems: SimpleItem[] = (clusterDetail?.occurrences ?? []).map((o) => ({
    path: o.path,
    name: o.name,
    dir: o.dir,
    crawl_url: o.crawl_url,
    size_bytes: o.size_bytes,
    page_num: o.page_num,
    doc_pages: o.doc_pages,
    is_canonical: o.is_canonical,
    exists: o.exists,
  }));

  const stepPairSafe = (
    next: number,
    cur: number,
    other: number,
    total: number,
    setCur: (n: number) => void,
    setOther: (n: number) => void
  ) => {
    if (total > 1 && next === other) {
      const dir = next < cur ? -1 : 1;
      const skipped = next + dir;
      if (skipped >= 0 && skipped < total) {
        setCur(skipped);
      } else {
        setCur(next);
        setOther(next < total - 1 ? next + 1 : next - 1);
      }
      return;
    }
    setCur(next);
  };

  const selectOccLeft = (idx: number) => {
    const prev = occLeftIdx;
    stepPairSafe(
      idx,
      prev,
      occRightIdx,
      occItems.length,
      (n) => {
        setOccLeftIdx(n);
        setOccLeftPage(occItems[n]?.page_num ?? 1);
        setOccLeftJump((t) => t + 1);
      },
      (n) => {
        setOccRightIdx(n);
        setOccRightPage(occItems[n]?.page_num ?? 1);
        setOccRightJump((t) => t + 1);
      }
    );
  };

  const selectOccRight = (idx: number) => {
    const prev = occRightIdx;
    stepPairSafe(
      idx,
      prev,
      occLeftIdx,
      occItems.length,
      (n) => {
        setOccRightIdx(n);
        setOccRightPage(occItems[n]?.page_num ?? 1);
        setOccRightJump((t) => t + 1);
      },
      (n) => {
        setOccLeftIdx(n);
        setOccLeftPage(occItems[n]?.page_num ?? 1);
        setOccLeftJump((t) => t + 1);
      }
    );
  };

  return (
    <main className="mx-auto flex max-w-[1900px] flex-col gap-3 p-3">
      {/* Top KPI + Mode Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-slate-300 bg-slate-100 p-0.5">
            <button
              type="button"
              onClick={() => setMode("exact_docs")}
              className={`rounded px-3 py-1 text-xs font-semibold transition ${
                mode === "exact_docs" ? "bg-slate-900 text-white shadow-sm" : "text-slate-700 hover:text-slate-900"
              }`}
            >
              Exact Whole-Doc Duplicates ({summary.exact_doc_duplicate_groups})
            </button>
            <button
              type="button"
              onClick={() => setMode("page_clusters")}
              className={`rounded px-3 py-1 text-xs font-semibold transition ${
                mode === "page_clusters" ? "bg-slate-900 text-white shadow-sm" : "text-slate-700 hover:text-slate-900"
              }`}
            >
              Repeated Page Clusters ({summary.duplicate_page_clusters.toLocaleString()})
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
            <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
              {summary.total_docs.toLocaleString()} PDFs · {summary.total_pages.toLocaleString()}p
            </span>
            <span className="rounded bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800">
              {summary.exact_doc_duplicates_removable} removable exact PDFs
            </span>
            <span className="rounded bg-indigo-100 px-2 py-0.5 font-semibold text-indigo-800">
              {summary.redundant_pages_removable.toLocaleString()} redundant pages ({pctSaved}%)
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => setHighlightDiffs((v) => !v)}
            className={`rounded-md border px-2.5 py-1 text-xs font-semibold transition ${
              highlightDiffs
                ? "border-yellow-500 bg-yellow-300 text-slate-900 shadow-sm"
                : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            {highlightDiffs ? "Highlight diffs: ON" : "Highlight diffs: OFF"}
          </button>
          <label className="flex cursor-pointer items-center gap-1 text-slate-700">
            <input
              type="checkbox"
              checked={syncZoom}
              onChange={(e) => setSyncZoom(e.target.checked)}
              className="rounded border-slate-300"
            />
            Sync zoom
          </label>
        </div>
      </div>

      {/* MODE 1: Exact Whole-Doc Duplicates (97 groups) */}
      {mode === "exact_docs" && (
        <div className="grid gap-3 lg:grid-cols-[310px_minmax(0,1fr)]">
          <aside className="flex h-[calc(100vh-195px)] min-h-[580px] flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="space-y-1.5 border-b border-slate-200 bg-slate-50 p-2.5">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                <span>Exact Whole-Doc Groups ({filteredDocGroups.length})</span>
                <div className="flex gap-1">
                  <button
                    type="button"
                    disabled={activeDocGroupIdx <= 0}
                    onClick={() => setSelectedDocHash(filteredDocGroups[activeDocGroupIdx - 1].doc_hash)}
                    className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-[11px] disabled:opacity-40"
                  >
                    ←
                  </button>
                  <button
                    type="button"
                    disabled={activeDocGroupIdx < 0 || activeDocGroupIdx >= filteredDocGroups.length - 1}
                    onClick={() => setSelectedDocHash(filteredDocGroups[activeDocGroupIdx + 1].doc_hash)}
                    className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-[11px] disabled:opacity-40"
                  >
                    →
                  </button>
                </div>
              </div>
              <input
                type="search"
                value={docSearch}
                onChange={(e) => setDocSearch(e.target.value)}
                placeholder="Search exact dup filename…"
                className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs"
              />
            </div>
            <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
              {filteredDocGroups.map((g) => {
                const selected = activeDocGroup?.doc_hash === g.doc_hash;
                return (
                  <button
                    key={g.doc_hash}
                    type="button"
                    onClick={() => setSelectedDocHash(g.doc_hash)}
                    className={`flex w-full flex-col gap-0.5 px-3 py-2 text-left text-xs transition ${
                      selected ? "bg-slate-900 text-white" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                      <span className="font-bold">
                        #{g.id} · {g.size} docs
                      </span>
                      <span className={selected ? "text-emerald-300" : "text-emerald-700"}>
                        {g.page_count.toLocaleString()}p
                      </span>
                    </div>
                    <div className={`truncate font-medium ${selected ? "text-slate-100" : "text-slate-800"}`}>
                      {g.name}
                    </div>
                  </button>
                );
              })}
            </div>
          </aside>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <SimplePdfPane
              side="Left"
              items={docItems}
              index={docLeftIdx}
              onIndexChange={(n) =>
                stepPairSafe(n, docLeftIdx, docRightIdx, docItems.length, setDocLeftIdx, setDocRightIdx)
              }
              page={docLeftPage}
              jumpToken={docLeftJump}
              onPageJump={(p) => {
                setDocLeftPage(p);
                setDocLeftJump((t) => t + 1);
                setDocRightPage(p);
                setDocRightJump((t) => t + 1);
              }}
              onUserScrollPage={(p) => {
                setDocLeftPage(p);
                setDocRightPage(p);
                setDocRightJump((t) => t + 1);
              }}
              zoom={zoomLeft}
              onZoomChange={handleZoomLeft}
              otherPath={docItems[docRightIdx]?.path}
              highlightDiffs={highlightDiffs}
            />
            <SimplePdfPane
              side="Right"
              items={docItems}
              index={docRightIdx}
              onIndexChange={(n) =>
                stepPairSafe(n, docRightIdx, docLeftIdx, docItems.length, setDocRightIdx, setDocLeftIdx)
              }
              page={docRightPage}
              jumpToken={docRightJump}
              onPageJump={(p) => {
                setDocRightPage(p);
                setDocRightJump((t) => t + 1);
                setDocLeftPage(p);
                setDocLeftJump((t) => t + 1);
              }}
              onUserScrollPage={(p) => {
                setDocRightPage(p);
                setDocLeftPage(p);
                setDocLeftJump((t) => t + 1);
              }}
              zoom={zoomRight}
              onZoomChange={handleZoomRight}
              otherPath={docItems[docLeftIdx]?.path}
              highlightDiffs={highlightDiffs}
            />
          </div>
        </div>
      )}

      {/* MODE 2: Repeated Page Clusters (28,270 clusters from page_dedup.db) */}
      {mode === "page_clusters" && (
        <div className="grid gap-3 lg:grid-cols-[340px_minmax(0,1fr)]">
          <aside className="flex h-[calc(100vh-195px)] min-h-[580px] flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="space-y-1.5 border-b border-slate-200 bg-slate-50 p-2.5">
              <div className="flex items-center justify-between gap-2 text-xs font-semibold text-slate-700">
                <span>
                  Page Clusters ({clustersResp ? clustersResp.total.toLocaleString() : "…"})
                </span>
                <select
                  value={kindFilter}
                  onChange={(e) => {
                    setKindFilter(e.target.value as KindFilter);
                    setClusterOffset(0);
                  }}
                  className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-[11px] font-medium"
                >
                  <option value="all">Kind: All</option>
                  <option value="text">text</option>
                  <option value="image_only">image_only</option>
                  <option value="boilerplate_blank">boilerplate_blank</option>
                </select>
              </div>
              <input
                type="search"
                value={clusterQuery}
                onChange={(e) => {
                  setClusterQuery(e.target.value);
                  setClusterOffset(0);
                }}
                placeholder="Search sample text or PDF…"
                className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs"
              />
              {clustersResp && clustersResp.total > 100 && (
                <div className="flex items-center justify-between text-[11px] text-slate-500">
                  <button
                    type="button"
                    disabled={clusterOffset <= 0}
                    onClick={() => setClusterOffset(Math.max(0, clusterOffset - 100))}
                    className="rounded border border-slate-300 bg-white px-2 py-0.5 font-medium text-slate-700 disabled:opacity-40"
                  >
                    ← Prev 100
                  </button>
                  <span className="font-mono">
                    {clusterOffset + 1}–{Math.min(clusterOffset + 100, clustersResp.total)}
                  </span>
                  <button
                    type="button"
                    disabled={clusterOffset + 100 >= clustersResp.total}
                    onClick={() => setClusterOffset(clusterOffset + 100)}
                    className="rounded border border-slate-300 bg-white px-2 py-0.5 font-medium text-slate-700 disabled:opacity-40"
                  >
                    Next 100 →
                  </button>
                </div>
              )}
            </div>

            <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
              {(clustersResp?.clusters ?? []).map((c: PageClusterRow) => {
                const selected = selectedBodyHash === c.body_hash;
                return (
                  <button
                    key={c.body_hash}
                    type="button"
                    onClick={() => setSelectedBodyHash(c.body_hash)}
                    className={`flex w-full flex-col gap-0.5 px-3 py-2 text-left text-xs transition ${
                      selected ? "bg-slate-900 text-white" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                      <span className="font-bold">
                        {c.doc_count} docs · {c.page_count}p
                      </span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] ${
                          selected ? "bg-slate-700 text-slate-200" : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {c.kind}
                      </span>
                    </div>
                    <div className={`line-clamp-2 text-[11px] ${selected ? "text-slate-100" : "text-slate-800"}`}>
                      {c.sample_text || `${c.canonical_name} (p.${c.canonical_page})`}
                    </div>
                    <div className={`truncate font-mono text-[10px] ${selected ? "text-slate-400" : "text-slate-400"}`}>
                      {c.canonical_name} · p.{c.canonical_page}
                    </div>
                  </button>
                );
              })}
            </div>
          </aside>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <SimplePdfPane
              side="Left"
              items={occItems}
              index={occLeftIdx}
              onIndexChange={selectOccLeft}
              page={occLeftPage}
              jumpToken={occLeftJump}
              onPageJump={(p) => {
                setOccLeftPage(p);
                setOccLeftJump((t) => t + 1);
              }}
              onUserScrollPage={setOccLeftPage}
              zoom={zoomLeft}
              onZoomChange={handleZoomLeft}
              otherPath={occItems[occRightIdx]?.path}
              otherPageOffset={(occItems[occRightIdx]?.page_num ?? 1) - (occItems[occLeftIdx]?.page_num ?? 1)}
              highlightDiffs={highlightDiffs}
              showPageInOption
            />
            <SimplePdfPane
              side="Right"
              items={occItems}
              index={occRightIdx}
              onIndexChange={selectOccRight}
              page={occRightPage}
              jumpToken={occRightJump}
              onPageJump={(p) => {
                setOccRightPage(p);
                setOccRightJump((t) => t + 1);
              }}
              onUserScrollPage={setOccRightPage}
              zoom={zoomRight}
              onZoomChange={handleZoomRight}
              otherPath={occItems[occLeftIdx]?.path}
              otherPageOffset={(occItems[occLeftIdx]?.page_num ?? 1) - (occItems[occRightIdx]?.page_num ?? 1)}
              highlightDiffs={highlightDiffs}
              showPageInOption
            />
          </div>
        </div>
      )}
    </main>
  );
}
