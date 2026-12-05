import React, { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { apiGet } from "../api/client";
import type { TableBox } from "../types";

export const shortPath = (p: string) => p.replace(/^pdfs\/www\.uhc\.com\//, "");

export interface ScrollerHandle {
  position(): number;
  scrollToPosition(pos: number): void;
}

interface ScrollerProps {
  path: string;
  title: string;
  start?: number;
  boxes?: TableBox[];
  onScroll?: (pos: number) => void;
}

const DocScroller = forwardRef<ScrollerHandle, ScrollerProps>(({ path, title, start = 1, boxes = [], onScroll }, ref) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [sizes, setSizes] = useState<number[][]>([]);
  const quietRef = useRef(false);

  const pageEls = () => Array.from(containerRef.current?.querySelectorAll<HTMLElement>("[data-pg]") ?? []);

  const position = () => {
    const el = containerRef.current;
    if (!el) return 0;
    const els = pageEls();
    let i = 0;
    while (i + 1 < els.length && els[i + 1].offsetTop - els[0].offsetTop <= el.scrollTop) i++;
    return els.length ? i + (el.scrollTop - (els[i].offsetTop - els[0].offsetTop)) / els[i].offsetHeight : 0;
  };

  const scrollToPosition = (pos: number) => {
    const el = containerRef.current;
    const els = pageEls();
    if (!el || !els.length) return;
    const i = Math.min(Math.max(Math.floor(pos), 0), els.length - 1);
    quietRef.current = true;
    el.scrollTop = els[i].offsetTop - els[0].offsetTop + (pos - i) * els[i].offsetHeight;
    setTimeout(() => {
      quietRef.current = false;
    }, 60);
  };

  useImperativeHandle(ref, () => ({ position, scrollToPosition }));

  useEffect(() => {
    setSizes([]);
    apiGet<{ sizes: number[][] }>(`/api/pdfinfo?path=${encodeURIComponent(path)}`)
      .then((d) => setSizes(d.sizes))
      .catch(() => {});
  }, [path]);

  useEffect(() => {
    if (sizes.length) requestAnimationFrame(() => scrollToPosition(start - 1));
  }, [sizes, start, path]);

  return (
    <div className="min-w-0 flex-1">
      <div className="mb-1 text-xs text-slate-600 break-all">
        <span className="font-semibold text-slate-800">{title}</span> · <code>{shortPath(path)}</code> · {sizes.length || "…"} pages
      </div>
      <div
        ref={containerRef}
        className="doc-scrollbox"
        onScroll={() => {
          if (!quietRef.current) onScroll?.(position());
        }}
      >
        {sizes.map(([w, h], i) => (
          <div key={i} data-pg={i + 1} className="doc-page" style={{ aspectRatio: `${w} / ${h}` }}>
            <img loading="lazy" src={`/api/render?path=${encodeURIComponent(path)}&page=${i + 1}&scale=1.1`} alt={`page ${i + 1}`} />
            {boxes
              .filter((b) => b.page === i + 1)
              .map((b, k) => (
                <div
                  key={k}
                  className="doc-tbox"
                  style={{
                    left: `${(b.bbox[0] / b.page_w) * 100}%`,
                    top: `${(b.bbox[1] / b.page_h) * 100}%`,
                    width: `${((b.bbox[2] - b.bbox[0]) / b.page_w) * 100}%`,
                    height: `${((b.bbox[3] - b.bbox[1]) / b.page_h) * 100}%`,
                  }}
                >
                  {b.table_bottom !== undefined && b.table_bottom < b.bbox[3] - 1 && (
                    <div
                      className="doc-tfoot"
                      title="footnote"
                      style={{ top: `${((b.table_bottom - b.bbox[1]) / (b.bbox[3] - b.bbox[1])) * 100}%` }}
                    />
                  )}
                </div>
              ))}
            <span className="doc-page-num">{i + 1}</span>
          </div>
        ))}
      </div>
    </div>
  );
});

export default DocScroller;

type Pane = { path: string; title: string; boxes?: TableBox[] };

export function ComparePanes({
  a,
  b,
  startA = 1,
  startB = 1,
}: {
  a: Pane;
  b?: Pane;
  startA?: number;
  startB?: number;
}) {
  const refA = useRef<ScrollerHandle>(null);
  const refB = useRef<ScrollerHandle>(null);
  const [linked, setLinked] = useState(true);
  const [jump, setJump] = useState("");

  const go = () => {
    const n = Math.max(1, Number(jump) || 1);
    refA.current?.scrollToPosition(n - 1);
    if (linked) refB.current?.scrollToPosition(n - 1);
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-1.5 text-slate-700">
          <input type="checkbox" checked={linked} onChange={(e) => setLinked(e.target.checked)} />
          scroll both together
        </label>
        <div className="flex items-center gap-1.5">
          <span className="text-slate-600">go to page</span>
          <input
            type="number"
            min={1}
            className="w-16 rounded border border-slate-300 px-2 py-0.5 text-sm"
            value={jump}
            onChange={(e) => setJump(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && go()}
          />
          <button className="rounded border border-slate-300 bg-white px-2.5 py-0.5 text-sm hover:bg-slate-50" onClick={go}>
            go
          </button>
        </div>
      </div>
      <div className="flex items-start gap-3">
        <DocScroller ref={refA} path={a.path} title={a.title} boxes={a.boxes} start={startA} onScroll={(p) => linked && refB.current?.scrollToPosition(p)} />
        {b && <DocScroller ref={refB} path={b.path} title={b.title} boxes={b.boxes} start={startB} onScroll={(p) => linked && refA.current?.scrollToPosition(p)} />}
      </div>
    </div>
  );
}
