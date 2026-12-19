import React, { useEffect, useMemo, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import ScrollablePdfViewer, { type ZoomMode } from "../components/ScrollablePdfViewer";
import type {
  DuplicateGroup,
  DuplicateMember,
  DuplicateReview,
  DuplicateReviewStatus,
  DuplicatesResponse,
  PageCompareResult,
} from "../types";

const ZOOM_STEPS = [30, 40, 50, 75, 100, 125, 150, 175, 200];

type FilterStatus = "all" | "unreviewed" | "confirmed" | "not_duplicate" | "partial";
type FilterSignal = "all" | "tables" | "shingles" | "both";

function fmtBytes(n: number): string {
  if (!n) return "0 B";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

function nextZoom(cur: ZoomMode, dir: 1 | -1): number {
  const numeric = cur === "page-width" ? 100 : cur;
  if (dir === 1) {
    return ZOOM_STEPS.find((z) => z > numeric) ?? ZOOM_STEPS[ZOOM_STEPS.length - 1];
  }
  const smaller = [...ZOOM_STEPS].reverse().find((z) => z < numeric);
  return smaller ?? ZOOM_STEPS[0];
}

interface PdfPaneProps {
  side: "Left" | "Right";
  members: DuplicateMember[];
  index: number;
  onIndexChange: (idx: number) => void;
  zoom: ZoomMode;
  onZoomChange: (z: ZoomMode) => void;
  page: number;
  jumpToken: number;
  onPageJump: (p: number) => void;
  onUserScrollPage: (p: number) => void;
  otherIndex: number;
  otherPath?: string;
  highlightDiffs: boolean;
  totalPages: number;
  diffPagesSet?: Set<number>;
}

function PdfPane({
  side,
  members,
  index,
  onIndexChange,
  zoom,
  onZoomChange,
  page,
  jumpToken,
  onPageJump,
  onUserScrollPage,
  otherIndex,
  otherPath,
  highlightDiffs,
  totalPages,
  diffPagesSet,
}: PdfPaneProps) {
  const doc = members[index];
  const total = members.length;

  return (
    <section className="flex min-w-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
      {/* Row 1: Doc Prev/Next + Selector + Open */}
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
            title={`Previous document in ${side} viewer`}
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
            title={`Next document in ${side} viewer`}
          >
            Next →
          </button>
          <select
            value={index}
            onChange={(e) => onIndexChange(Number(e.target.value))}
            className="ml-1 max-w-[240px] truncate rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800"
            aria-label={`${side} document selector`}
          >
            {members.map((m, i) => (
              <option key={m.path} value={i}>
                #{i + 1} {m.is_canonical ? "★ " : ""}
                {m.name} ({fmtBytes(m.size_bytes)})
                {i === otherIndex ? " [other pane]" : ""}
              </option>
            ))}
          </select>
        </div>

        {/* Zoom & Page controls */}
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
            className="min-w-[50px] rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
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
            onClick={() => onPageJump(Math.max(1, page - 1))}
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
              max={totalPages || undefined}
              value={page}
              onChange={(e) => onPageJump(Math.max(1, Number(e.target.value) || 1))}
              className="w-11 rounded border border-slate-300 bg-white px-1 py-0.5 text-center font-mono text-xs text-slate-800"
            />
            {totalPages ? <span className="font-mono text-[10px] text-slate-400">/{totalPages}</span> : null}
          </label>
          <button
            type="button"
            disabled={totalPages > 0 && page >= totalPages}
            onClick={() => onPageJump(totalPages > 0 ? Math.min(totalPages, page + 1) : page + 1)}
            className="rounded border border-slate-300 bg-white px-1.5 py-0.5 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-40"
            title="Next page"
          >
            ›
          </button>

          {doc && (
            <a
              href={`/api/pdf?path=${encodeURIComponent(doc.path)}#page=${page}`}
              target="_blank"
              rel="noreferrer"
              className="ml-1 rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
              title="Open native PDF in new browser tab"
            >
              Open ↗
            </a>
          )}
        </div>
      </div>

      {/* Row 2: Active document metadata + Crawl URL */}
      {doc && (
        <div className="space-y-1 border-b border-slate-200 bg-white px-3 py-1.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="truncate font-semibold text-slate-900" title={doc.path}>
              {doc.name}
            </span>
            <div className="flex shrink-0 items-center gap-1.5">
              {doc.is_canonical && (
                <span className="rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-blue-800">
                  canonical
                </span>
              )}
              {doc.signals.map((sig) => (
                <span
                  key={sig}
                  className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700"
                >
                  {sig}
                </span>
              ))}
              <span className="font-mono text-[11px] font-medium text-slate-600">{fmtBytes(doc.size_bytes)}</span>
            </div>
          </div>
          {doc.crawl_url && (
            <div className="flex items-center gap-1.5 text-[11px]">
              <span className="shrink-0 rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-indigo-700">
                URL
              </span>
              <a
                href={doc.crawl_url}
                target="_blank"
                rel="noreferrer"
                className="truncate font-mono text-indigo-700 hover:underline"
                title={doc.crawl_url}
              >
                {doc.crawl_url}
              </a>
            </div>
          )}
          <div className="flex items-center gap-1.5 text-[10px]">
            <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 font-mono font-semibold text-slate-500">
              FILE
            </span>
            <span className="truncate font-mono text-slate-500" title={doc.path}>
              {doc.path}
            </span>
          </div>
        </div>
      )}

      {/* Row 3: Continuous scrollable & zoomable PDF viewer */}
      {doc && doc.exists ? (
        <ScrollablePdfViewer
          path={doc.path}
          totalPages={totalPages || doc.page_count || 1}
          page={page}
          jumpToken={jumpToken}
          zoom={zoom}
          highlightDiffs={highlightDiffs}
          otherPath={otherPath}
          diffPagesSet={diffPagesSet}
          onUserScrollPage={onUserScrollPage}
        />
      ) : (
        <div className="flex h-[calc(100vh-240px)] min-h-[540px] w-full items-center justify-center bg-slate-200 text-sm text-slate-500">
          {doc ? `PDF file not found on disk: ${doc.path}` : "No document selected"}
        </div>
      )}
    </section>
  );
}

export default function DuplicatesPage() {
  const [data, setData] = useState<DuplicatesResponse | null>(null);
  const [error, setError] = useState("");
  const [reviews, setReviews] = useState<Record<string, DuplicateReview>>({});
  const [saving, setSaving] = useState(false);

  const [filterStatus, setFilterStatus] = useState<FilterStatus>("all");
  const [filterSignal, setFilterSignal] = useState<FilterSignal>("all");
  const [search, setSearch] = useState("");
  const [showList, setShowList] = useState(false);
  const [autoNext, setAutoNext] = useState(false);
  const [syncView, setSyncView] = useState(true);
  const [highlightDiffs, setHighlightDiffs] = useState(true);

  const [selectedCanonical, setSelectedCanonical] = useState<string>("");
  const [leftIdx, setLeftIdx] = useState(0);
  const [rightIdx, setRightIdx] = useState(1);
  const [leftZoom, setLeftZoom] = useState<ZoomMode>("page-width");
  const [rightZoom, setRightZoom] = useState<ZoomMode>("page-width");
  const [leftPage, setLeftPage] = useState(1);
  const [rightPage, setRightPage] = useState(1);
  const [leftJumpToken, setLeftJumpToken] = useState(0);
  const [rightJumpToken, setRightJumpToken] = useState(0);
  const [noteDraft, setNoteDraft] = useState("");
  const [cmp, setCmp] = useState<PageCompareResult | null>(null);
  const [cmpLoading, setCmpLoading] = useState(false);

  useEffect(() => {
    apiGet<DuplicatesResponse>("/api/duplicates")
      .then((res) => {
        setData(res);
        setReviews(res.reviews ?? {});
        if (res.groups.length) {
          setSelectedCanonical(res.groups[0].canonical);
        }
      })
      .catch((e) => setError(String(e)));
  }, []);

  const filteredGroups = useMemo<DuplicateGroup[]>(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.groups.filter((g) => {
      const rev = reviews[g.canonical]?.status ?? "";
      if (filterStatus === "unreviewed" && rev !== "") return false;
      if (filterStatus !== "all" && filterStatus !== "unreviewed" && rev !== filterStatus) return false;
      if (filterSignal === "tables" && !g.signals.includes("tables")) return false;
      if (filterSignal === "shingles" && !g.signals.includes("shingles")) return false;
      if (filterSignal === "both" && !(g.signals.includes("tables") && g.signals.includes("shingles"))) return false;
      if (q) {
        const hit =
          g.name.toLowerCase().includes(q) ||
          g.canonical.toLowerCase().includes(q) ||
          g.members.some((m) => m.name.toLowerCase().includes(q) || m.path.toLowerCase().includes(q));
        if (!hit) return false;
      }
      return true;
    });
  }, [data, reviews, filterStatus, filterSignal, search]);

  const activeIndex = useMemo(() => {
    if (!filteredGroups.length) return -1;
    const idx = filteredGroups.findIndex((g) => g.canonical === selectedCanonical);
    return idx >= 0 ? idx : 0;
  }, [filteredGroups, selectedCanonical]);

  const activeGroup: DuplicateGroup | null = activeIndex >= 0 ? filteredGroups[activeIndex] : null;

  // Reset pane indices & note when switching active duplicate group
  useEffect(() => {
    if (!activeGroup) return;
    setLeftIdx(0);
    setRightIdx(activeGroup.members.length > 1 ? 1 : 0);
    setLeftPage(1);
    setRightPage(1);
    setNoteDraft(reviews[activeGroup.canonical]?.note ?? "");
  }, [activeGroup?.canonical]);

  const counts = useMemo(() => {
    const groups = data?.groups ?? [];
    let confirmed = 0;
    let notDup = 0;
    let partial = 0;
    for (const g of groups) {
      const s = reviews[g.canonical]?.status ?? "";
      if (s === "confirmed") confirmed++;
      else if (s === "not_duplicate") notDup++;
      else if (s === "partial") partial++;
    }
    const reviewed = confirmed + notDup + partial;
    return { total: groups.length, confirmed, notDup, partial, reviewed, unreviewed: groups.length - reviewed };
  }, [data, reviews]);

  const selectGroup = (g: DuplicateGroup) => {
    setSelectedCanonical(g.canonical);
  };

  const stepGroup = (delta: -1 | 1) => {
    if (!filteredGroups.length) return;
    const next = Math.min(Math.max(0, activeIndex + delta), filteredGroups.length - 1);
    selectGroup(filteredGroups[next]);
  };

  const saveReview = async (status: DuplicateReviewStatus, customNote?: string) => {
    if (!activeGroup) return;
    const note = customNote !== undefined ? customNote : noteDraft;
    setSaving(true);
    try {
      const res = await apiPost<{ ok: boolean; canonical: string; review: DuplicateReview | null }>(
        "/api/duplicates/review",
        { canonical: activeGroup.canonical, status, note }
      );
      setReviews((prev) => {
        const next = { ...prev };
        if (res.review) next[res.canonical] = res.review;
        else delete next[res.canonical];
        return next;
      });
      if (autoNext && status !== "" && activeIndex < filteredGroups.length - 1) {
        selectGroup(filteredGroups[activeIndex + 1]);
      }
    } catch (e) {
      alert(`Failed to save review: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setSaving(false);
    }
  };

  const handleLeftIdx = (next: number) => {
    setLeftIdx(next);
    const n = activeGroup?.members.length ?? 0;
    if (n > 1 && next === rightIdx) {
      setRightIdx(next < n - 1 ? next + 1 : next - 1);
    }
  };
  const handleRightIdx = (next: number) => {
    const n = activeGroup?.members.length ?? 0;
    if (n > 1 && next === leftIdx) {
      // Skip past leftIdx in the direction of movement so Prev/Next never self-compares
      const dir = next < rightIdx ? -1 : 1;
      const skipped = next + dir;
      if (skipped >= 0 && skipped < n) {
        setRightIdx(skipped);
      } else {
        setRightIdx(next);
        setLeftIdx(next < n - 1 ? next + 1 : next - 1);
      }
      return;
    }
    setRightIdx(next);
  };

  const leftDoc = activeGroup?.members[leftIdx];
  const rightDoc = activeGroup?.members[rightIdx];
  const leftTotalPages = cmp?.left_pages ?? leftDoc?.page_count ?? 1;
  const rightTotalPages = cmp?.right_pages ?? rightDoc?.page_count ?? 1;

  const handleLeftZoom = (z: ZoomMode) => {
    setLeftZoom(z);
    if (syncView) setRightZoom(z);
  };
  const handleRightZoom = (z: ZoomMode) => {
    setRightZoom(z);
    if (syncView) setLeftZoom(z);
  };
  const handleLeftPageJump = (p: number) => {
    const clampedL = Math.min(Math.max(1, p), Math.max(1, leftTotalPages));
    setLeftPage(clampedL);
    setLeftJumpToken((t) => t + 1);
    if (syncView) {
      setRightPage(Math.min(clampedL, Math.max(1, rightTotalPages)));
      setRightJumpToken((t) => t + 1);
    }
  };
  const handleRightPageJump = (p: number) => {
    const clampedR = Math.min(Math.max(1, p), Math.max(1, rightTotalPages));
    setRightPage(clampedR);
    setRightJumpToken((t) => t + 1);
    if (syncView) {
      setLeftPage(Math.min(clampedR, Math.max(1, leftTotalPages)));
      setLeftJumpToken((t) => t + 1);
    }
  };
  const handleLeftScrollPage = (p: number) => {
    setLeftPage(p);
    if (syncView) {
      const clampedR = Math.min(p, Math.max(1, rightTotalPages));
      setRightPage(clampedR);
      setRightJumpToken((t) => t + 1);
    }
  };
  const handleRightScrollPage = (p: number) => {
    setRightPage(p);
    if (syncView) {
      const clampedL = Math.min(p, Math.max(1, leftTotalPages));
      setLeftPage(clampedL);
      setLeftJumpToken((t) => t + 1);
    }
  };

  const activeReviewStatus: DuplicateReviewStatus = activeGroup
    ? reviews[activeGroup.canonical]?.status ?? ""
    : "";

  const sameFile = Boolean(leftDoc && rightDoc && leftDoc.path === rightDoc.path);
  const sizeDelta =
    leftDoc && rightDoc ? rightDoc.size_bytes - leftDoc.size_bytes : null;

  useEffect(() => {
    if (!leftDoc || !rightDoc || !leftDoc.exists || !rightDoc.exists || sameFile) {
      setCmp(null);
      setCmpLoading(false);
      return;
    }
    let active = true;
    setCmpLoading(true);
    setCmp(null);
    apiGet<PageCompareResult>(
      `/api/duplicates/compare?left=${encodeURIComponent(leftDoc.path)}&right=${encodeURIComponent(rightDoc.path)}`
    )
      .then((res) => {
        if (active) setCmp(res);
      })
      .catch(() => {
        if (active) setCmp(null);
      })
      .finally(() => {
        if (active) setCmpLoading(false);
      });
    return () => {
      active = false;
    };
  }, [leftDoc?.path, rightDoc?.path]);

  const diffPages = useMemo<number[]>(() => {
    if (!cmp) return [];
    if (cmp.diff_pages?.length) return cmp.diff_pages;
    return cmp.first_diff_page ? [cmp.first_diff_page] : [];
  }, [cmp]);

  const prevDiffPage = useMemo<number | null>(() => {
    for (let i = diffPages.length - 1; i >= 0; i--) {
      if (diffPages[i] < leftPage) return diffPages[i];
    }
    return null;
  }, [diffPages, leftPage]);

  const nextDiffPage = useMemo<number | null>(() => {
    for (let i = 0; i < diffPages.length; i++) {
      if (diffPages[i] > leftPage) return diffPages[i];
    }
    return null;
  }, [diffPages, leftPage]);

  const currentDiffIndex = diffPages.indexOf(leftPage);

  const diffPagesSet = useMemo(() => new Set(diffPages), [diffPages]);

  const jumpToPageBoth = (target: number | null) => {
    if (!cmp || target === null) return;
    setLeftPage(Math.min(target, Math.max(1, cmp.left_pages)));
    setRightPage(Math.min(target, Math.max(1, cmp.right_pages)));
    setLeftJumpToken((t) => t + 1);
    setRightJumpToken((t) => t + 1);
  };

  if (error) {
    return (
      <main className="mx-auto max-w-4xl p-6">
        <div className="rounded-md border border-red-300 bg-red-50 p-4 text-sm text-red-900">
          Failed to load duplicates: {error}
        </div>
      </main>
    );
  }

  if (!data) {
    return (
      <main className="mx-auto max-w-4xl p-6 text-sm text-slate-500">
        Loading duplicate groups…
      </main>
    );
  }

  return (
    <main className="mx-auto flex max-w-[1900px] flex-col gap-3 p-3">
      {/* Top toolbar: Group nav + Filters + Progress */}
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
            {showList ? "Hide List" : `All Groups (${filteredGroups.length})`}
          </button>

          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={activeIndex <= 0}
              onClick={() => stepGroup(-1)}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
            >
              ← Prev Group
            </button>
            <span className="min-w-[96px] text-center font-mono text-xs font-bold text-slate-900">
              {activeGroup ? `Group ${activeIndex + 1} / ${filteredGroups.length}` : "0 / 0"}
            </span>
            <button
              type="button"
              disabled={activeIndex < 0 || activeIndex >= filteredGroups.length - 1}
              onClick={() => stepGroup(1)}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Next Group →
            </button>
          </div>

          {activeGroup && (
            <div className="flex items-center gap-1.5 text-xs">
              <span className="rounded bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-800">
                #{activeGroup.id} · {activeGroup.size} docs
              </span>
              {activeGroup.signals.map((sig) => (
                <span
                  key={sig}
                  className="rounded bg-amber-100 px-2 py-0.5 font-mono text-[11px] font-medium text-amber-900"
                >
                  {sig}
                </span>
              ))}
              {sizeDelta !== null && (
                <span
                  className={`rounded px-2 py-0.5 font-mono text-[11px] font-medium ${
                    sizeDelta === 0
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-orange-100 text-orange-800"
                  }`}
                >
                  {sizeDelta === 0
                    ? "Same size"
                    : `Δ ${sizeDelta > 0 ? "+" : "-"}${fmtBytes(Math.abs(sizeDelta))}`}
                </span>
              )}
            </div>
          )}
        </div>

        {/* Right side: Filters + Progress */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter filename…"
            className="w-40 rounded border border-slate-300 px-2 py-1 text-xs"
          />
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value as FilterStatus)}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
          >
            <option value="all">Status: All ({counts.total})</option>
            <option value="unreviewed">Unreviewed ({counts.unreviewed})</option>
            <option value="confirmed">Confirmed ({counts.confirmed})</option>
            <option value="not_duplicate">Not duplicate ({counts.notDup})</option>
            <option value="partial">Partial ({counts.partial})</option>
          </select>
          <select
            value={filterSignal}
            onChange={(e) => setFilterSignal(e.target.value as FilterSignal)}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
          >
            <option value="all">Signal: All</option>
            <option value="tables">tables</option>
            <option value="shingles">shingles</option>
            <option value="both">tables + shingles</option>
          </select>
          <div className="flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50/70 px-1.5 py-0.5">
            <button
              type="button"
              disabled={prevDiffPage === null}
              onClick={() => jumpToPageBoth(prevDiffPage)}
              className="rounded border border-indigo-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-indigo-800 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-40"
              title={prevDiffPage !== null ? `Jump to previous differing page (p.${prevDiffPage})` : "No earlier differing page"}
            >
              ← Prev diff{prevDiffPage !== null ? ` (p.${prevDiffPage})` : ""}
            </button>
            <span
              className="min-w-[70px] text-center font-mono text-[11px] font-semibold text-indigo-900"
              title={diffPages.length ? `Differing pages: ${diffPages.slice(0, 12).map((p) => `p.${p}`).join(", ")}${diffPages.length > 12 ? "…" : ""}` : "No differing pages"}
            >
              {diffPages.length === 0
                ? "0 diffs"
                : currentDiffIndex >= 0
                  ? `Diff ${currentDiffIndex + 1}/${diffPages.length}`
                  : `${diffPages.length} diffs`}
            </span>
            <button
              type="button"
              disabled={nextDiffPage === null}
              onClick={() => jumpToPageBoth(nextDiffPage)}
              className="rounded border border-indigo-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-indigo-800 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-40"
              title={nextDiffPage !== null ? `Jump to next differing page (p.${nextDiffPage})` : "No later differing page"}
            >
              Next diff{nextDiffPage !== null ? ` (p.${nextDiffPage})` : ""} →
            </button>
          </div>
          <button
            type="button"
            onClick={() => setHighlightDiffs((v) => !v)}
            className={`rounded-md border px-2.5 py-1 text-xs font-semibold transition ${
              highlightDiffs
                ? "border-yellow-500 bg-yellow-300 text-slate-900 shadow-sm"
                : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
            }`}
            title="Highlight differing words in yellow directly on the active PDF page (turn OFF for full multi-page scroll)"
          >
            {highlightDiffs ? "Highlight diffs: ON" : "Highlight diffs: OFF"}
          </button>
          <label className="flex cursor-pointer items-center gap-1 text-slate-700">
            <input
              type="checkbox"
              checked={syncView}
              onChange={(e) => setSyncView(e.target.checked)}
              className="rounded border-slate-300"
            />
            Sync zoom/page
          </label>
          <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[11px] font-semibold text-white">
            {counts.reviewed} / {counts.total} validated
          </span>
        </div>
      </div>

      {/* Validation bar for the active group */}
      {activeGroup && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-sm">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={saving}
              onClick={() => saveReview("confirmed")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeReviewStatus === "confirmed"
                  ? "bg-emerald-600 text-white shadow-sm"
                  : "border border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
              }`}
            >
              {activeReviewStatus === "confirmed" ? "✓ Confirmed duplicate" : "Confirm duplicate"}
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => saveReview("not_duplicate")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeReviewStatus === "not_duplicate"
                  ? "bg-rose-600 text-white shadow-sm"
                  : "border border-rose-300 bg-rose-50 text-rose-800 hover:bg-rose-100"
              }`}
            >
              {activeReviewStatus === "not_duplicate" ? "✗ Not duplicate" : "Not duplicate"}
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => saveReview("partial")}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeReviewStatus === "partial"
                  ? "bg-amber-600 text-white shadow-sm"
                  : "border border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100"
              }`}
            >
              {activeReviewStatus === "partial" ? "⚠ Partial / mixed" : "Partial / mixed"}
            </button>
            {activeReviewStatus && (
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

            {/* Live Page-Level Compare Badge + Jump to Diff */}
            <span className="mx-1 hidden h-5 w-px bg-slate-200 sm:inline-block" />
            {sameFile ? (
              <div className="flex items-center gap-1.5">
                <span className="rounded-md border border-amber-300 bg-amber-100 px-2.5 py-1 text-[11px] font-semibold text-amber-900">
                  ⚠ Same file selected in both panes
                </span>
                {activeGroup.members.length > 1 && (
                  <button
                    type="button"
                    onClick={() => setRightIdx(leftIdx < activeGroup.members.length - 1 ? leftIdx + 1 : leftIdx - 1)}
                    className="rounded-md border border-indigo-300 bg-indigo-50 px-2 py-1 text-[11px] font-semibold text-indigo-800 hover:bg-indigo-100"
                  >
                    Compare with next doc →
                  </button>
                )}
              </div>
            ) : cmpLoading ? (
              <span className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-[11px] text-slate-500">
                Comparing pages…
              </span>
            ) : cmp ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <span
                  className={`rounded-md px-2 py-1 text-[11px] font-semibold ${
                    cmp.verdict === "exact_duplicate"
                      ? "bg-emerald-100 text-emerald-800"
                      : cmp.verdict === "distinct"
                        ? "bg-rose-100 text-rose-800"
                        : "bg-amber-100 text-amber-900"
                  }`}
                >
                  {cmp.verdict === "exact_duplicate"
                    ? "100% identical pages"
                    : cmp.verdict === "right_subset_of_left"
                      ? "Right is subset"
                      : cmp.verdict === "left_subset_of_right"
                        ? "Left is subset"
                        : cmp.verdict === "partial_shared_pages"
                          ? "Partial overlap"
                          : "0 shared pages"}
                </span>
                <span
                  className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1 font-mono text-[11px] text-slate-700"
                  title={`Left: ${cmp.shared_in_left}/${cmp.left_pages} shared (${Math.round(cmp.shared_ratio_left * 100)}%) | Right: ${cmp.shared_in_right}/${cmp.right_pages} shared (${Math.round(cmp.shared_ratio_right * 100)}%)`}
                >
                  {cmp.left_pages.toLocaleString()}p vs {cmp.right_pages.toLocaleString()}p ·{" "}
                  <strong>
                    {cmp.shared_in_right}/{cmp.right_pages}
                  </strong>{" "}
                  shared ({Math.round(cmp.shared_ratio_right * 100)}%)
                </span>
              </div>
            ) : null}
          </div>

          <div className="flex flex-1 flex-wrap items-center justify-end gap-2">
            <input
              type="text"
              value={noteDraft}
              onChange={(e) => setNoteDraft(e.target.value)}
              onBlur={() => {
                if (activeReviewStatus || noteDraft.trim()) {
                  saveReview(activeReviewStatus, noteDraft);
                }
              }}
              placeholder="Optional validation note…"
              className="min-w-[200px] max-w-md flex-1 rounded border border-slate-300 px-2.5 py-1 text-xs"
            />
            <label className="flex cursor-pointer items-center gap-1 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={autoNext}
                onChange={(e) => setAutoNext(e.target.checked)}
                className="rounded border-slate-300"
              />
              Auto-next group
            </label>
          </div>
        </div>
      )}

      {/* Main layout: optional collapsible group list + side-by-side PDF iframes */}
      <div className={`grid gap-3 ${showList ? "lg:grid-cols-[300px_minmax(0,1fr)]" : "grid-cols-1"}`}>
        {showList && (
          <aside className="flex h-[calc(100vh-240px)] min-h-[560px] flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700">
              Duplicate Groups ({filteredGroups.length} of {data.total_groups}) · {data.removable} removable PDFs
            </div>
            <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
              {filteredGroups.map((g, i) => {
                const status = reviews[g.canonical]?.status ?? "";
                const selected = activeGroup?.canonical === g.canonical;
                return (
                  <button
                    key={g.canonical}
                    type="button"
                    onClick={() => selectGroup(g)}
                    className={`flex w-full flex-col gap-0.5 px-3 py-2 text-left text-xs transition ${
                      selected ? "bg-slate-900 text-white" : "hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-bold">
                        #{g.id} ({i + 1}) · {g.size} docs
                      </span>
                      {status === "confirmed" && (
                        <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                          ✓ dup
                        </span>
                      )}
                      {status === "not_duplicate" && (
                        <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700">
                          ✗ not
                        </span>
                      )}
                      {status === "partial" && (
                        <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                          ⚠ partial
                        </span>
                      )}
                    </div>
                    <div className={`truncate font-medium ${selected ? "text-slate-100" : "text-slate-800"}`}>
                      {g.name}
                    </div>
                    <div className={`truncate font-mono text-[10px] ${selected ? "text-slate-300" : "text-slate-400"}`}>
                      {g.signals.join(" + ")}
                    </div>
                  </button>
                );
              })}
            </div>
          </aside>
        )}

        {activeGroup ? (
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <PdfPane
              side="Left"
              members={activeGroup.members}
              index={leftIdx}
              onIndexChange={handleLeftIdx}
              zoom={leftZoom}
              onZoomChange={handleLeftZoom}
              page={leftPage}
              jumpToken={leftJumpToken}
              onPageJump={handleLeftPageJump}
              onUserScrollPage={handleLeftScrollPage}
              otherIndex={rightIdx}
              otherPath={rightDoc?.path}
              highlightDiffs={highlightDiffs}
              totalPages={leftTotalPages}
              diffPagesSet={diffPagesSet}
            />
            <PdfPane
              side="Right"
              members={activeGroup.members}
              index={rightIdx}
              onIndexChange={handleRightIdx}
              zoom={rightZoom}
              onZoomChange={handleRightZoom}
              page={rightPage}
              jumpToken={rightJumpToken}
              onPageJump={handleRightPageJump}
              onUserScrollPage={handleRightScrollPage}
              otherIndex={leftIdx}
              otherPath={leftDoc?.path}
              highlightDiffs={highlightDiffs}
              totalPages={rightTotalPages}
              diffPagesSet={diffPagesSet}
            />
          </div>
        ) : (
          <div className="rounded-lg border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
            No duplicate groups match the current filter.
          </div>
        )}
      </div>
    </main>
  );
}
