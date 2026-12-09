import React, { useEffect, useMemo, useState } from "react";

type EngineStats = { tables: number; errors: number; seconds: number | null; seconds_per_page: number | null; model_load_seconds: number | null; pages_processed: number | null };
type Row = {
  key: string; group: string; pdf: string; source: string; pages: number; pymupdf: EngineStats; docling: EngineStats;
  matched: number; pymupdf_only: number; docling_only: number; agreement: number | null; mean_iou: number | null;
  needs_attention: boolean; gate: "pending_review" | "approved" | "rejected"; gate_note?: string; run_id?: string;
};
type Ctx = { heading: string; heading_path?: string[] | null; caption: string; bbox: number[]; page: number };
type Box = { file: string; bbox: number[]; rows: number | null; cols: number | null; context?: Ctx | null };
type Page = { page: number; w: number; h: number; pymupdf: Box[]; docling: Box[] };
type Summary = { pdfs: number; pdfs_with_tables: number; gates: Record<string, number>; mean_agreement: number | null; needs_attention: number; pymupdf_seconds_per_page: number | null; docling_seconds_per_page: number | null };

const COLOR = { pymupdf: "#2563eb", docling: "#ea580c" } as const;
const CTX = "#16a34a";
const ctxLabel = (c: Ctx) => [c.heading_path && c.heading_path.length > 1 ? c.heading_path.join(" › ") : c.heading, c.caption].filter(Boolean).join(" — ");
const GATE_LABEL = { pending_review: "awaiting review", approved: "approved", rejected: "rejected" } as const;
const pct = (v: number | null) => (v == null ? "n/a" : `${Math.round(v * 100)}%`);
const spp = (v: number | null | undefined) => (v == null ? "n/a" : `${v.toFixed(2)} s`);

export default function ScoredPage() {
  const [rows, setRows] = useState<Record<string, Row>>({});
  const [summary, setSummary] = useState<Summary | null>(null);
  const [err, setErr] = useState("");
  const [gate, setGate] = useState("pending_review");
  const [onlyAttention, setOnlyAttention] = useState(false);
  const [onlyTables, setOnlyTables] = useState(true);
  const [sel, setSel] = useState("");
  const [detail, setDetail] = useState<Page[] | null>(null);
  const [secs, setSecs] = useState<{ pymupdf: Record<string, number>; docling: Record<string, number> }>({ pymupdf: {}, docling: {} });
  const [pageNo, setPageNo] = useState(0);
  const [show, setShow] = useState({ pymupdf: true, docling: true, headings: true });

  const load = () =>
    fetch("/api/both-scores")
      .then((r) => (r.ok ? r.json() : Promise.reject(`HTTP ${r.status}`)))
      .then((d) => { setRows(d.rows); setSummary(d.summary); setErr(""); })
      .catch((e) => setErr(String(e)));
  useEffect(() => { load(); }, []);

  // worst agreement first: those are the documents that most need a human
  const list = useMemo(
    () => Object.values(rows)
      .filter((r) => (!gate || r.gate === gate) && (!onlyAttention || r.needs_attention) && (!onlyTables || r.agreement != null))
      .sort((a, b) => (a.agreement ?? 2) - (b.agreement ?? 2) || a.key.localeCompare(b.key)),
    [rows, gate, onlyAttention, onlyTables],
  );
  const cur = rows[sel] && list.some((r) => r.key === sel) ? rows[sel] : list[0];
  const at = cur ? list.findIndex((r) => r.key === cur.key) : -1;

  useEffect(() => {
    if (!cur) { setDetail(null); return; }
    setDetail(null);
    fetch(`/api/both-detail?key=${encodeURIComponent(cur.key)}`)
      .then((r) => r.json())
      .then((d) => {
        setSecs(d.page_seconds ?? { pymupdf: {}, docling: {} });
        const pages: Page[] = d.pages;
        // pages where the engines differ first, then the rest
        const differs = (p: Page) => p.pymupdf.length !== p.docling.length;
        pages.sort((a, b) => Number(differs(b)) - Number(differs(a)) || a.page - b.page);
        setDetail(pages);
        setPageNo(0);
      })
      .catch(() => setDetail([]));
  }, [cur?.key]);

  const decide = (key: string, g: Row["gate"]) =>
    fetch("/api/both-gate", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key, gate: g }) }).then(load);
  const go = (d: number) => { const n = list[at + d]; if (n) setSel(n.key); };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT" || (e.target as HTMLElement)?.tagName === "SELECT") return;
      if (e.key === "ArrowDown" || e.key === "j") go(1);
      else if (e.key === "ArrowUp" || e.key === "k") go(-1);
      else if (e.key === "ArrowRight") setPageNo((n) => Math.min(n + 1, (detail?.length ?? 1) - 1));
      else if (e.key === "ArrowLeft") setPageNo((n) => Math.max(n - 1, 0));
      else if (cur && e.key === "a") decide(cur.key, "approved");
      else if (cur && e.key === "r") decide(cur.key, "rejected");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const pg = detail?.[pageNo];
  const sec = (e: "pymupdf" | "docling", n: number) => secs[e]?.[String(n)];
  const fmt = (v: number | undefined) => (v == null ? "n/a" : v < 10 ? `${v.toFixed(2)} s` : `${v.toFixed(1)} s`);
  const allPages = useMemo(() => {
    const nums = [...new Set([...Object.keys(secs.pymupdf), ...Object.keys(secs.docling)].map(Number))].sort((a, b) => a - b);
    const max = Math.max(0.001, ...nums.flatMap((n) => [secs.pymupdf[String(n)] ?? 0, secs.docling[String(n)] ?? 0]));
    return { nums, max };
  }, [secs]);
  const engineLine = (e: "pymupdf" | "docling", r: Row) =>
    `${e === "pymupdf" ? "PyMuPDF" : "Docling"}: ${r[e].tables} tables, ${spp(r[e].seconds_per_page)}/page${r[e].errors ? `, ${r[e].errors} errors` : ""}`;

  return (
    <div className="flex h-[calc(100vh-52px)] flex-col">
      <header className="flex flex-wrap items-center gap-4 border-b border-slate-200 bg-white px-4 py-2 text-sm">
        <b>Scored on both engines</b>
        {summary && (
          <span className="text-slate-600">
            {summary.pdfs} PDFs · {summary.pdfs_with_tables} with tables · mean agreement {pct(summary.mean_agreement)} · PyMuPDF {spp(summary.pymupdf_seconds_per_page)}/page · Docling {spp(summary.docling_seconds_per_page)}/page (model load excluded) ·{" "}
            {summary.gates.pending_review} awaiting · {summary.gates.approved} approved · {summary.gates.rejected} rejected
          </span>
        )}
        <select value={gate} onChange={(e) => setGate(e.target.value)} className="rounded border border-slate-300 px-1">
          <option value="">all</option>
          <option value="pending_review">awaiting review</option>
          <option value="approved">approved</option>
          <option value="rejected">rejected</option>
        </select>
        <label><input type="checkbox" checked={onlyAttention} onChange={(e) => setOnlyAttention(e.target.checked)} /> needs attention</label>
        <label title="hide PDFs where neither engine found a table"><input type="checkbox" checked={onlyTables} onChange={(e) => setOnlyTables(e.target.checked)} /> with tables only</label>
        <span className="text-xs text-slate-500">↑/↓ document · ←/→ page · a approve · r reject</span>
        <a className="ml-auto text-blue-600" href="#/review">Table Review →</a>
      </header>
      {err && <div className="p-4 text-red-600">Failed to load /api/both-scores ({err}). Is table-review/server.py running on port 8790?</div>}
      <div className="flex min-h-0 flex-1">
        <aside className="w-96 shrink-0 overflow-auto border-r border-slate-200 bg-white">
          {!list.length && <div className="p-4 text-slate-500">No PDFs match the filters.</div>}
          {list.map((r) => (
            <button key={r.key} onClick={() => setSel(r.key)}
              className={`block w-full border-b border-slate-100 px-3 py-2 text-left text-xs hover:bg-slate-50 ${cur?.key === r.key ? "bg-blue-50" : ""}`}>
              <div className="flex items-center gap-2">
                <span className={`w-10 shrink-0 font-semibold ${r.agreement != null && r.agreement < 0.8 ? "text-red-600" : "text-green-700"}`}>{pct(r.agreement)}</span>
                <span className="truncate font-medium" title={r.pdf}>{r.pdf}</span>
                {r.needs_attention && <span title="errors or agreement below 80%">⚠</span>}
                <span className={`ml-auto shrink-0 ${r.gate === "approved" ? "text-green-700" : r.gate === "rejected" ? "text-red-600" : "text-slate-500"}`}>{r.gate === "pending_review" ? "●" : r.gate === "approved" ? "✓" : "✗"}</span>
              </div>
              <div className="text-slate-500">{r.group.slice(0, 8)} · {r.pages}p · {r.matched} matched · {r.pymupdf_only} PyMuPDF only · {r.docling_only} Docling only</div>
            </button>
          ))}
        </aside>
        <main className="min-w-0 flex-1 overflow-auto p-4">
          {!cur ? null : (
            <>
              <div className="mb-3 flex flex-wrap items-center gap-3">
                <h2 className="text-base font-semibold">{cur.pdf}</h2>
                <span className="text-xs text-slate-500">{cur.group} · {at + 1} of {list.length}</span>
                <button className="rounded border px-2 py-0.5 text-xs" onClick={() => go(-1)} disabled={at <= 0}>◀ prev</button>
                <button className="rounded border px-2 py-0.5 text-xs" onClick={() => go(1)} disabled={at >= list.length - 1}>next ▶</button>
                <a className="text-xs text-blue-600" target="_blank" rel="noreferrer" href={`/api/pdf?path=${encodeURIComponent(cur.source)}`}>open PDF</a>
                <span className="ml-auto text-sm"><b>{GATE_LABEL[cur.gate]}</b></span>
                <button className="rounded bg-green-600 px-3 py-1 text-xs text-white disabled:opacity-40" disabled={cur.gate === "approved"} onClick={() => decide(cur.key, "approved")}>Approve</button>
                <button className="rounded bg-red-600 px-3 py-1 text-xs text-white disabled:opacity-40" disabled={cur.gate === "rejected"} onClick={() => decide(cur.key, "rejected")}>Reject</button>
                <button className="rounded border px-3 py-1 text-xs disabled:opacity-40" disabled={cur.gate === "pending_review"} onClick={() => decide(cur.key, "pending_review")}>Reset</button>
              </div>
              <div className="mb-3 flex flex-wrap gap-4 text-xs text-slate-700">
                <span>agreement <b>{pct(cur.agreement)}</b> (mean IoU {cur.mean_iou ?? "n/a"})</span>
                <label style={{ color: COLOR.pymupdf }}><input type="checkbox" checked={show.pymupdf} onChange={(e) => setShow({ ...show, pymupdf: e.target.checked })} /> {engineLine("pymupdf", cur)}</label>
                <label style={{ color: COLOR.docling }}><input type="checkbox" checked={show.docling} onChange={(e) => setShow({ ...show, docling: e.target.checked })} /> {engineLine("docling", cur)}</label>
                <label style={{ color: CTX }}><input type="checkbox" checked={show.headings} onChange={(e) => setShow({ ...show, headings: e.target.checked })} /> heading / section above each table</label>
                {cur.docling.model_load_seconds != null && <span className="text-slate-400">Docling model load {cur.docling.model_load_seconds}s (not counted)</span>}
              </div>
              {detail === null && <div className="text-slate-500">Loading…</div>}
              {detail && !detail.length && <div className="text-slate-500">Neither engine found a table in this PDF.</div>}
              {detail && detail.length > 0 && pg && (
                <>
                  <div className="mb-2 flex flex-wrap gap-1 text-xs">
                    {detail.map((p, i) => (
                      <button key={p.page} onClick={() => setPageNo(i)}
                        className={`rounded border px-2 py-0.5 ${i === pageNo ? "border-blue-600 bg-blue-600 text-white" : p.pymupdf.length !== p.docling.length ? "border-orange-400 bg-orange-50" : "border-slate-300 bg-white"}`}
                        title={`PyMuPDF ${p.pymupdf.length} · Docling ${p.docling.length}`}>
                        p{p.page} <span className="opacity-70">{p.pymupdf.length}/{p.docling.length}</span>
                      </button>
                    ))}
                    <span className="self-center text-slate-500">page {pg.page}: <b style={{ color: COLOR.pymupdf }}>PyMuPDF {fmt(sec("pymupdf", pg.page))}</b> · <b style={{ color: COLOR.docling }}>Docling {fmt(sec("docling", pg.page))}</b></span>
                    <span className="self-center text-slate-400">orange = engines found a different number of tables (PyMuPDF/Docling)</span>
                  </div>
                  {allPages.nums.length > 0 && (
                    <div className="mb-3 max-w-[900px] rounded border border-slate-200 bg-white p-2 text-[10px]">
                      <div className="mb-1 text-slate-600">Processing time per page (s): <span style={{ color: COLOR.pymupdf }}>■ PyMuPDF</span> <span style={{ color: COLOR.docling }}>■ Docling</span>. Docling model load is not included; its per-page values are its measured stage times shared out per page.</div>
                      <div className="flex items-end gap-1 overflow-x-auto">
                        {allPages.nums.map((n) => (
                          <div key={n} className="flex w-8 shrink-0 flex-col items-center" title={`page ${n}: PyMuPDF ${fmt(sec("pymupdf", n))} · Docling ${fmt(sec("docling", n))}`}>
                            <div className="flex h-14 items-end gap-0.5">
                              <div style={{ height: `${((sec("pymupdf", n) ?? 0) / allPages.max) * 100}%`, background: COLOR.pymupdf }} className="w-2 min-h-[1px]" />
                              <div style={{ height: `${((sec("docling", n) ?? 0) / allPages.max) * 100}%`, background: COLOR.docling }} className="w-2 min-h-[1px]" />
                            </div>
                            <button className={`mt-0.5 ${pg.page === n ? "font-bold text-blue-700" : "text-slate-500"}`} onClick={() => { const i = detail!.findIndex((p) => p.page === n); if (i >= 0) setPageNo(i); }}>{n}</button>
                            <span className="text-[9px] text-slate-400">{fmt(sec("pymupdf", n)).replace(" s", "")}/{fmt(sec("docling", n)).replace(" s", "")}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  <div className="relative inline-block max-w-full border border-slate-300 bg-white" style={{ width: "min(100%, 900px)" }}>
                    <img key={cur.source + pg.page} src={`/api/render?path=${encodeURIComponent(cur.source)}&page=${pg.page}&scale=1.4`} alt={`page ${pg.page}`} className="block w-full" />
                    <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 ${pg.w} ${pg.h}`} preserveAspectRatio="none">
                      {show.headings && (["pymupdf", "docling"] as const).filter((e) => show[e]).flatMap((e) =>
                        pg[e].filter((b) => b.context).map((b) => {
                          const c = b.context as Ctx, t = ctxLabel(c);
                          return (
                            <g key={"c" + e + b.file}>
                              <rect x={c.bbox[0]} y={c.bbox[1]} width={c.bbox[2] - c.bbox[0]} height={c.bbox[3] - c.bbox[1]} fill={CTX} fillOpacity={0.15}
                                stroke={CTX} strokeWidth={1.6} strokeDasharray={e === "docling" ? "5 3" : undefined} />
                              <text x={c.bbox[0]} y={Math.max(9, c.bbox[1] - 3)} fontSize={9} fill={CTX} fontWeight={700}>{(e === "pymupdf" ? "PyMuPDF" : "Docling") + ": " + (t.length > 80 ? t.slice(0, 79) + "…" : t)}</text>
                            </g>
                          );
                        }),
                      )}
                      {(["pymupdf", "docling"] as const).filter((e) => show[e]).flatMap((e) =>
                        pg[e].map((b) => (
                          <g key={e + b.file}>
                            <rect x={b.bbox[0]} y={b.bbox[1]} width={b.bbox[2] - b.bbox[0]} height={b.bbox[3] - b.bbox[1]} fill={COLOR[e]} fillOpacity={0.08}
                              stroke={COLOR[e]} strokeWidth={2.2} strokeDasharray={e === "docling" ? "7 4" : undefined} />
                            <text x={b.bbox[0] + 3} y={b.bbox[1] + 11} fontSize={10} fill={COLOR[e]} fontWeight={700}>{e === "pymupdf" ? "PyMuPDF" : "Docling"} {b.rows}×{b.cols}</text>
                          </g>
                        )),
                      )}
                    </svg>
                  </div>
                </>
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
