import React, { useEffect, useMemo, useRef, useState } from "react";
import DRAW_JS from "../components/iframeDraw.js?raw";

const ENGINES = ["pymupdf", "docling", "mineru"];
// one colour per detection option, used for its boxes on the page, its tab on the right and the legend
const COLOR = { pymupdf: "#1a56db", docling: "#e03131", mineru: "#9c36b5", user: "#2f9e44", saved: "#0c8599" };
const FORMATS = ["html", "md", "csv"];
const LABEL = { pymupdf: "PyMuPDF", docling: "Docling", mineru: "MinerU", tie: "Tie", neither: "Neither" };
const HTML_CSS = "body{font:13px system-ui,sans-serif;margin:8px}table{border-collapse:collapse}td,th{border:1px solid #bbb;padding:3px 6px;vertical-align:top}th{background:#f1f1f1}";

function TableView({ engine, item, fmt, onChanged, sel, toggle }) {
  const files = item[engine];
  const [texts, setTexts] = useState({});
  useEffect(() => {
    let live = true;
    setTexts({});
    files.forEach((f) =>
      fetch(`/api/table?engine=${engine}&group=${encodeURIComponent(item.group)}&pdf=${encodeURIComponent(item.pdf)}&file=${f.file}&fmt=${fmt}`)
        .then((r) => (r.ok ? r.text() : `(${r.status})`))
        .then((t) => live && setTexts((p) => ({ ...p, [f.file]: t }))),
    );
    return () => { live = false; };
  }, [engine, item.key, fmt]);
  if (!files.length)
    return <div className="empty">{engine === "docling" && !item.docling_done ? "Docling has not processed this PDF yet."
      : engine === "mineru" ? "MinerU is slow (10-15 s per page), so it only runs on boxes you draw: use \"MinerU extract\" on the left, or extract_tables.py --engine mineru."
      : `${LABEL[engine]} found no table on this page.`}</div>;
  return files.map((f) => (
    <div key={f.file} className="tbl">
      <div className="tblhead">
        {(f.kind === "page" || f.kind === "manual") && f.boxes?.length > 0 && (
          <label className="pick"><input type="checkbox" checked={sel.includes(f.file)} onChange={() => toggle(f.file)} /> merge</label>
        )}
        {f.kind === "merged" ? `pages ${f.pages[0]}–${f.pages[1]} (joined across the page break)`
          : f.kind === "manual" ? `${f.merged_from ? `merged by hand (${f.merged_from.join(" + ")})` : "drawn by hand"} · page${f.pages[0] === f.pages[1] ? ` ${f.pages[0]}` : `s ${f.pages[0]}–${f.pages[1]}`}`
          : `page ${f.pages[0]}`} · {f.file} · {f.rows} rows × {f.cols} cols
        {f.kind === "manual" && (
          <button className="mini" onClick={() => fetch(`/api/manual?group=${encodeURIComponent(item.group)}&pdf=${encodeURIComponent(item.pdf)}&file=${f.file}&engine=${engine}`, { method: "DELETE" }).then(onChanged)}>delete</button>
        )}
      </div>
      {fmt === "html" ? (
        <iframe title={f.file} sandbox="" className="htmlframe" srcDoc={`<style>${HTML_CSS}</style>${texts[f.file] ?? ""}`} />
      ) : (
        <pre>{texts[f.file] ?? "loading…"}</pre>
      )}
    </div>
  ));
}

// Native Chrome viewer: only the page is reliable (#page=N); its vertical-offset parameter depends on zoom and window size.
function nativeUrl(item) {
  return `/api/pdf?path=${encodeURIComponent(item.source)}#page=${item.page}&zoom=page-width`;
}

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// The PDF pages around the table, rendered by the server, with each engine's table box drawn on top and the view scrolled
// to the table (blue = PyMuPDF, orange = Docling). A table that continues over a page break shows both pieces.
const HANDLES = ["nw", "ne", "sw", "se"].map((c) => `<div class="h ${c}" data-c="${c}"></div>`).join("");

function renderedDoc(item, sizes, docItems = [item]) {
  const boxes = [], ctxs = [], seen = new Set();
  // a table joined across a page break has one box per page; mark the edges that continue so the pieces read as one box
  // every table of the document is drawn; the ones that belong to the table being reviewed are solid, the rest are faded
  for (const it of docItems) for (const eng of ENGINES) for (const e of it[eng]) {
    if (seen.has(eng + e.file)) continue;
    seen.add(eng + e.file);
    (e.boxes || []).forEach((b, i, all) =>
      boxes.push({ ...b, eng, file: e.file, cur: it.key === item.key, manual: e.kind === "manual", joinPrev: i > 0, joinNext: i < all.length - 1, pages: e.pages }));
    if (e.context) ctxs.push({ ...e.context, eng, file: e.file, cur: it.key === item.key });   // heading / caption found above the table
  }
  const pgs = [item.page, ...boxes.map((b) => b.page)];
  const from = Math.max(1, Math.min(...pgs) - 1), to = Math.min(sizes.length, Math.max(...pgs) + 1);
  const first = boxes.filter((b) => b.cur && b.page === item.page).sort((x, y) => x.bbox[1] - y.bbox[1])[0];
  let html = "";
  for (let p = from; p <= to; p++) {
    const [w, h] = sizes[p - 1];
    const src = `/api/render?path=${encodeURIComponent(item.source)}&page=${p}`;
    html += `<div class="pg" id="pg${p}" data-page="${p}" data-w="${w}" data-h="${h}" style="aspect-ratio:${w}/${h}"><img loading="lazy" src="${src}"><span class="n">page ${p}</span>`;
    for (const b of boxes.filter((x) => x.page === p)) {
      const [x0, y0, x1, y1] = b.bbox;
      const id = b === first ? ' id="target"' : "";
      const cls = `box ${b.manual ? "man" : b.eng}${b.cur ? "" : " oth"}${b.joinPrev ? " nt" : ""}${b.joinNext ? " nb" : ""}`;
      const tag = (b.joinNext ? `<span class="tag bot">▼ continues on page ${b.page + 1}</span>` : "") +
        (b.joinPrev ? `<span class="tag top">▲ continued from page ${b.page - 1}</span>` : "");
      html += `<div class="${cls}"${id} title="${b.manual ? "saved hand-drawn piece " : ""}${esc(b.eng)} ${esc(b.file)} — drag a corner to turn it into an editable box" style="left:${(x0 / w) * 100}%;top:${(y0 / h) * 100}%;width:${((x1 - x0) / w) * 100}%;height:${((y1 - y0) / h) * 100}%">${tag}${HANDLES}</div>`;
    }
    for (const c of ctxs.filter((x) => x.page === p)) {
      const [x0, y0, x1, y1] = c.bbox;
      const label = [c.heading_path && c.heading_path.length > 1 ? c.heading_path.join(" › ") : c.heading, c.caption].filter(Boolean).join(" — ");
      html += `<div class="ctx ${c.eng}${c.cur ? "" : " oth"}" title="${esc(c.eng)} heading above ${esc(c.file)}: ${esc(label)}" style="left:${(x0 / w) * 100}%;top:${(y0 / h) * 100}%;width:${((x1 - x0) / w) * 100}%;height:${((y1 - y0) / h) * 100}%"><span class="ct">${esc(label.length > 70 ? label.slice(0, 69) + "…" : label || c.eng + " heading")}</span></div>`;
    }
    html += "</div>";
  }
  const css = "body{margin:0;background:#5b5b5b}.pg{position:relative;margin:8px auto;width:calc(100% - 16px);background:#fff;box-shadow:0 1px 4px #0008}" +
    ".pg img{display:block;width:100%;height:100%}.n{position:absolute;right:4px;top:2px;font:11px sans-serif;background:#000a;color:#fff;padding:1px 5px;border-radius:3px}" +
    ".box{position:absolute;box-sizing:border-box;border:2px solid}.pymupdf{border-color:#1a56db;background:#1a56db22}.docling{border-color:#e03131;border-style:dashed;background:#e0313122}.mineru{border-color:#9c36b5;border-style:double;border-width:4px;background:#9c36b522}" +
    ".ctx{position:absolute;box-sizing:border-box;border:2px solid #d97706;background:#fbbf2433;pointer-events:none}.ctx.docling{border-style:dashed}.ct{position:absolute;left:0;top:-13px;font:9px sans-serif;background:#d97706;color:#fff;padding:0 3px;white-space:nowrap}" +
    ".oth{opacity:.55}.man{border-color:#0c8599;border-style:dotted;background:none}.nb{border-bottom:0}.nt{border-top:0}.tag{position:absolute;left:0;font:10px sans-serif;color:#fff;padding:0 4px;white-space:nowrap}" +
    ".h{position:absolute;width:11px;height:11px;background:#2f9e44;border:1px solid #fff;box-sizing:border-box;z-index:5}.h.nw{left:-6px;top:-6px;cursor:nwse-resize}.h.ne{right:-6px;top:-6px;cursor:nesw-resize}" +
    ".h.sw{left:-6px;bottom:-6px;cursor:nesw-resize}.h.se{right:-6px;bottom:-6px;cursor:nwse-resize}" +
    ".user .x{z-index:6;position:absolute;right:-2px;top:-15px;background:#c92a2a;color:#fff;font:12px/13px sans-serif;padding:0 5px;cursor:pointer;border-radius:2px}.user .x:hover{background:#7d1212}" +
    ".user.sel{border-color:#f08c00;background:#f08c0033}.user{position:absolute;box-sizing:border-box;border:2px dashed #2f9e44;background:#2f9e4426}.user::after{content:attr(data-n);position:absolute;left:0;top:-15px;background:#2f9e44;color:#fff;font:10px sans-serif;padding:0 4px}" +
    ".pymupdf .tag{background:#1a56db}.docling .tag{background:#e03131;left:auto;right:0}.mineru .tag{background:#9c36b5;left:35%}.tag.bot{bottom:-14px}.tag.top{top:-14px}";
  const js = "addEventListener('load',()=>{const t=document.getElementById('target')||document.getElementById('pg" + item.page + "');" +
    "if(t)scrollTo(0,t.getBoundingClientRect().top+scrollY-70)});";
  return `<!doctype html><meta charset="utf-8"><style>${css}</style>${html}<script>${js}\n${DRAW_JS}</script>`;
}

function PdfPane({ item, docItems, onManual }) {
  const [mode, setMode] = useState("pages");
  const [sizes, setSizes] = useState({});
  const [draw, setDraw] = useState(false);
  const [drawn, setDrawn] = useState([]);
  const [hasSel, setHasSel] = useState(false);
  const [pmode, setPmode] = useState("overlay");   // how "page as HTML" renders the page
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [saved, setSaved] = useState("");
  const frame = useRef(null);
  const [auto, setAuto] = useState(() => localStorage.getItem("autoExtract") || "pymupdf");   // engine to run as soon as a box is drawn
  const autoRef = useRef(auto), extractRef = useRef(null), prevLen = useRef(0);
  autoRef.current = auto;
  useEffect(() => {
    if (sizes[item.source]) return;
    fetch(`/api/pdfinfo?path=${encodeURIComponent(item.source)}`).then((r) => r.json()).then((d) => setSizes((s) => ({ ...s, [item.source]: d.sizes })));
  }, [item.source]);
  useEffect(() => { setDrawn([]); setMsg(""); setSaved(""); }, [item.key]);
  useEffect(() => {
    const on = (e) => { if (e.source === frame.current?.contentWindow && e.data?.type === "boxes") {
      const bx = e.data.boxes;
      setDrawn(bx); setHasSel(!!e.data.selected);
      if (autoRef.current !== "off" && bx.length > prevLen.current) extractRef.current(autoRef.current, bx);   // a new box: extract it right away
      prevLen.current = bx.length;
    } };
    window.addEventListener("message", on);
    return () => window.removeEventListener("message", on);
  }, []);
  const post = (m) => frame.current?.contentWindow?.postMessage(m, "*");
  useEffect(() => { post({ type: "draw", on: draw }); }, [draw]);
  useEffect(() => {
    const k = (e) => { if ((e.key === "Delete" || e.key === "Backspace") && !["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) post({ type: "delsel" }); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  const extract = (engine, bx = drawn) => {
    setBusy(true); setMsg(`extracting with ${LABEL[engine]}…${engine === "docling" ? " (the first Docling run loads its models, ~20 s)" : engine === "mineru" ? " (MinerU is slow: ~15-30 s per box)" : ""}`);
    fetch("/api/manual", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ group: item.group, pdf: item.pdf, source: item.source, engine, anchor_page: item.page, boxes: bx }) })
      .then((r) => r.json().then((j) => (r.ok ? j : Promise.reject(j.detail || "failed"))))
      .then((j) => {
        setMsg(`${LABEL[engine]}: ` + j.boxes.map((b) => (b.error ? `p${b.page} ${b.error}` : `p${b.page} ${b.rows} rows`)).join(" · ") +
          (j.boxes.filter((b) => b.file).length > 1 ? " — tick the portions on the right and press Merge" : ""));
        post({ type: "clear" }); prevLen.current = 0; if (autoRef.current === "off") setDraw(false);
        if (j.boxes.some((b) => b.file)) onManual(j.key, engine);
      })
      .catch((e) => setMsg(`failed: ${e}`))
      .finally(() => setBusy(false));
  };
  extractRef.current = extract;
  const pages = mode === "pages" && sizes[item.source];
  return (
    <div className="left">
      <div className="paneTitle" title={item.source_abs}>
        <b>{item.source}</b>
        <div className="sub">{item.source_abs}</div>
        <div className="sub">
          table starts on page {item.page}{item.top != null ? `, ${Math.round(item.top)} pt from the top` : ""}
          {" · "}
          <button className={mode === "pages" ? "on mini" : "mini"} onClick={() => setMode("pages")}>pages + table boxes</button>
          <button className={mode === "native" ? "on mini" : "mini"} onClick={() => setMode("native")}>native PDF viewer</button>
          <span className="pagehtml" title="the PDF page as one self-contained HTML file">
            page as HTML <select value={pmode} onChange={(e) => setPmode(e.target.value)}>
              <option value="overlay">image + selectable text</option><option value="image">image only</option>
              <option value="text">positioned text</option><option value="svg">vector (svg)</option><option value="flow">flowing text</option>
            </select>
            {" "}<a href={`/api/pagehtml?path=${encodeURIComponent(item.source)}&page=${item.page}&mode=${pmode}`} target="_blank" rel="noreferrer">open</a>
            {" · "}<a href={`/api/pagehtml?path=${encodeURIComponent(item.source)}&page=${item.page}&mode=${pmode}&download=true`}>download</a> p{item.page}
          </span>
          {" · "}
          <button className="mini" title="Save this page (PNG + link to the PDF) in layout_data/pdf for training table-detection models"
            onClick={() => { setSaved("saving…"); fetch("/api/layout-sample", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ source: item.source, page: item.page }) })
              .then((r) => r.ok ? r.json() : r.json().then((j) => Promise.reject(j.detail || r.status)))
              .then((j) => setSaved(`saved p${item.page} (${j.saved} total)`)).catch((e) => setSaved(`failed: ${e}`)); }}>
            💾 save page for layout data
          </button>{saved && <span className="hint"> {saved}</span>}
          {mode === "pages" && <span className="legend"><i className="pymupdf" /> PyMuPDF <i className="docling" /> Docling <i className="mineru" /> MinerU <i className="user" /> your box <i className="man" /> saved piece <i className="ctx" /> heading above table</span>}
        </div>
        {pages && (
          <div className="sub drawbar">
            <button className={draw ? "on mini" : "mini"} onClick={() => setDraw((d) => !d)}>{draw ? "drawing… (drag on a page)" : "✏ Draw table box"}</button>
            <label className="mini" title="run this engine on a box the moment you finish drawing it, then show the result on the right">auto-extract{" "}
              <select value={auto} onChange={(e) => { setAuto(e.target.value); localStorage.setItem("autoExtract", e.target.value); }}>
                <option value="pymupdf">PyMuPDF</option><option value="docling">Docling</option><option value="off">off</option>
              </select></label>
            <button className="mini" disabled={!drawn.length || busy} onClick={() => extract("pymupdf")}>PyMuPDF extract ({drawn.length})</button>
            <button className="mini" disabled={!drawn.length || busy} onClick={() => extract("docling")}>Docling extract ({drawn.length})</button>
            <button className="mini" disabled={!drawn.length || busy} onClick={() => extract("mineru")} title="slow: about 15-30 s per box">MinerU extract ({drawn.length})</button>
            <button className="mini" disabled={!hasSel} onClick={() => post({ type: "delsel" })} title="click a green box to select it (Delete key works too)">delete selected box</button>
            <button className="mini" disabled={!drawn.length || busy} onClick={() => post({ type: "clear" })}>clear boxes</button>
            <span className="hint">{msg || "Draw a box per table piece (one per page), drag its green corners to resize, × deletes it. Extract each piece with PyMuPDF or Docling, then tick the pieces on the right and Merge."}</span>
          </div>
        )}
      </div>
      {!pages
        ? <iframe key={item.key + mode} title="pdf" src={nativeUrl(item)} />
        : <iframe ref={frame} key={item.key + mode} title="pdf" srcDoc={renderedDoc(item, sizes[item.source], docItems)} onLoad={() => post({ type: "draw", on: draw })} />}
    </div>
  );
}

// the engines disagree when only one found the table, or their biggest tables differ in column count or by more than 2 rows
function disagree(i) {
  if (!i.pymupdf.length || !i.docling.length) return true;
  const big = (l) => l.reduce((a, e) => ((e.rows || 0) > (a.rows || 0) ? e : a), l[0]);
  const a = big(i.pymupdf), b = big(i.docling);
  return a.cols !== b.cols || Math.abs((a.rows || 0) - (b.rows || 0)) > 2;
}

export default function Review() {
  const [data, setData] = useState({ items: [], choices: {} });
  const [group, setGroup] = useState("");
  const [pdf, setPdf] = useState("");
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [onlyBoth, setOnlyBoth] = useState(false);
  const [onlyMulti, setOnlyMulti] = useState(false);   // tables that continue across a page break
  const [onlyDiff, setOnlyDiff] = useState(false);    // the two engines disagree: different shape, or only one found it
  const [minRows, setMinRows] = useState(0);
  const [hideDup, setHideDup] = useState(false);   // keep only the first copy of identical tables
  const [scored, setScored] = useState("");   // "" | "both" (run on PyMuPDF + Docling by BothScoreWorkflow) | "pending" (still gated for review)
  const [both, setBoth] = useState({ rows: {}, summary: null });
  const loadBoth = () => fetch("/api/both-scores").then((r) => (r.ok ? r.json() : null)).then((d) => d && setBoth(d)).catch(() => {});
  useEffect(() => { loadBoth(); }, []);
  const setGate = (key, gate) => fetch("/api/both-gate", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key, gate }) }).then(loadBoth);
  const [idx, setIdx] = useState(0);
  const [engine, setEngine] = useState("pymupdf");
  const [fmt, setFmt] = useState("html");
  const [note, setNote] = useState("");
  const noteRef = useRef(null);
  const [pendingKey, setPendingKey] = useState(null);
  const [sel, setSel] = useState({ pymupdf: [], docling: [], mineru: [] });   // portions ticked for merging, per engine, for the current item
  const [mergeMsg, setMergeMsg] = useState("");

  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState("");
  const load = (refresh = false) => {
    setLoading(true);
    setLoadErr("");
    return fetch(`/api/items${refresh ? "?refresh=true" : ""}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(`HTTP ${r.status}`)))
      .then((d) => { setData(d); return d; })
      .catch((e) => setLoadErr(String(e)))
      .finally(() => setLoading(false));
  };
  const [bookmark, setBookmark] = useState(null);
  useEffect(() => {   // on power-up: load, then jump to the saved bookmark
    load().then((d) => { if (d?.bookmark) { setBookmark(d.bookmark); setPendingKey(d.bookmark.key); } });
  }, []);
  const groups = useMemo(() => [...new Set(data.items.map((i) => i.group))], [data]);
  const pdfs = useMemo(() => [...new Set(data.items.filter((i) => !group || i.group === group).map((i) => i.pdf))], [data, group]);
  const list = useMemo(
    () => data.items.filter((i) =>
      (!group || i.group === group) && (!pdf || i.pdf === pdf) &&
      (!onlyOpen || !data.choices[i.key]) && (!onlyBoth || (i.pymupdf.length && i.docling.length)) &&
      (!onlyMulti || [...i.pymupdf, ...i.docling].some((e) => e.pages && e.pages[1] > e.pages[0])) &&
      (!onlyDiff || disagree(i)) && (!hideDup || !i.dup_of) &&
      (!scored || (both.rows[`${i.group}/${i.pdf}`] && (scored !== "pending" || both.rows[`${i.group}/${i.pdf}`].gate === "pending_review"))) &&
      (!minRows || Math.max(0, ...[...i.pymupdf, ...i.docling].map((e) => e.rows || 0)) >= minRows)),
    [data, group, pdf, onlyOpen, onlyBoth, onlyMulti, onlyDiff, minRows, hideDup, scored, both],
  );
  const item = list[Math.min(idx, list.length - 1)];
  useEffect(() => {   // the latest table viewed is the only bookmark kept; the app reopens there
    if (!item) return;
    const t = setTimeout(() => fetch("/api/bookmark", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: item.key }) }), 600);
    return () => clearTimeout(t);
  }, [item?.key]);
  // reload just one PDF's items (after a hand-drawn extract or merge) instead of all 56k, and splice them in place
  const reloadDoc = (it) =>
    fetch(`/api/items?group=${encodeURIComponent(it.group)}&pdf=${encodeURIComponent(it.pdf)}&refresh=true`)
      .then((r) => (r.ok ? r.json() : Promise.reject(`HTTP ${r.status}`)))
      .then((d) => setData((cur) => {
        const fresh = new Map(d.items.map((i) => [i.key, i]));
        const out = cur.items.map((i) => (fresh.has(i.key) ? { ...i, ...fresh.get(i.key), layout: i.layout, dup_of: i.dup_of, dup_total: i.dup_total } : i))
          .filter((i) => i.group !== it.group || i.pdf !== it.pdf || fresh.has(i.key));
        const have = new Set(out.map((i) => i.key));
        const add = d.items.filter((i) => !have.has(i.key));
        if (add.length) { const at = out.map((i) => i.group === it.group && i.pdf === it.pdf).lastIndexOf(true); out.splice(at + 1, 0, ...add); }
        return { ...cur, items: out };
      }))
      .catch((e) => setLoadErr(String(e)));
  const docItems = useMemo(() => (item ? data.items.filter((i) => i.group === item.group && i.pdf === item.pdf) : []), [data, item?.group, item?.pdf]);
  const samePdf = (a, b) => a && b && a.group === b.group && a.pdf === b.pdf;
  const docStarts = useMemo(() => list.reduce((a, it, i) => (i === 0 || !samePdf(list[i - 1], it) ? [...a, i] : a), []), [list]);
  const curDoc = Math.max(0, docStarts.filter((st) => st <= Math.min(idx, list.length - 1)).length - 1);
  const goDoc = (n) => docStarts.length && setIdx(docStarts[Math.min(Math.max(n, 0), docStarts.length - 1)]);
  // the right-hand panel lists every table of the document (each page's tables), not just the first page's
  const viewItem = useMemo(() => !item ? item : docItems.length < 2 ? item : ({ ...item,
    pymupdf: docItems.flatMap((i) => i.pymupdf), docling: docItems.flatMap((i) => i.docling), mineru: docItems.flatMap((i) => i.mineru || []) }), [item, docItems]);
  const saved = item && data.choices[item.key];
  useEffect(() => { setNote(saved?.note ?? ""); setSel({ pymupdf: [], docling: [], mineru: [] }); setMergeMsg(""); }, [item?.key]);
  const [specMsg, setSpecMsg] = useState("");
  useEffect(() => { setSpecMsg(""); }, [item?.key, engine]);
  const saveSpec = () => {
    setSpecMsg("saving…");
    fetch("/api/spec-tables", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ group: item.group, pdf: item.pdf, engine: sel[engine].length ? engine : "all", files: sel[engine] }) })
      .then((r) => r.json().then((j) => (r.ok ? j : Promise.reject(j.detail || "failed"))))
      .then((j) => setSpecMsg(`saved ${j.saved} box${j.saved === 1 ? "" : "es"} (${j.tables} table${j.tables === 1 ? "" : "s"}) to ${j.spec}`))
      .catch((e) => setSpecMsg(`failed: ${typeof e === "string" ? e : JSON.stringify(e)}`));
  };
  const toggle = (file) => setSel((s) => ({ ...s, [engine]: s[engine].includes(file) ? s[engine].filter((x) => x !== file) : [...s[engine], file] }));
  const merge = () => {
    setMergeMsg("merging…");
    fetch("/api/manual/merge", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ group: item.group, pdf: item.pdf, engine, anchor_page: item.page, files: sel[engine] }) })
      .then((r) => r.json().then((j) => (r.ok ? j : Promise.reject(j.detail || "failed"))))
      .then((j) => { setMergeMsg(`merged into ${j.file} (${j.rows} rows)`); setSel((s) => ({ ...s, [engine]: [] })); return reloadDoc(item).then(() => setPendingKey(item.key)); })
      .catch((e) => setMergeMsg(`merge failed: ${typeof e === "string" ? e : JSON.stringify(e)}`));
  };
  useEffect(() => { setIdx(0); }, [group, pdf, onlyOpen, onlyBoth, onlyMulti, onlyDiff, minRows, hideDup]);
  useEffect(() => {  // declared after the reset above so a requested jump wins over idx=0
    if (!pendingKey) return;
    const i = list.findIndex((x) => x.key === pendingKey);
    if (i >= 0) setIdx(i);
    setPendingKey(null);
  }, [list, pendingKey]);

  // the most recently saved choice marks where the review stopped
  const last = useMemo(() => {
    const e = Object.entries(data.choices).sort((a, b) => (a[1].at < b[1].at ? 1 : -1))[0];
    if (!e) return null;
    const [group, pdf, pg] = e[0].split("/");
    return { key: e[0], group, pdf, page: +pg.slice(1), better: e[1].better };
  }, [data.choices]);
  const goLast = () => { setGroup(""); setPdf(""); setOnlyOpen(false); setOnlyBoth(false); setOnlyMulti(false); setOnlyDiff(false); setMinRows(0); setHideDup(false); setPendingKey(last.key); };

  const save = (better) => {
    if (!item) return;
    fetch("/api/choice", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: item.key, better, note }) })
      .then(() => setData((d) => {
        const c = { ...d.choices };
        if (better === null) delete c[item.key]; else c[item.key] = { better, note, at: new Date().toISOString() };
        return { ...d, choices: c };
      }));
  };

  useEffect(() => {
    const onKey = (e) => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT") return;
      if (e.key === "ArrowRight") goDoc(curDoc + 1);
      else if (e.key === "ArrowLeft") goDoc(curDoc - 1);
      else if (e.key === "1") save("pymupdf");
      else if (e.key === "2") save("docling");
      else if (e.key === "3") save("mineru");
      else if (e.key === "4") save("tie");
      else if (e.key === "5") save("neither");
      else if (e.key === "e") setEngine((x) => ENGINES[(ENGINES.indexOf(x) + 1) % ENGINES.length]);
      else if (e.key === "f") setFmt((x) => FORMATS[(FORMATS.indexOf(x) + 1) % FORMATS.length]);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const total = Object.keys(data.choices).length;
  const counts = Object.values(data.choices).reduce((a, c) => ({ ...a, [c.better]: (a[c.better] || 0) + 1 }), {});

  return (
    <div className="review-shell">
      <header>
        <select value={group} onChange={(e) => { setGroup(e.target.value); setPdf(""); }}>
          <option value="">All groups</option>
          {groups.map((g) => <option key={g} value={g}>{g}{last?.group === g ? "  ★ last reviewed" : ""}</option>)}
        </select>
        <select value={pdf} onChange={(e) => setPdf(e.target.value)}>
          <option value="">All PDFs ({pdfs.length})</option>
          {pdfs.map((p) => <option key={p} value={p}>{both.rows[`${group || data.items.find((i) => i.pdf === p)?.group}/${p}`] ? "⚖ " : ""}{p}{last?.pdf === p && (!group || last.group === group) ? "  ★ last reviewed" : ""}</option>)}
        </select>
        <label><input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} /> unreviewed only</label>
        <label><input type="checkbox" checked={onlyBoth} onChange={(e) => setOnlyBoth(e.target.checked)} /> both engines found a table</label>
        <label title="tables that continue onto the next page"><input type="checkbox" checked={onlyMulti} onChange={(e) => setOnlyMulti(e.target.checked)} /> spans pages</label>
        <label title="only one engine found it, or they differ in columns or by more than 2 rows"><input type="checkbox" checked={onlyDiff} onChange={(e) => setOnlyDiff(e.target.checked)} /> engines disagree</label>
        <select value={scored} onChange={(e) => { setScored(e.target.value); setIdx(0); }} title="PDFs that BothScoreWorkflow ran on PyMuPDF and Docling (⚖)">
          <option value="">all PDFs</option>
          <option value="both">⚖ scored on both engines ({both.summary?.pdfs ?? 0})</option>
          <option value="pending">⚖ awaiting review ({both.summary?.gates?.pending_review ?? 0})</option>
        </select>
        <label title="hide small tables">min rows <input className="goto" type="number" min="0" value={minRows} onChange={(e) => setMinRows(+e.target.value || 0)} onKeyDown={(e) => e.stopPropagation()} /></label>
        <label title="identical table text (after merging across pages) already seen earlier in the list"><input type="checkbox" checked={hideDup} onChange={(e) => setHideDup(e.target.checked)} /> hide duplicates</label>
        <button className="nav" onClick={() => goDoc(curDoc - 1)} disabled={!list.length || curDoc <= 0}>◀ Prev document</button>
        <span title="type a document number and press Enter">go to <input className="goto" type="number" min="1" max={docStarts.length} key={curDoc} defaultValue={docStarts.length ? curDoc + 1 : 0}
          onKeyDown={(e) => { if (e.key === "Enter") { const n = parseInt(e.target.value, 10); if (n >= 1) goDoc(n - 1); e.target.blur(); } e.stopPropagation(); }} /> / {docStarts.length}</span>
        <button className="nav" onClick={() => goDoc(curDoc + 1)} disabled={!list.length || curDoc >= docStarts.length - 1}>Next document ▶</button>
        <button onClick={() => load(true)} title="reload items (Docling is still writing)">↻</button>
        {last && (item?.key === last.key
          ? <span className="lastbadge">★ last reviewed table ({LABEL[last.better]})</span>
          : <button className="lastbtn" onClick={goLast} title={`${last.group}/${last.pdf} page ${last.page}`}>★ go to last reviewed: {last.pdf} p{last.page}</button>)}
        <a href="#/">← Home</a> <a href="#/duplicates">Duplicates →</a>
        <span className="stats">reviewed {total}: PyMuPDF {counts.pymupdf || 0} · Docling {counts.docling || 0} · MinerU {counts.mineru || 0} · tie {counts.tie || 0} · neither {counts.neither || 0}</span>
      </header>
      {!item ? <div className="empty">{loading ? "Loading tables…" : loadErr ? `Failed to load /api/items (${loadErr}) — make sure table-review/server.py is running on port 8790.` : "No tables match the filters."}</div> : (
        <>
          {item.layout && (item.layout.layout === "two-column text" || item.layout.two_col_pages.length > 0) && (
            <div className="colbar" title="two_col test in src/make_60_groups/similar_harness_scan.py page_features(): 6+ lines in each half, few crossing the midline">
              ▥ two-column: {item.layout.layout === "two-column text" ? "classified as two-column text" : `PDF is classed ${item.layout.layout}`} · {item.layout.two_col_pages.length} of {item.layout.pages} pages flagged{item.layout.scan === "sampled" ? " (3 sampled pages only)" : ""}
              {item.layout.two_col_pages.length > 0 && item.layout.two_col_pages.length <= 12 ? `: p${item.layout.two_col_pages.join(", p")}` : ""}
              {item.layout.two_col_pages.includes(item.page) && <b> · this page is flagged</b>}
            </div>
          )}
          {both.rows[`${item.group}/${item.pdf}`] && (() => {
            const r = both.rows[`${item.group}/${item.pdf}`], t = (e) => (e.seconds_per_page != null ? `${e.seconds_per_page.toFixed(2)} s/page` : "n/a");
            return (
              <div className={`scorebar ${r.gate}`} title="PyMuPDF and Docling were both run on every page of this PDF. Docling model load time is not counted.">
                ⚖ scored on both engines · agreement {r.agreement == null ? "n/a (no tables)" : `${Math.round(r.agreement * 100)}%`} · {r.matched} matched, {r.pymupdf_only} PyMuPDF only, {r.docling_only} Docling only
                {" "}· PyMuPDF {t(r.pymupdf)} · Docling {t(r.docling)}{r.needs_attention ? " · ⚠ needs attention" : ""} ·{" "}
                <b>{r.gate === "pending_review" ? "awaiting review" : r.gate}</b>
                {r.gate !== "approved" && <button className="mini" onClick={() => setGate(r.key, "approved")}>approve</button>}
                {r.gate !== "rejected" && <button className="mini" onClick={() => setGate(r.key, "rejected")}>reject</button>}
                {r.gate !== "pending_review" && <button className="mini" onClick={() => setGate(r.key, "pending_review")}>reset</button>}
              </div>
            );
          })()}
          {item.dup_total > 1 && (
            <div className="dupbar">
              {item.dup_of
                ? <>⧉ duplicate: same table text as <button className="mini" onClick={() => { setGroup(""); setPdf(""); setOnlyOpen(false); setOnlyBoth(false); setOnlyMulti(false); setOnlyDiff(false); setMinRows(0); setHideDup(false); setPendingKey(item.dup_of); }}>{item.dup_of.replace(/\/p0*/, " p")}</button> · {item.dup_total} copies in all</>
                : <>⧉ first copy of a table that appears {item.dup_total} times</>}
            </div>
          )}
          <div className="panes">
            <PdfPane item={item} docItems={docItems} onManual={(k, eng) => reloadDoc(item).then(() => { setPendingKey(k); setEngine(eng); })} />
            <div className="right">
              <div className="tabs">
                {ENGINES.map((e) => (
                  <button key={e} className={e === engine ? "on" : ""} style={{ borderBottom: `4px solid ${COLOR[e]}` }} onClick={() => setEngine(e)}>
                    {LABEL[e]} ({item[e].length})
                  </button>
                ))}
                <span className="sep" />
                {FORMATS.map((f) => (
                  <button key={f} className={f === fmt ? "on" : ""} onClick={() => setFmt(f)}>{f}</button>
                ))}
              </div>
              <div className="mergebar">
                <button className="nav" disabled={!ENGINES.some((e) => viewItem?.[e]?.length)} onClick={saveSpec}
                  title="write the boxes of the ticked tables, or of every table of every engine in the whole document if none are ticked, into the PDF's spec file">Save boxes to spec ({sel[engine].length || "whole document"})</button>{specMsg && <span className="hint"> {specMsg}</span>}
                <button className="nav" disabled={sel[engine].length < 2} onClick={merge}>Merge selected tables ({sel[engine].length})</button>
                <span className="hint">{mergeMsg || "Tick “merge” on two or more portions (e.g. the page-11 piece and the page-12 piece); they are joined in page order."}</span>
              </div>
              <div className="content"><TableView engine={engine} item={viewItem} fmt={fmt} onChanged={load} sel={sel[engine]} toggle={toggle} /></div>
            </div>
          </div>
          <footer>
            <span>Which is better?</span>
            {["pymupdf", "docling", "mineru", "tie", "neither"].map((b, n) => (
              <button key={b} className={`choice ${saved?.better === b ? "sel" : ""}`} onClick={() => save(b)}>{n + 1} · {LABEL[b]}{b === "tie" || b === "neither" ? "" : " better"}</button>
            ))}
            <button onClick={() => save(null)} disabled={!saved}>clear</button>
            <input ref={noteRef} placeholder="note (saved with the next choice)" value={note} onChange={(e) => setNote(e.target.value)} />
            <span className="saved">{saved ? `saved: ${LABEL[saved.better]}` : "not reviewed"} · keys: ←/→ move, 1-5 choose, e engine, f format</span>
            <div className="footpath" title="click to select"><b>PDF:</b> <code>{item.source_abs}</code> · page {item.page}{item.layout && <> · layout: {item.layout.layout}</>}</div>
          </footer>
        </>
      )}
    </div>
  );
}
