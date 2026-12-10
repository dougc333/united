import React, { useEffect, useState } from "react";

// Fix one page of a PDF two ways: (1) draw a box and re-run Docling on a single-page PDF cropped to it,
// (2) run the vision-model correction loop on the page's Docling HTML. Every correction round's HTML is kept on disk.
type Box = [number, number, number, number];
type CropRes = { md?: string; html?: string; pdf?: string; seconds?: number; busy?: boolean; err?: string };
type Ver = { id: string; label: string; exists: boolean };
const q = encodeURIComponent;

export default function PageFixPanel({ source, renderMd }: { source: string; renderMd: (md: string) => React.ReactNode }) {
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(0);
  const [boxes, setBoxes] = useState<Box[]>([]);
  const [draw, setDraw] = useState(true);
  const [drag, setDrag] = useState<{ x: number; y: number; x2: number; y2: number } | null>(null);
  const [crop, setCrop] = useState<Record<number, CropRes>>({});
  const [selBox, setSelBox] = useState<number | null>(null);
  const [tab, setTab] = useState<"box" | "page">("box");
  const [boxView, setBoxView] = useState<"md" | "html">("md");
  const [versions, setVersions] = useState<Ver[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [version, setVersion] = useState("orig");
  const [html, setHtml] = useState<string | null>(null);
  const [htmlMsg, setHtmlMsg] = useState("");
  const [corr, setCorr] = useState<{ busy?: boolean; err?: string; msg?: string }>({});
  const [mode, setMode] = useState<"visual" | "text">("visual");
  const [loops, setLoops] = useState(3);
  const [err, setErr] = useState("");
  const [fixMsg, setFixMsg] = useState<{ ok?: string; err?: string }>({});

  useEffect(() => { setPage(1); setPages(0); fetch(`/api/pdfinfo?path=${q(source)}`).then((r) => r.json()).then((d) => setPages(d.pages ?? 0)).catch(() => {}); }, [source]);

  useEffect(() => {
    setBoxes([]); setCrop({}); setSelBox(null); setDrag(null); setErr(""); setCorr({}); setFixMsg({}); setVersions([]); setRuns([]); setVersion("orig");
    fetch(`/api/table-page-boxes?source=${q(source)}&page=${page}`).then((r) => r.json())
      .then((d) => { setBoxes(d.boxes ?? []); setCrop(Object.fromEntries(Object.entries(d.results ?? {}).map(([k, v]) => [Number(k), v as CropRes]))); }).catch(() => {});
    fetch(`/api/table-page-versions?source=${q(source)}&page=${page}`).then((r) => r.json())
      .then((d) => { setVersions(d.versions ?? []); setRuns(d.runs ?? []); setVersion((d.versions ?? []).some((v: Ver) => v.id === "fixed") ? "fixed" : "orig"); }).catch(() => {});
  }, [source, page]);

  useEffect(() => {
    if (tab !== "page") return;
    setHtml(null); setHtmlMsg("");
    fetch(`/api/table-page-html?source=${q(source)}&page=${page}&version=${q(version)}`)
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => setHtml(d.html ?? ""))
      .catch((e) => { setHtml(""); setHtmlMsg(version === "orig" ? "No Docling HTML for this page yet. “Correct HTML to PDF” runs Docling on the page first (free), then the model loop (costs money)." : String(e)); });
  }, [tab, source, page, version]);

  const saveBoxes = (next: Box[]) => {
    setBoxes(next);
    fetch("/api/table-page-boxes", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ source, page, boxes: next }) })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); }).catch((e) => setErr(`Could not save boxes: ${e}`));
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
    setCrop((c) => Object.fromEntries(Object.entries(c).filter(([k]) => Number(k) !== i).map(([k, v]) => [String(Number(k) > i ? Number(k) - 1 : Number(k)), v])) as Record<number, CropRes>);
    setSelBox(null);
  };
  const runBox = (i: number) => {
    setCrop((c) => ({ ...c, [i]: { busy: true } })); setSelBox(i); setTab("box");
    fetch("/api/table-page-crop-run", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ source, page, index: i, box: boxes[i] }) })
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => { setCrop((c) => ({ ...c, [i]: d })); setBoxView("md"); })
      .catch((e) => setCrop((c) => ({ ...c, [i]: { err: String(e) } })));
  };
  const runCorrect = () => {
    if (!window.confirm(`Correct page ${page}'s HTML against the PDF page with the vision model (${mode} mode, up to ${loops} rounds)?\n\nThis sends the page image to the model API and costs money. Every round's HTML is kept on disk.`)) return;
    setCorr({ busy: true });
    fetch("/api/table-page-correct", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ source, page, mode, max_loop: loops }) })
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => {
        const run = d.run; setVersions(d.versions ?? []); setRuns(d.runs ?? []);
        const last = [...(run.iterations ?? [])].reverse().find((i: any) => i.file);
        setVersion(run.final ? "fixed" : last ? `r${run.run}.iter-${last.iter}` : "orig");
        setCorr({ msg: `Run ${run.run}: ${(run.iterations ?? []).length} round(s); ${run.improved ? "improved, fixed HTML saved" : "no verified improvement"}.` });
      })
      .catch((e) => setCorr({ err: String(e) }));
  };

  const post = (url: string, body: object) => fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })
    .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))));
  const saveVersion = () => {
    setFixMsg({});
    post("/api/page-fix-save", { source, page, version })
      .then((d) => { setVersions(d.versions ?? []); setVersion("fixed"); setFixMsg({ ok: `Saved as ${d.saved}.` }); })
      .catch((e) => setFixMsg({ err: String(e) }));
  };
  const propagate = () => {
    setFixMsg({});
    post("/api/page-fix-propagate", { source, page, apply: false })
      .then((d) => {
        if (!d.pages) { setFixMsg({ ok: d.tables_changed ? "No other page has the same table." : "The saved version changes no table text, so there is nothing to propagate." }); return; }
        if (!window.confirm(`The corrected table is on ${d.pages} other page(s) in ${d.documents} document(s)${d.sample?.length ? ` (e.g. ${d.sample.slice(0, 4).join(", ")})` : ""}.\n\nWrite page-NNN.fixed.html on each with that table replaced? Docling originals are kept, and pages with their own hand-saved fix are skipped.`)) return;
        return post("/api/page-fix-propagate", { source, page, apply: true }).then((r) => setFixMsg({ ok: `Applied to ${r.applied} page(s)${r.skipped_manual ? `; skipped ${r.skipped_manual} with their own saved fix` : ""}.` }));
      })
      .catch((e) => setFixMsg({ err: String(e) }));
  };

  const sb = selBox !== null ? crop[selBox] : undefined;
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-slate-50 px-4 py-1.5 text-xs">
        <span className="font-semibold">Fix a page</span>
        <button className="rounded border px-2 py-0.5 disabled:opacity-40" disabled={page <= 1} onClick={() => setPage(page - 1)}>‹</button>
        <label className="flex items-center gap-1">page <input type="number" min={1} max={pages || undefined} className="w-16 rounded border px-1 py-0.5" value={page} onChange={(e) => setPage(Math.max(1, Math.min(pages || 9999, Number(e.target.value) || 1)))} /> of {pages || "…"}</label>
        <button className="rounded border px-2 py-0.5 disabled:opacity-40" disabled={!!pages && page >= pages} onClick={() => setPage(page + 1)}>›</button>
        <span className="mx-1 text-slate-300">|</span>
        <b>Option 1</b>
        <label className="flex items-center gap-1 font-medium"><input type="checkbox" checked={draw} onChange={(e) => setDraw(e.target.checked)} />draw boxes</label>
        <button className="rounded border px-2 py-0.5" onClick={() => { saveBoxes([...boxes, [0, 0, 1, 1]]); setSelBox(boxes.length); }}>whole page</button>
        {boxes.map((_, i) => (
          <span key={i} className={`flex items-center gap-1 rounded border px-1.5 py-0.5 ${selBox === i ? "border-blue-600 bg-blue-50" : "border-slate-300 bg-white"}`}>
            <button className="font-medium" onClick={() => { setSelBox(i); setTab("box"); }}>Box {i + 1}</button>
            <button className="rounded bg-blue-600 px-1.5 text-white disabled:opacity-50" disabled={crop[i]?.busy} onClick={() => runBox(i)}>{crop[i]?.busy ? "Running…" : crop[i]?.md !== undefined ? "Re-run Docling" : "Crop PDF + Docling"}</button>
            {crop[i]?.pdf && <a className="text-blue-600" target="_blank" rel="noreferrer" href={`/api/table-crop-file?rel=${q(crop[i].pdf!)}`}>crop PDF</a>}
            <button className="text-red-600" onClick={() => removeBox(i)}>✕</button>
          </span>
        ))}
        {!boxes.length && <span className="text-slate-500">drag on the page to box a table</span>}
        {err && <span className="text-red-600">{err}</span>}
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-2">
        <div className="min-h-0 overflow-auto border-r border-slate-200 bg-slate-200 p-2">
          <div className={`relative mx-auto w-fit max-w-full select-none ${draw ? "cursor-crosshair" : ""}`} onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={onUp}>
            <img key={`${source}#${page}`} draggable={false} alt={`page ${page}`} className="block max-w-full bg-white shadow" src={`/api/render?path=${q(source)}&page=${page}&scale=1.8`} />
            {boxes.map((b, i) => (
              <div key={i} onMouseDown={(e) => { e.stopPropagation(); setSelBox(i); }} className={`absolute border-2 ${selBox === i ? "border-blue-600 bg-blue-500/10" : "border-red-500 bg-red-500/5"}`}
                   style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` }}>
                <span className={`absolute -top-5 left-0 rounded px-1 text-xs text-white ${selBox === i ? "bg-blue-600" : "bg-red-500"}`}>{i + 1}</span>
              </div>
            ))}
            {drag && <div className="absolute border-2 border-dashed border-blue-600 bg-blue-500/10" style={{ left: `${Math.min(drag.x, drag.x2) * 100}%`, top: `${Math.min(drag.y, drag.y2) * 100}%`, width: `${Math.abs(drag.x2 - drag.x) * 100}%`, height: `${Math.abs(drag.y2 - drag.y) * 100}%` }} />}
          </div>
        </div>
        <div className="min-h-0 overflow-y-auto bg-white px-4 py-3">
          <div className="mb-2 flex items-center gap-2 border-b border-slate-200 pb-2 text-xs">
            <button className={`rounded border px-2 py-0.5 ${tab === "box" ? "bg-slate-800 text-white" : ""}`} onClick={() => setTab("box")}>Option 1 · boxed Docling</button>
            <button className={`rounded border px-2 py-0.5 ${tab === "page" ? "bg-slate-800 text-white" : ""}`} onClick={() => setTab("page")}>Option 2 · correct page HTML</button>
          </div>
          {tab === "box" ? (
            selBox === null || !sb ? <div className="text-sm text-slate-500">Draw a box on the table (or “whole page”), then “Crop PDF + Docling”. The cropped single-page PDF, markdown and HTML are saved under table-extraction/table-page-crops/.</div>
              : sb.busy ? <div className="text-slate-500">Running Docling on the cropped page…</div>
              : sb.err ? <div className="text-sm text-red-600">{sb.err}</div>
              : <div>
                  <div className="mb-2 flex items-center gap-2 text-xs">
                    <button className={`rounded border px-2 py-0.5 ${boxView === "md" ? "bg-slate-800 text-white" : ""}`} onClick={() => setBoxView("md")}>Box {selBox + 1} markdown</button>
                    <button className={`rounded border px-2 py-0.5 ${boxView === "html" ? "bg-slate-800 text-white" : ""}`} onClick={() => setBoxView("html")}>Box {selBox + 1} HTML</button>
                    {sb.seconds !== undefined && <span className="text-slate-500">Docling {sb.seconds}s</span>}
                  </div>
                  {boxView === "md" ? renderMd(sb.md ?? "") : <iframe title="box html" sandbox="" className="h-[70vh] w-full border" srcDoc={sb.html} />}
                </div>
          ) : (
            <div>
              <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                <label className="flex items-center gap-1">Version
                  <select className="max-w-[20rem] rounded border px-1 py-0.5" value={version} onChange={(e) => setVersion(e.target.value)}>
                    {(versions.length ? versions : [{ id: "orig", label: "Docling original", exists: true }]).map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
                  </select>
                </label>
                <select className="rounded border px-1 py-0.5" value={mode} onChange={(e) => setMode(e.target.value as "visual" | "text")}><option value="visual">visual loop</option><option value="text">text loop</option></select>
                <select className="rounded border px-1 py-0.5" value={loops} onChange={(e) => setLoops(Number(e.target.value))}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} round{n > 1 ? "s" : ""}</option>)}</select>
                <button className="rounded bg-purple-600 px-2 py-0.5 font-medium text-white disabled:opacity-50" disabled={corr.busy} onClick={runCorrect}>{corr.busy ? "Correcting…" : "Correct HTML to PDF"}</button>
                {corr.msg && <span className="text-green-700">{corr.msg}</span>}{corr.err && <span className="text-red-600">{corr.err}</span>}
              </div>
              <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                <button className="rounded bg-green-600 px-2 py-0.5 font-medium text-white disabled:opacity-40" disabled={version === "orig" || version === "fixed"} onClick={saveVersion} title="make the version shown the page's saved corrected HTML (page-NNN.fixed.html), even if the loop rejected it">Use this version</button>
                <button className="rounded bg-amber-500 px-2 py-0.5 font-medium text-white disabled:opacity-40" disabled={!versions.some((v) => v.id === "fixed")} onClick={propagate} title="replace the same table on every other page that has it">Apply table fix to duplicates</button>
                {fixMsg.ok && <span className="text-green-700">{fixMsg.ok}</span>}{fixMsg.err && <span className="text-red-600">{fixMsg.err}</span>}
              </div>
              {runs.map((r) => <div key={r.run} className="mb-1 text-xs text-slate-600">Run {r.run} ({r.mode}): {(r.iterations ?? []).map((i: any) => `#${i.iter} ${i.accepted ? "accepted" : i.stopped ?? "rejected"}${i.similarity != null ? ` layout ${i.similarity}` : ""}${i.recall != null ? ` recall ${i.recall}` : ""}`).join(" · ")}</div>)}
              {html === null ? <div className="text-slate-500">Loading…</div> : htmlMsg ? <div className="text-sm text-slate-500">{htmlMsg}</div> : <iframe title="page html" sandbox="" className="h-[70vh] w-full border" srcDoc={html} />}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
