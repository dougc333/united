import React, { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import type {
  ExactPageClusterDetailResponse,
  ExactPageClusterRow,
  ExactPageClustersResponse,
  ExactPageReview,
  ExactPageReviewStatus,
  ExactPageSpotCheckResponse,
  PageOccurrence,
} from "../types";

const ZOOM_STEPS = [30, 40, 50, 75, 100, 125, 150, 175, 200];
type ZoomMode = "page-width" | number;
type KindFilter = "all" | "text" | "image_only" | "boilerplate_blank";
type StatusFilter = "all" | "unreviewed" | "approved" | "disapproved";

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

function iframePdfUrl(path: string, page: number, zoom: ZoomMode): string {
  const z = zoom === "page-width" ? "page-width" : String(zoom);
  const p = Math.max(1, page);
  return `/api/pdf?path=${encodeURIComponent(path)}&z=${encodeURIComponent(z)}&p=${p}#toolbar=1&navpanes=0&zoom=${z}&page=${p}`;
}

interface PdfIframePaneProps {
  side: "Left" | "Right";
  occurrences: PageOccurrence[];
  index: number;
  onIndexChange: (idx: number) => void;
  page: number;
  onPageChange: (p: number) => void;
  zoom: ZoomMode;
  onZoomChange: (z: ZoomMode) => void;
  otherIndex: number;
}

function PdfIframePane({
  side,
  occurrences,
  index,
  onIndexChange,
  page,
  onPageChange,
  zoom,
  onZoomChange,
  otherIndex,
}: PdfIframePaneProps) {
  const item = occurrences[index];
  const total = occurrences.length;

  return (
    <section className="flex min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
      {/* Pane Header: Prev/Next occurrence + selector + zoom + page controls */}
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
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
            title={`Previous occurrence in ${side} iframe`}
          >
            ← Prev
          </button>
          <span className="min-w-[48px] text-center font-mono text-xs font-semibold text-slate-700">
            {total ? `${index + 1} / ${total}` : "0 / 0"}
          </span>
          <button
            type="button"
            disabled={index >= total - 1}
            onClick={() => onIndexChange(Math.min(total - 1, index + 1))}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
            title={`Next occurrence in ${side} iframe`}
          >
            Next →
          </button>
          <select
            value={index}
            onChange={(e) => onIndexChange(Number(e.target.value))}
            className="ml-1 max-w-[230px] truncate rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
            aria-label={`${side} occurrence selector`}
          >
            {occurrences.map((o, i) => (
              <option key={`${o.path}#${o.page_num}#${i}`} value={i}>
                #{i + 1} {o.is_canonical ? "★ " : ""}
                {o.name} (p.{o.page_num})
                {i === otherIndex ? " [other pane]" : ""}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onZoomChange(nextZoom(zoom, -1))}
            className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
            title="Zoom out"
          >
            −
          </button>
          <button
            type="button"
            onClick={() => onZoomChange(100)}
            className="min-w-[48px] rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
            title="Reset zoom to 100%"
          >
            {zoom === "page-width" ? "Fit" : `${zoom}%`}
          </button>
          <button
            type="button"
            onClick={() => onZoomChange(nextZoom(zoom, 1))}
            className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs font-bold text-slate-700 hover:bg-slate-100"
            title="Zoom in"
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
            title="Zoom to 30%"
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
            title="Fit to pane width"
          >
            Fit
          </button>

          <span className="mx-1 h-4 w-px bg-slate-300" />

          <button
            type="button"
            disabled={page <= 1}
            onClick={() => onPageChange(Math.max(1, page - 1))}
            className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-40"
            title="Previous page"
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
              onChange={(e) => onPageChange(Math.max(1, Number(e.target.value) || 1))}
              className="w-11 rounded border border-slate-300 bg-white px-1 py-0.5 text-center font-mono text-xs text-slate-800"
            />
            {item?.doc_pages ? <span className="font-mono text-[10px] text-slate-400">/{item.doc_pages}</span> : null}
          </label>
          <button
            type="button"
            disabled={Boolean(item?.doc_pages && page >= item.doc_pages)}
            onClick={() => onPageChange(item?.doc_pages ? Math.min(item.doc_pages, page + 1) : page + 1)}
            className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-40"
            title="Next page"
          >
            ›
          </button>

          {item && (
            <a
              href={`/api/pdf?path=${encodeURIComponent(item.path)}#page=${page}`}
              target="_blank"
              rel="noreferrer"
              className="ml-1 rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
              title="Open PDF in new browser tab"
            >
              Open ↗
            </a>
          )}
        </div>
      </div>

      {/* Metadata Strip + Crawl URL */}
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
              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-700">
                matched p.{item.page_num}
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

      {/* Native PDF iframe */}
      <div className="relative h-[calc(100vh-250px)] min-h-[540px] w-full bg-slate-200">
        {item && item.exists ? (
          <iframe
            key={`${item.path}|${page}|${zoom}`}
            title={`${side} Exact Duplicate PDF: ${item.name}`}
            src={iframePdfUrl(item.path, page, zoom)}
            className="h-full w-full border-0"
          />
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-slate-500">
            {item ? `PDF not found on disk: ${item.path}` : "Select an exact-page duplicate cluster"}
          </div>
        )}
      </div>
    </section>
  );
}

export default function ExactPagesPage() {
  const [resp, setResp] = useState<ExactPageClustersResponse | null>(null);
  const [reviews, setReviews] = useState<Record<string, ExactPageReview>>({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const [kindFilter, setKindFilter] = useState<KindFilter>("all");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [showList, setShowList] = useState(true);
  const [autoNext, setAutoNext] = useState(false);
  const [syncZoom, setSyncZoom] = useState(true);
  const [spotMode, setSpotMode] = useState(false);
  const [spotSeed, setSpotSeed] = useState(42);
  const [spotClusters, setSpotClusters] = useState<ExactPageClusterRow[]>([]);
  const [autoApproved, setAutoApproved] = useState(false);

  const [selectedHash, setSelectedHash] = useState("");
  const [detail, setDetail] = useState<ExactPageClusterDetailResponse | null>(null);
  const [leftIdx, setLeftIdx] = useState(0);
  const [rightIdx, setRightIdx] = useState(1);
  const [leftPage, setLeftPage] = useState(1);
  const [rightPage, setRightPage] = useState(1);
  const [leftZoom, setLeftZoom] = useState<ZoomMode>("page-width");
  const [rightZoom, setRightZoom] = useState<ZoomMode>("page-width");
  const [noteDraft, setNoteDraft] = useState("");

  useEffect(() => {
    apiGet<ExactPageClustersResponse>(
      `/api/exact-pages/clusters?kind=${encodeURIComponent(kindFilter)}&status=${encodeURIComponent(statusFilter)}&q=${encodeURIComponent(query)}&limit=100&offset=${offset}`
    )
      .then((res) => {
        setResp(res);
        setReviews(res.reviews ?? {});
        setAutoApproved(Boolean(res.auto_approved));
        if (!spotMode) {
          if (res.clusters.length && !res.clusters.some((c) => c.exact_hash === selectedHash)) {
            setSelectedHash(res.clusters[0].exact_hash);
          } else if (!res.clusters.length) {
            setSelectedHash("");
            setDetail(null);
          }
        }
      })
      .catch((e) => setError(String(e)));
  }, [kindFilter, statusFilter, query, offset, spotMode]);

  useEffect(() => {
    if (!spotMode) return;
    apiGet<ExactPageSpotCheckResponse>(`/api/exact-pages/spot-check?n=20&seed=${spotSeed}`)
      .then((res) => {
        setSpotClusters(res.clusters);
        if (res.clusters.length) {
          setSelectedHash(res.clusters[0].exact_hash);
        }
      })
      .catch((e) => setError(String(e)));
  }, [spotMode, spotSeed]);

  useEffect(() => {
    if (!selectedHash) {
      setDetail(null);
      return;
    }
    setNoteDraft(reviews[selectedHash]?.note ?? "");
    apiGet<ExactPageClusterDetailResponse>(`/api/exact-pages/cluster/${encodeURIComponent(selectedHash)}`)
      .then((res) => {
        setDetail(res);
        const rIdx = res.occurrences.length > 1 ? 1 : 0;
        setLeftIdx(0);
        setRightIdx(rIdx);
        setLeftPage(res.occurrences[0]?.page_num ?? 1);
        setRightPage(res.occurrences[rIdx]?.page_num ?? 1);
      })
      .catch(() => setDetail(null));
  }, [selectedHash]);

  const clusters = spotMode ? spotClusters : resp?.clusters ?? [];
  const activeClusterIdx = clusters.findIndex((c) => c.exact_hash === selectedHash);
  const activeCluster: ExactPageClusterRow | null = activeClusterIdx >= 0 ? clusters[activeClusterIdx] : null;
  const activeStatus: ExactPageReviewStatus = selectedHash ? reviews[selectedHash]?.status ?? "" : "";
  const isRuleAutoApproved = autoApproved && activeStatus === "";

  const occurrences = detail?.occurrences ?? [];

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

  const handleLeftIdx = (idx: number) => {
    stepPairSafe(
      idx,
      leftIdx,
      rightIdx,
      occurrences.length,
      (n) => {
        setLeftIdx(n);
        setLeftPage(occurrences[n]?.page_num ?? 1);
      },
      (n) => {
        setRightIdx(n);
        setRightPage(occurrences[n]?.page_num ?? 1);
      }
    );
  };

  const handleRightIdx = (idx: number) => {
    stepPairSafe(
      idx,
      rightIdx,
      leftIdx,
      occurrences.length,
      (n) => {
        setRightIdx(n);
        setRightPage(occurrences[n]?.page_num ?? 1);
      },
      (n) => {
        setLeftIdx(n);
        setLeftPage(occurrences[n]?.page_num ?? 1);
      }
    );
  };

  const handleLeftZoom = (z: ZoomMode) => {
    setLeftZoom(z);
    if (syncZoom) setRightZoom(z);
  };
  const handleRightZoom = (z: ZoomMode) => {
    setRightZoom(z);
    if (syncZoom) setLeftZoom(z);
  };

  const stepCluster = (delta: -1 | 1) => {
    if (!clusters.length) return;
    const next = Math.min(Math.max(0, activeClusterIdx + delta), clusters.length - 1);
    setSelectedHash(clusters[next].exact_hash);
  };

  const saveReview = async (status: ExactPageReviewStatus, customNote?: string) => {
    if (!selectedHash) return;
    const note = customNote !== undefined ? customNote : noteDraft;
    setSaving(true);
    try {
      const res = await apiPost<{ ok: boolean; exact_hash: string; review: ExactPageReview | null }>(
        "/api/exact-pages/review",
        { exact_hash: selectedHash, status, note }
      );
      setReviews((prev) => {
        const next = { ...prev };
        if (res.review) next[res.exact_hash] = res.review;
        else delete next[res.exact_hash];
        return next;
      });
      if (autoNext && status !== "" && activeClusterIdx >= 0 && activeClusterIdx < clusters.length - 1) {
        setSelectedHash(clusters[activeClusterIdx + 1].exact_hash);
      }
    } catch (e) {
      alert(`Failed to save review: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setSaving(false);
    }
  };

  const toggleAutoApprove = async () => {
    const nextAction = autoApproved ? "clear_auto_approved" : "approve_all_unreviewed";
    if (
      !autoApproved &&
      !window.confirm(
        `Sign off on exact-hash deduplication and auto-approve all unreviewed clusters (${(resp?.total_clusters ?? 0).toLocaleString()} total, preserving any manual Disapproved overrides)?`
      )
    ) {
      return;
    }
    setSaving(true);
    try {
      const res = await apiPost<{ ok: boolean; auto_approved: boolean }>("/api/exact-pages/auto-approve", {
        action: nextAction,
      });
      setAutoApproved(res.auto_approved);
    } catch (e) {
      alert(`Auto-approve error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setSaving(false);
    }
  };

  const manualApprovedCount = Object.values(reviews).filter((r) => r.status === "approved").length;
  const disapprovedCount = Object.values(reviews).filter((r) => r.status === "disapproved").length;
  const approvedCount = autoApproved
    ? Math.max(0, (resp?.total_clusters ?? 0) - disapprovedCount)
    : manualApprovedCount;

  if (error) {
    return (
      <main className="mx-auto max-w-4xl p-6">
        <div className="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-900">{error}</div>
      </main>
    );
  }

  if (!resp) {
    return <main className="mx-auto max-w-4xl p-6 text-sm text-slate-500">Loading exact page duplicates…</main>;
  }

  return (
    <main className="mx-auto flex max-w-[1900px] flex-col gap-3 p-3">
      {/* Row 1: Cluster Nav + Filters + Progress */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowList((v) => !v)}
            className={`rounded-md border px-2.5 py-1 text-xs font-semibold ${
              showList
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
            }`}
          >
            {showList ? "Hide List" : `Clusters (${resp.total.toLocaleString()})`}
          </button>

          <button
            type="button"
            onClick={() => setSpotMode((v) => !v)}
            className={`rounded-md border px-2.5 py-1 text-xs font-semibold transition ${
              spotMode
                ? "border-indigo-600 bg-indigo-600 text-white shadow-sm"
                : "border-indigo-300 bg-indigo-50 text-indigo-800 hover:bg-indigo-100"
            }`}
            title="Stratified random sample of 20 clusters across text (2p, 3–20p, 21+p), image_only, and boilerplate_blank"
          >
            {spotMode ? "Spot-check 20: ON" : "Spot-check 20"}
          </button>
          {spotMode && (
            <button
              type="button"
              onClick={() => setSpotSeed((s) => s + 1)}
              className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
              title="Draw a fresh stratified sample of 20"
            >
              Resample ↻
            </button>
          )}

          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={activeClusterIdx <= 0}
              onClick={() => stepCluster(-1)}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
            >
              ← Prev Cluster
            </button>
            <span className="min-w-[100px] text-center font-mono text-xs font-bold text-slate-900">
              {activeCluster
                ? spotMode
                  ? `Spot ${activeClusterIdx + 1} / ${clusters.length}`
                  : `${offset + activeClusterIdx + 1} / ${resp.total.toLocaleString()}`
                : "0 / 0"}
            </span>
            <button
              type="button"
              disabled={activeClusterIdx < 0 || activeClusterIdx >= clusters.length - 1}
              onClick={() => stepCluster(1)}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Next Cluster →
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
            <span className="rounded bg-indigo-100 px-2 py-0.5 font-semibold text-indigo-800">
              {resp.total_clusters.toLocaleString()} exact-hash clusters
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-700">
              {resp.redundant_pages.toLocaleString()} redundant pages
            </span>
            {activeCluster && (
              <span className="rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">
                {activeCluster.doc_count} docs · {activeCluster.page_count}p · {activeCluster.kind}
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="search"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setOffset(0);
            }}
            placeholder="Search text or PDF…"
            className="w-40 rounded border border-slate-300 px-2 py-1 text-xs"
          />
          <select
            value={kindFilter}
            onChange={(e) => {
              setKindFilter(e.target.value as KindFilter);
              setOffset(0);
            }}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
          >
            <option value="all">Kind: All</option>
            <option value="text">text</option>
            <option value="image_only">image_only</option>
            <option value="boilerplate_blank">boilerplate_blank</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as StatusFilter);
              setOffset(0);
            }}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
          >
            <option value="all">Review: All</option>
            <option value="unreviewed">Unreviewed</option>
            <option value="approved">Approved ({approvedCount})</option>
            <option value="disapproved">Disapproved ({disapprovedCount})</option>
          </select>
          <label className="flex cursor-pointer items-center gap-1 text-slate-700">
            <input
              type="checkbox"
              checked={syncZoom}
              onChange={(e) => setSyncZoom(e.target.checked)}
              className="rounded border-slate-300"
            />
            Sync zoom
          </label>
          <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[11px] font-semibold text-white">
            ✓ {approvedCount} · ✗ {disapprovedCount}
          </span>
        </div>
      </div>

      {/* Row 2: Approve / Disapprove Bar */}
      {activeCluster && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-sm">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={saving}
              onClick={() => saveReview("approved")}
              className={`rounded-md px-3.5 py-1.5 text-xs font-semibold transition ${
                activeStatus === "approved"
                  ? "bg-emerald-600 text-white shadow-sm"
                  : "border border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
              }`}
            >
              {activeStatus === "approved" ? "✓ Approved exact duplicate" : "Approve"}
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => saveReview("disapproved")}
              className={`rounded-md px-3.5 py-1.5 text-xs font-semibold transition ${
                activeStatus === "disapproved"
                  ? "bg-rose-600 text-white shadow-sm"
                  : "border border-rose-300 bg-rose-50 text-rose-800 hover:bg-rose-100"
              }`}
            >
              {activeStatus === "disapproved" ? "✗ Disapproved" : "Disapprove"}
            </button>
            {activeStatus && (
              <button
                type="button"
                disabled={saving}
                onClick={() => {
                  setNoteDraft("");
                  saveReview("", "");
                }}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
              >
                Clear
              </button>
            )}
            {isRuleAutoApproved && (
              <span className="rounded-md bg-emerald-100 px-2 py-1 text-[11px] font-semibold text-emerald-800">
                ✓ Auto-approved by exact_hash rule
              </span>
            )}
            <span className="mx-1 hidden h-5 w-px bg-slate-200 sm:inline-block" />
            <button
              type="button"
              disabled={saving}
              onClick={toggleAutoApprove}
              className={`rounded-md border px-2.5 py-1.5 text-xs font-semibold transition ${
                autoApproved
                  ? "border-emerald-500 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                  : "border-slate-300 bg-slate-900 text-white hover:bg-slate-800"
              }`}
              title="Sign off on exact-hash deduplication for all unreviewed clusters (keeps manual Disapproved overrides)"
            >
              {autoApproved ? "✓ Auto-approve ON (Undo)" : "Auto-approve all unreviewed"}
            </button>
            <span className="font-mono text-[11px] text-slate-400">
              exact_hash: {activeCluster.exact_hash}
            </span>
          </div>

          <div className="flex flex-1 flex-wrap items-center justify-end gap-2">
            <input
              type="text"
              value={noteDraft}
              onChange={(e) => setNoteDraft(e.target.value)}
              onBlur={() => {
                if (activeStatus || noteDraft.trim()) {
                  saveReview(activeStatus, noteDraft);
                }
              }}
              placeholder="Optional note…"
              className="min-w-[200px] max-w-md flex-1 rounded border border-slate-300 px-2.5 py-1 text-xs"
            />
            <label className="flex cursor-pointer items-center gap-1 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={autoNext}
                onChange={(e) => setAutoNext(e.target.checked)}
                className="rounded border-slate-300"
              />
              Auto-next cluster
            </label>
          </div>
        </div>
      )}

      {/* Row 3: Optional Sidebar + 2 Side-by-Side PDF iframes */}
      <div className={`grid gap-3 ${showList ? "lg:grid-cols-[310px_minmax(0,1fr)]" : "grid-cols-1"}`}>
        {showList && (
          <aside className="flex h-[calc(100vh-250px)] min-h-[540px] flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700">
              <span>Exact Page Clusters ({resp.total.toLocaleString()})</span>
              {resp.total > 100 && (
                <div className="flex items-center gap-1 font-mono text-[11px]">
                  <button
                    type="button"
                    disabled={offset <= 0}
                    onClick={() => setOffset(Math.max(0, offset - 100))}
                    className="rounded border border-slate-300 bg-white px-1.5 py-0.5 disabled:opacity-40"
                  >
                    ←
                  </button>
                  <span>
                    {offset + 1}–{Math.min(offset + 100, resp.total)}
                  </span>
                  <button
                    type="button"
                    disabled={offset + 100 >= resp.total}
                    onClick={() => setOffset(offset + 100)}
                    className="rounded border border-slate-300 bg-white px-1.5 py-0.5 disabled:opacity-40"
                  >
                    →
                  </button>
                </div>
              )}
            </div>

            <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
              {clusters.map((c) => {
                const st = reviews[c.exact_hash]?.status ?? "";
                const selected = c.exact_hash === selectedHash;
                return (
                  <button
                    key={c.exact_hash}
                    type="button"
                    onClick={() => setSelectedHash(c.exact_hash)}
                    className={`flex w-full flex-col gap-0.5 px-3 py-2 text-left text-xs transition ${
                      selected ? "bg-slate-900 text-white" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                      <span className="font-bold">
                        {c.doc_count} docs · {c.page_count}p
                      </span>
                      <div className="flex items-center gap-1">
                        {st === "approved" && (
                          <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                            ✓ ok
                          </span>
                        )}
                        {st === "disapproved" && (
                          <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700">
                            ✗ no
                          </span>
                        )}
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] ${
                            selected ? "bg-slate-700 text-slate-200" : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {c.kind}
                        </span>
                      </div>
                    </div>
                    <div className={`line-clamp-2 text-[11px] ${selected ? "text-slate-100" : "text-slate-800"}`}>
                      {c.sample_text || `${c.canonical_name} (p.${c.canonical_page})`}
                    </div>
                    <div className="truncate font-mono text-[10px] text-slate-400">
                      {c.canonical_name} · p.{c.canonical_page}
                    </div>
                  </button>
                );
              })}
              {!clusters.length && (
                <div className="p-6 text-center text-xs text-slate-400">No exact-page clusters match this filter.</div>
              )}
            </div>
          </aside>
        )}

        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          <PdfIframePane
            side="Left"
            occurrences={occurrences}
            index={leftIdx}
            onIndexChange={handleLeftIdx}
            page={leftPage}
            onPageChange={setLeftPage}
            zoom={leftZoom}
            onZoomChange={handleLeftZoom}
            otherIndex={rightIdx}
          />
          <PdfIframePane
            side="Right"
            occurrences={occurrences}
            index={rightIdx}
            onIndexChange={handleRightIdx}
            page={rightPage}
            onPageChange={setRightPage}
            zoom={rightZoom}
            onZoomChange={handleRightZoom}
            otherIndex={leftIdx}
          />
        </div>
      </div>
    </main>
  );
}
