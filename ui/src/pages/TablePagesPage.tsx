import React, { useCallback, useEffect, useState } from "react";
import { Markdown } from "./MarkdownPage";

type Gate = "pending_review" | "approved" | "rejected" | "not_table";
type Item = { key: string; source: string; group: string; pdf: string; page: number; flag: "docling" | "pymupdf"; gate: Gate; dup_group?: string | null; dup_n?: number };
type Resp = { total: number; all: number; counts: Record<string, number>; groups: string[]; items: Item[]; md_root: string; md_root_exists: boolean; dups?: { state: string; groups: number; pages: number } };

const GATE_LABEL: Record<Gate, string> = { pending_review: "awaiting review", approved: "approved", rejected: "rejected", not_table: "not a table" };
const GATE_DOT: Record<Gate, string> = { pending_review: "bg-slate-300", approved: "bg-green-500", rejected: "bg-red-500", not_table: "bg-amber-500" };
const PAGE = 200;
type Box = [number, number, number, number];   // x0, y0, x1, y1 as fractions of the page
type CropRes = { md?: string; html?: string; pdf?: string; seconds?: number; busy?: boolean; err?: string };
type MergedBox = { id: string; engine: "pymupdf" | "docling" | "mineru"; file: string; pages: [number, number]; rows?: number; cols?: number; bbox: Box; page_w: number; page_h: number; part: number; parts: number };

// One table page from the Colab job: the rendered source page beside the Docling page.md.
export default function TablePagesPage() {
  const [gate, setGate] = useState<Gate | "all">("pending_review");
  const [group, setGroup] = useState("");
  const [flag, setFlag] = useState("");
  const [hasMd, setHasMd] = useState("");
  const [dupFilter, setDupFilter] = useState("");
  const [applyDups, setApplyDups] = useState(true);
  const [members, setMembers] = useState<Item[]>([]);
  const [q, setQ] = useState("");
  const [data, setData] = useState<Resp | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [sel, setSel] = useState("");
  const [md, setMd] = useState<string | null>(null);
  const [mdMissing, setMdMissing] = useState("");
  const [pageView, setPageView] = useState<"md" | "html">("md");
  const [pageHtml, setPageHtml] = useState<string | null>(null);
  const [htmlMissing, setHtmlMissing] = useState("");
  type Ver = { id: string; label: string; exists: boolean };
  const [versions, setVersions] = useState<Ver[]>([]);
  const [version, setVersion] = useState("orig");
  const [runs, setRuns] = useState<any[]>([]);
  const [corr, setCorr] = useState<{ busy?: boolean; err?: string; msg?: string }>({});
  const [corrMode, setCorrMode] = useState<"visual" | "text">("visual");
  const [corrLoops, setCorrLoops] = useState(3);
  const [raw, setRaw] = useState(false);
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");

  const query = (offset: number) => {
    const p = new URLSearchParams({ gate, group, flag, has_md: hasMd, q, dups: dupFilter, offset: String(offset), limit: String(PAGE) });
    return fetch(`/api/table-pages?${p}`).then((r) => r.json() as Promise<Resp>);
  };
  const reload = useCallback(() => {
    query(0).then((d) => { setData(d); setItems(d.items); setErr(""); }).catch((e) => setErr(String(e)));
  }, [gate, group, flag, hasMd, q, dupFilter]);
  useEffect(() => { reload(); }, [reload]);

  const more = () => query(items.length).then((d) => setItems((a) => [...a, ...d.items]));
  const cur = items.find((i) => i.key === sel) ?? items[0];

  useEffect(() => {
    if (!cur) { setMd(null); setMdMissing(""); return; }
    setMd(null); setMdMissing("");
    fetch(`/api/table-page-md?source=${encodeURIComponent(cur.source)}&page=${cur.page}`)
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => setMd(d.md ?? ""))
      .catch((e) => { setMd(""); setMdMissing(String(e)); });
  }, [cur?.key]);

  // Boxes drawn on a page (meant for rejected pages), a single-page PDF cropped to each box, and Docling run on that crop.
  const [boxes, setBoxes] = useState<Box[]>([]);
  const [draw, setDraw] = useState(false);
  const [drag, setDrag] = useState<{ x: number; y: number; x2: number; y2: number } | null>(null);
  const [crop, setCrop] = useState<Record<number, CropRes>>({});
  const [selBox, setSelBox] = useState<number | null>(null);
  const [view, setView] = useState<"page" | "md" | "html">("page");
  const [mergedBoxes, setMergedBoxes] = useState<MergedBox[]>([]);
  const [showMerged, setShowMerged] = useState(true);

  useEffect(() => {
    setBoxes([]); setCrop({}); setSelBox(null); setDrag(null); setView("page"); setMergedBoxes([]);
    if (!cur) return;
    setDraw(cur.gate === "rejected");
    fetch(`/api/table-page-boxes?source=${encodeURIComponent(cur.source)}&page=${cur.page}`)
      .then((r) => r.json())
      .then((d) => { setBoxes(d.boxes ?? []); setCrop(Object.fromEntries(Object.entries(d.results ?? {}).map(([k, v]) => [Number(k), v as CropRes]))); })
      .catch(() => {});
    fetch(`/api/table-page-merged-boxes?source=${encodeURIComponent(cur.source)}&page=${cur.page}`)
      .then((r) => r.json())
      .then((d) => setMergedBoxes(d.boxes ?? []))
      .catch(() => setMergedBoxes([]));
  }, [cur?.key]);

  useEffect(() => {
    setMembers([]);
    if (!cur?.dup_group) return;
    fetch(`/api/table-page-dup-group?key=${encodeURIComponent(cur.key)}`).then((r) => r.json()).then((d) => setMembers(d.members ?? [])).catch(() => {});
  }, [cur?.key]);

  const saveBoxes = (next: Box[]) => {
    setBoxes(next);
    if (!cur) return;
    fetch("/api/table-page-boxes", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ source: cur.source, page: cur.page, boxes: next }) })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); })
      .catch((e) => setErr(`Could not save boxes: ${e}`));
  };
  const frac = (e: React.MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)) };
  };
  const onDown = (e: React.MouseEvent<HTMLDivElement>) => { if (!draw) return; e.preventDefault(); const f = frac(e); setDrag({ x: f.x, y: f.y, x2: f.x, y2: f.y }); };
  const onMove = (e: React.MouseEvent<HTMLDivElement>) => { if (!drag) return; const f = frac(e); setDrag({ ...drag, x2: f.x, y2: f.y }); };
  const onUp = () => {
    if (!drag) return;
    const b: Box = [Math.min(drag.x, drag.x2), Math.min(drag.y, drag.y2), Math.max(drag.x, drag.x2), Math.max(drag.y, drag.y2)];
    setDrag(null);
    if (b[2] - b[0] > 0.01 && b[3] - b[1] > 0.01) { saveBoxes([...boxes, b]); setSelBox(boxes.length); }
  };
  const removeBox = (i: number) => {
    saveBoxes(boxes.filter((_, k) => k !== i));
    setCrop((c) => Object.fromEntries(Object.entries(c).filter(([k]) => Number(k) < i).concat(Object.entries(c).filter(([k]) => Number(k) > i).map(([k, v]) => [String(Number(k) - 1), v]))) as Record<number, CropRes>);
    setSelBox(null); setView("page");
  };
  const runBox = (i: number) => {
    if (!cur) return;
    setCrop((c) => ({ ...c, [i]: { busy: true } })); setSelBox(i);
    fetch("/api/table-page-crop-run", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ source: cur.source, page: cur.page, index: i, box: boxes[i] }) })
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => { setCrop((c) => ({ ...c, [i]: d })); setView("md"); })
      .catch((e) => setCrop((c) => ({ ...c, [i]: { err: String(e) } })));
  };

  useEffect(() => {
    setVersions([]); setRuns([]); setCorr({});
    if (!cur || pageView !== "html") { setVersion("orig"); return; }
    fetch(`/api/table-page-versions?source=${encodeURIComponent(cur.source)}&page=${cur.page}`)
      .then((r) => r.json())
      .then((d) => { setVersions(d.versions ?? []); setRuns(d.runs ?? []); setVersion((d.versions ?? []).some((v: Ver) => v.id === "fixed") ? "fixed" : "orig"); })
      .catch(() => setVersion("orig"));
  }, [cur?.key, pageView]);

  const runCorrect = () => {
    if (!cur) return;
    if (!window.confirm(`Correct this page's HTML against the PDF page with the vision model (${corrMode} mode, up to ${corrLoops} rounds)?\n\nThis sends the page image to the model API and costs money. Every round's HTML is kept beside page-${String(cur.page).padStart(3, "0")}.html.`)) return;
    setCorr({ busy: true });
    fetch("/api/table-page-correct", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ source: cur.source, page: cur.page, mode: corrMode, max_loop: corrLoops }) })
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => {
        const run = d.run;
        setVersions(d.versions ?? []); setRuns(d.runs ?? []);
        const last = [...(run.iterations ?? [])].reverse().find((i: any) => i.file);
        setVersion(run.final ? "fixed" : last ? `r${run.run}.iter-${last.iter}` : "orig");
        setCorr({ msg: `Run ${run.run}: ${(run.iterations ?? []).length} round(s); ${run.improved ? "improved, fixed HTML saved" : "no verified improvement, original kept as the best"}.` });
      })
      .catch((e) => setCorr({ err: String(e) }));
  };

  useEffect(() => {
    setPageHtml(null); setHtmlMissing("");
    if (!cur || pageView !== "html") return;
    fetch(`/api/table-page-html?source=${encodeURIComponent(cur.source)}&page=${cur.page}&version=${encodeURIComponent(version)}`)
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => setPageHtml(d.html ?? ""))
      .catch((e) => { setPageHtml(""); setHtmlMissing(String(e)); });
  }, [cur?.key, pageView, version]);

  const setGateFor = useCallback((item: Item, g: Gate) => {
    fetch("/api/table-page-gate", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ source: item.source, page: item.page, gate: g, apply_to_duplicates: applyDups && !!item.dup_group }) })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
      .then((res) => {
        if (applyDups && item.dup_group) { setErr(""); reload(); setMembers([]); if (res.applied > 1) setNote(`Applied to ${res.applied} pages (this one and ${res.applied - 1} duplicates).`); }
        const idx = items.findIndex((x) => x.key === item.key);
        const next = items[idx + 1] ?? items[idx - 1];
        setItems((all) => (gate === "pending_review" && g !== "pending_review" ? all.filter((x) => x.key !== item.key) : all.map((x) => (x.key === item.key ? { ...x, gate: g } : x))));
        setData((d) => d && { ...d, counts: { ...d.counts, [item.gate]: (d.counts[item.gate] ?? 1) - 1, [g]: (d.counts[g] ?? 0) + 1 } });
        if (next) setSel(next.key);
      })
      .catch((e) => setErr(`Could not save: ${e}`));
  }, [items, gate, applyDups, reload]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = (e.target as HTMLElement)?.tagName;
      if (t === "INPUT" || t === "SELECT") return;
      const idx = cur ? items.findIndex((x) => x.key === cur.key) : -1;
      if (e.key === "ArrowDown" && items[idx + 1]) { e.preventDefault(); setSel(items[idx + 1].key); }
      else if (e.key === "ArrowUp" && items[idx - 1]) { e.preventDefault(); setSel(items[idx - 1].key); }
      else if (e.key === "a" && cur) setGateFor(cur, "approved");
      else if (e.key === "r" && cur) setGateFor(cur, "rejected");
      else if (e.key === "n" && cur) setGateFor(cur, "not_table");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const c = data?.counts ?? {};
  return (
    <div className="flex h-[calc(100vh-52px)] flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2 text-sm">
        <span className="font-bold">Table pages (Colab page.md)</span>
        <span className="text-slate-500">{data?.all ?? "…"} pages · {c.approved ?? 0} approved · {c.rejected ?? 0} rejected · {c.not_table ?? 0} not a table · {c.pending_review ?? (data ? data.all - (c.approved ?? 0) - (c.rejected ?? 0) - (c.not_table ?? 0) : 0)} awaiting</span>
        <select className="rounded border px-1 py-0.5" value={gate} onChange={(e) => setGate(e.target.value as Gate | "all")}>
          <option value="all">all</option><option value="pending_review">awaiting review</option><option value="approved">approved</option><option value="rejected">rejected</option><option value="not_table">not a table</option>
        </select>
        <select className="max-w-[14rem] rounded border px-1 py-0.5" value={group} onChange={(e) => setGroup(e.target.value)}>
          <option value="">all groups</option>{data?.groups.map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
        <select className="rounded border px-1 py-0.5" value={flag} onChange={(e) => setFlag(e.target.value)} title="which engine found the table">
          <option value="">any engine</option><option value="docling">Docling found a table</option><option value="pymupdf">PyMuPDF only</option>
        </select>
        <select className="rounded border px-1 py-0.5" value={hasMd} onChange={(e) => setHasMd(e.target.value)}>
          <option value="">markdown: any</option><option value="yes">markdown pulled</option><option value="no">markdown missing</option>
        </select>
        <select className="rounded border px-1 py-0.5" value={dupFilter} onChange={(e) => setDupFilter(e.target.value)} title="pages whose markdown tables are identical">
          <option value="">duplicates: all</option><option value="unique">one per duplicate group</option><option value="only">only duplicated tables</option>
        </select>
        <input className="rounded border px-2 py-0.5" placeholder="search PDF path" value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="text-xs text-slate-500">↑/↓ page · a approve · r reject · n not a table</span>
        {data?.dups && <span className="text-xs text-slate-500">{data.dups.state === "ready" ? `${data.dups.pages} pages in ${data.dups.groups} duplicate groups` : "finding duplicates…"}</span>}
        {note && <span className="text-xs text-green-700">{note}</span>}
        {err && <span className="text-red-600">{err}</span>}
      </div>
      {data && !data.md_root_exists && (
        <div className="border-b border-amber-300 bg-amber-50 px-4 py-1 text-xs text-amber-800">
          No markdown folder at <code>{data.md_root}</code> yet. Pull it from the bucket: <code>gcloud storage rsync -r gs://…/md table-extraction/colab-md</code>. Page images still show.
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <aside className="w-72 shrink-0 overflow-y-auto border-r border-slate-200 bg-white">
          {items.map((i) => (
            <button key={i.key} onClick={() => setSel(i.key)} className={`flex w-full items-start gap-2 border-b border-slate-100 px-3 py-2 text-left hover:bg-slate-50 ${cur?.key === i.key ? "bg-blue-50" : ""}`}>
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${GATE_DOT[i.gate]}`} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{i.pdf} · p{i.page}</span>
                <span className="block truncate text-xs text-slate-500">{i.group.slice(0, 8)} · {i.flag === "docling" ? "Docling" : "PyMuPDF only"}{i.dup_n ? ` · ×${i.dup_n} dup` : ""}</span>
              </span>
            </button>
          ))}
          {data && items.length < data.total && <button className="w-full p-3 text-sm text-blue-600" onClick={more}>Load more ({items.length} of {data.total})</button>}
          {data && !data.total && <div className="p-4 text-sm text-slate-500">Nothing matches.</div>}
        </aside>
        <main className="flex min-w-0 flex-1 flex-col">
          {cur ? (
            <>
              <div className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2">
                <div className="min-w-0 flex-1">
                  <div className="truncate font-semibold">{cur.pdf} · page {cur.page}</div>
                  <div className="truncate text-xs text-slate-500">{cur.group} · {cur.flag === "docling" ? "Docling found a table" : "PyMuPDF only (check for a false positive)"}</div>
                </div>
                <span className="text-sm text-slate-600">{GATE_LABEL[cur.gate]}</span>
                <button className="rounded bg-green-600 px-3 py-1 text-sm font-medium text-white hover:bg-green-700" onClick={() => setGateFor(cur, "approved")}>Approve</button>
                <button className="rounded bg-red-600 px-3 py-1 text-sm font-medium text-white hover:bg-red-700" onClick={() => setGateFor(cur, "rejected")}>Reject</button>
                <button className="rounded bg-amber-500 px-3 py-1 text-sm font-medium text-white hover:bg-amber-600" onClick={() => setGateFor(cur, "not_table")}>Not a table</button>
                <button className="rounded border px-3 py-1 text-sm disabled:opacity-40" disabled={cur.gate === "pending_review"} onClick={() => setGateFor(cur, "pending_review")}>Reset</button>
                <span className="flex overflow-hidden rounded border text-xs">
                  <button className={`px-2 py-1 ${pageView === "md" ? "bg-slate-800 text-white" : ""}`} onClick={() => setPageView("md")}>Markdown</button>
                  <button className={`px-2 py-1 ${pageView === "html" ? "bg-slate-800 text-white" : ""}`} onClick={() => setPageView("html")}>HTML</button>
                </span>
                <label className="flex items-center gap-1 text-xs text-slate-600"><input type="checkbox" checked={raw} onChange={(e) => setRaw(e.target.checked)} />raw</label>
                <a className="text-xs text-blue-600" target="_blank" rel="noreferrer" href={`/api/pdf?path=${encodeURIComponent(cur.source)}#page=${cur.page}`}>open PDF</a>
              </div>
              {cur.dup_group && (
                <div className="flex flex-wrap items-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-1.5 text-xs text-amber-900">
                  <span className="font-medium">Duplicate table: the same table is on {cur.dup_n} pages.</span>
                  <label className="flex items-center gap-1"><input type="checkbox" checked={applyDups} onChange={(e) => setApplyDups(e.target.checked)} />apply my decision to the other pages that are still awaiting review</label>
                  <span className="truncate text-slate-600">{members.filter((m) => m.key !== cur.key).slice(0, 6).map((m) => `${m.pdf} p${m.page} (${GATE_LABEL[m.gate]})`).join(" · ")}{members.length > 7 ? " …" : ""}</span>
                </div>
              )}
              <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-slate-50 px-4 py-1.5 text-xs">
                <label className="flex items-center gap-1 font-medium"><input type="checkbox" checked={draw} onChange={(e) => setDraw(e.target.checked)} />Draw boxes</label>
                {!!mergedBoxes.length && <label className="flex items-center gap-1 font-medium text-violet-700"><input type="checkbox" checked={showMerged} onChange={(e) => setShowMerged(e.target.checked)} />Show {mergedBoxes.length} merged candidate{mergedBoxes.length === 1 ? "" : "s"}</label>}
                {!boxes.length && <span className="text-slate-500">{draw ? "Drag on the page image to box the table." : "Tick Draw boxes, then drag on the page image to box the table the extractor missed or mangled."}</span>}
                {boxes.map((_, i) => (
                  <span key={i} className={`flex items-center gap-1 rounded border px-1.5 py-0.5 ${selBox === i ? "border-blue-600 bg-blue-50" : "border-slate-300 bg-white"}`}>
                    <button className="font-medium" onClick={() => { setSelBox(i); if (crop[i]?.md !== undefined) setView("md"); }}>Box {i + 1}</button>
                    <button className="rounded bg-blue-600 px-1.5 text-white disabled:opacity-50" disabled={crop[i]?.busy} onClick={() => runBox(i)}>{crop[i]?.busy ? "Running…" : crop[i]?.md !== undefined ? "Re-run Docling" : "Crop PDF + Docling"}</button>
                    {crop[i]?.pdf && <a className="text-blue-600" target="_blank" rel="noreferrer" href={`/api/table-crop-file?rel=${encodeURIComponent(crop[i].pdf!)}`}>crop PDF</a>}
                    <button className="text-red-600" title="delete box" onClick={() => removeBox(i)}>✕</button>
                  </span>
                ))}
              </div>
              <div className="grid min-h-0 flex-1 grid-cols-2">
                <div className="min-h-0 overflow-auto border-r border-slate-200 bg-slate-200 p-2">
                  <div className={`relative mx-auto w-fit max-w-full select-none ${draw ? "cursor-crosshair" : ""}`} onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={onUp}>
                    <img key={cur.key} draggable={false} alt={`${cur.pdf} page ${cur.page}`} className="block max-w-full bg-white shadow"
                         src={`/api/render?path=${encodeURIComponent(cur.source)}&page=${cur.page}&scale=1.8`} />
                    {showMerged && mergedBoxes.map((b) => {
                      const color = b.engine === "docling" ? "border-violet-600 bg-violet-500/10" : b.engine === "pymupdf" ? "border-cyan-600 bg-cyan-500/10" : "border-fuchsia-600 bg-fuchsia-500/10";
                      const tag = b.engine === "docling" ? "bg-violet-600" : b.engine === "pymupdf" ? "bg-cyan-600" : "bg-fuchsia-600";
                      return <div key={`${b.id}:${b.part}`} className={`pointer-events-none absolute border-2 border-dashed ${color}`}
                                  style={{ left: `${b.bbox[0] / b.page_w * 100}%`, top: `${b.bbox[1] / b.page_h * 100}%`, width: `${(b.bbox[2] - b.bbox[0]) / b.page_w * 100}%`, height: `${(b.bbox[3] - b.bbox[1]) / b.page_h * 100}%` }}>
                        <span className={`absolute left-0 top-0 max-w-full truncate px-1 py-0.5 text-[10px] font-medium text-white ${tag}`}>
                          merged · {b.engine} · p{b.pages[0]}–{b.pages[1]} · {b.part}/{b.parts}
                        </span>
                      </div>;
                    })}
                    {boxes.map((b, i) => (
                      <div key={i} onMouseDown={(e) => { e.stopPropagation(); setSelBox(i); }}
                           className={`absolute border-2 ${selBox === i ? "border-blue-600 bg-blue-500/10" : "border-red-500 bg-red-500/5"}`}
                           style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` }}>
                        <span className={`absolute -top-5 left-0 rounded px-1 text-xs text-white ${selBox === i ? "bg-blue-600" : "bg-red-500"}`}>{i + 1}</span>
                      </div>
                    ))}
                    {drag && <div className="absolute border-2 border-dashed border-blue-600 bg-blue-500/10"
                                  style={{ left: `${Math.min(drag.x, drag.x2) * 100}%`, top: `${Math.min(drag.y, drag.y2) * 100}%`, width: `${Math.abs(drag.x2 - drag.x) * 100}%`, height: `${Math.abs(drag.y2 - drag.y) * 100}%` }} />}
                  </div>
                </div>
                <div className="min-h-0 overflow-y-auto bg-white px-5 py-3">
                  {selBox !== null && crop[selBox] && (
                    <div className="mb-2 flex items-center gap-2 border-b border-slate-200 pb-2 text-xs">
                      <button className={`rounded border px-2 py-0.5 ${view === "page" ? "bg-slate-800 text-white" : ""}`} onClick={() => setView("page")}>Page markdown</button>
                      <button className={`rounded border px-2 py-0.5 ${view === "md" ? "bg-slate-800 text-white" : ""}`} disabled={!crop[selBox].md && crop[selBox].md !== ""} onClick={() => setView("md")}>Box {selBox + 1} markdown</button>
                      <button className={`rounded border px-2 py-0.5 ${view === "html" ? "bg-slate-800 text-white" : ""}`} disabled={!crop[selBox].html} onClick={() => setView("html")}>Box {selBox + 1} HTML</button>
                      {crop[selBox].seconds !== undefined && <span className="text-slate-500">Docling {crop[selBox].seconds}s</span>}
                    </div>
                  )}
                  {view !== "page" && selBox !== null && crop[selBox] ? (
                    crop[selBox].busy ? <div className="text-slate-500">Running Docling on the cropped page…</div>
                      : crop[selBox].err ? <div className="text-sm text-red-600">{crop[selBox].err}</div>
                      : view === "md" ? (raw ? <pre className="whitespace-pre-wrap break-words text-xs">{crop[selBox].md}</pre> : <Markdown text={crop[selBox].md ?? ""} />)
                      : <iframe title="docling html" sandbox="" className="h-[70vh] w-full border" srcDoc={crop[selBox].html} />
                  ) : pageView === "html" ? (
                    <div>
                      <div className="mb-2 flex flex-wrap items-center gap-2 border-b border-slate-200 pb-2 text-xs">
                        <label className="flex items-center gap-1">Version
                          <select className="max-w-[22rem] rounded border px-1 py-0.5" value={version} onChange={(e) => setVersion(e.target.value)}>
                            {(versions.length ? versions : [{ id: "orig", label: "Docling original", exists: true }]).map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
                          </select>
                        </label>
                        <select className="rounded border px-1 py-0.5" value={corrMode} onChange={(e) => setCorrMode(e.target.value as "visual" | "text")} title="visual: re-render and compare layout; text: check words against the PDF text layer">
                          <option value="visual">visual loop</option><option value="text">text loop</option>
                        </select>
                        <select className="rounded border px-1 py-0.5" value={corrLoops} onChange={(e) => setCorrLoops(Number(e.target.value))} title="maximum correction rounds">
                          {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} round{n > 1 ? "s" : ""}</option>)}
                        </select>
                        <button className="rounded bg-purple-600 px-2 py-0.5 font-medium text-white disabled:opacity-50" disabled={corr.busy} onClick={runCorrect}>{corr.busy ? "Correcting…" : "Correct HTML to PDF"}</button>
                        {corr.msg && <span className="text-green-700">{corr.msg}</span>}
                        {corr.err && <span className="text-red-600">{corr.err}</span>}
                      </div>
                      {runs.length > 0 && (
                        <div className="mb-2 text-xs text-slate-600">
                          {runs.map((r) => (
                            <div key={r.run}>Run {r.run} ({r.mode}, {r.max_loop} max): {(r.iterations ?? []).map((i: any) => `#${i.iter} ${i.accepted ? "accepted" : i.stopped ?? "rejected"}${i.similarity != null ? ` layout ${i.similarity}` : ""}${i.recall != null ? ` recall ${i.recall}` : ""}`).join(" · ")}</div>
                          ))}
                        </div>
                      )}
                      {pageHtml === null ? <div className="text-slate-500">Loading…</div>
                        : htmlMissing ? <div className="text-sm text-slate-500">{htmlMissing}</div>
                        : raw ? <pre className="whitespace-pre-wrap break-words text-xs">{pageHtml}</pre>
                        : <iframe title="page html" sandbox="" className="h-[70vh] w-full border" srcDoc={pageHtml} />}
                    </div>
                  ) : md === null ? <div className="text-slate-500">Loading…</div>
                    : mdMissing ? <div className="text-sm text-slate-500">{mdMissing}</div>
                    : raw ? <pre className="whitespace-pre-wrap break-words text-xs">{md}</pre> : <Markdown text={md} />}
                </div>
              </div>
            </>
          ) : <div className="p-6 text-slate-500">{data ? "Nothing matches the filters." : "Loading…"}</div>}
        </main>
      </div>
    </div>
  );
}
