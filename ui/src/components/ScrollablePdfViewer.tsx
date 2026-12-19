import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

export type ZoomMode = "page-width" | number;

interface ScrollablePdfViewerProps {
  path: string;
  totalPages: number;
  page: number;
  jumpToken: number;
  zoom: ZoomMode;
  highlightDiffs: boolean;
  otherPath?: string;
  /** Offset so page `p` here compares against `p + otherPageOffset` on the other PDF (default 0). */
  otherPageOffset?: number;
  diffPagesSet?: Set<number>;
  onUserScrollPage: (p: number) => void;
}

const ASPECT_RATIO = 11 / 8.5; // standard US letter portrait ratio (~1.294)
const HEADER_H = 26;
const GAP_H = 16;

export default function ScrollablePdfViewer({
  path,
  totalPages,
  page,
  jumpToken,
  zoom,
  highlightDiffs,
  otherPath,
  otherPageOffset = 0,
  diffPagesSet,
  onUserScrollPage,
}: ScrollablePdfViewerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [containerW, setContainerW] = useState(640);
  const [containerH, setContainerH] = useState(640);
  const [scrollTop, setScrollTop] = useState(0);
  const programmaticUntilRef = useRef(0);
  const lastReportedPageRef = useRef(page);

  const safeTotal = Math.max(1, totalPages || 1);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const measure = () => {
      setContainerW(Math.max(240, el.clientWidth));
      setContainerH(Math.max(240, el.clientHeight));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const pageW = useMemo(() => {
    if (zoom === "page-width") {
      return Math.max(220, containerW - 36);
    }
    return Math.max(180, Math.round(820 * (zoom / 100)));
  }, [zoom, containerW]);

  const pageH = Math.round(pageW * ASPECT_RATIO);
  const slotH = pageH + HEADER_H + GAP_H;
  const totalH = safeTotal * slotH + 24;

  // Programmatic scroll when jumpToken changes (Next/Prev diff, p. input, ‹/›, doc switch) or zoom changes
  useLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const clamped = Math.min(Math.max(1, page), safeTotal);
    const targetTop = (clamped - 1) * slotH;
    programmaticUntilRef.current = performance.now() + 250;
    lastReportedPageRef.current = clamped;
    el.scrollTop = targetTop;
    setScrollTop(targetTop);
  }, [jumpToken, path, slotH, safeTotal]);

  const handleScroll = () => {
    const el = containerRef.current;
    if (!el) return;
    const top = el.scrollTop;
    setScrollTop(top);
    if (performance.now() < programmaticUntilRef.current) return;
    const current = Math.min(
      safeTotal,
      Math.max(1, Math.floor((top + containerH * 0.32) / slotH) + 1)
    );
    if (current !== lastReportedPageRef.current) {
      lastReportedPageRef.current = current;
      onUserScrollPage(current);
    }
  };

  const firstVisible = Math.max(1, Math.floor(scrollTop / slotH) + 1 - 2);
  const lastVisible = Math.min(safeTotal, Math.ceil((scrollTop + containerH) / slotH) + 3);
  const visiblePages: number[] = [];
  for (let p = firstVisible; p <= lastVisible; p++) {
    visiblePages.push(p);
  }

  const dpi = zoom === "page-width" ? 130 : zoom >= 125 ? 175 : zoom <= 40 ? 96 : 130;

  return (
    <div
      ref={containerRef}
      onScroll={handleScroll}
      className="relative h-[calc(100vh-240px)] min-h-[540px] w-full overflow-auto bg-slate-700/90"
    >
      <div
        className="relative mx-auto"
        style={{
          height: `${totalH}px`,
          width: `${Math.max(pageW + 24, containerW - 16)}px`,
        }}
      >
        {visiblePages.map((p) => {
          const otherP = Math.max(1, p + otherPageOffset);
          const isDiff = diffPagesSet?.has(p) ?? false;
          const src = `/api/pdf-page.png?path=${encodeURIComponent(path)}&page=${p}&other=${encodeURIComponent(
            otherPath ?? ""
          )}&other_page=${otherP}&highlight=${highlightDiffs ? 1 : 0}&dpi=${dpi}`;
          return (
            <div
              key={p}
              className="absolute left-0 right-0 flex flex-col items-center"
              style={{ top: `${12 + (p - 1) * slotH}px` }}
            >
              <div
                className="flex items-center justify-between px-1 pb-1 font-mono text-[11px] text-slate-200"
                style={{ width: `${pageW}px`, height: `${HEADER_H}px` }}
              >
                <span>
                  Page {p} / {safeTotal.toLocaleString()}
                </span>
                {isDiff && (
                  <span className="rounded bg-yellow-300 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-900">
                    diff
                  </span>
                )}
              </div>
              <div
                className="overflow-hidden rounded bg-white shadow-lg"
                style={{ width: `${pageW}px`, height: `${pageH}px` }}
              >
                <img
                  src={src}
                  alt={`Page ${p}`}
                  loading="lazy"
                  decoding="async"
                  className="h-full w-full object-contain object-top select-none"
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
