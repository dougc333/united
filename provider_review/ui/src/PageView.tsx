import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Box, Entry, Mark, Missed, PageData, Cause, Review, TestState, causeName, get, latest, loadPage, n, onSaving, picture, plural, prepare, save } from "./api";

const EMPTY: Review = { verdict: null, note: "", marks: [], missing: 0 };
const LISTS: Record<string, string> = { risk: "Riskiest pages", random: "Random check", doc: "This document", mine: "My answers", test: "Test page" };
const KIND = { npi: "NPI", zip: "ZIP", phone: "phone", pid: "provider ID", name: "name" };
type Selected = { type: "entry" | "missed"; id: string } | null;
const remember = (k: string, v?: string) => { try { if (v !== undefined) localStorage.setItem(k, v); return localStorage.getItem(k); } catch { return null; } };

export function PageView({ doc, page, q }: { doc: number; page: number; q: URLSearchParams }) {
  const list = q.get("list") ?? "doc";
  const [causes, setCauses] = useState<Cause[]>([]);
  useEffect(() => { if (list === "risk") get<Cause[]>("causes").then(setCauses).catch(() => {}); }, [list]);
  const [test, setTest] = useState<TestState>();
  const [items, setItems] = useState<[number, number][]>();
  const [data, setData] = useState<PageData>();
  const [error, setError] = useState("");
  const [review, setReview] = useState<Review>(EMPTY);
  const [undo, setUndo] = useState<Review | null>(null);
  const [selected, setSelected] = useState<Selected>(null);
  const [saving, setSaving] = useState("");
  const [move, setMove] = useState(remember("move-on") !== "no");
  const [zoom, setZoom] = useState(Number(remember("zoom")) || 100);
  const note = useRef<HTMLInputElement>(null);
  const noteTimer = useRef<ReturnType<typeof setTimeout>>();
  const current = useRef<{ doc: number; page: number; review: Review; seen: string }>({ doc, page, review: EMPTY, seen: "" });

  // ---- the list of pages to go through; it keeps its order while you review
  const listQuery = useMemo(() => { const x = new URLSearchParams(q); x.delete("entry"); return x.toString(); }, [q.toString()]);
  const go = useCallback((d: number, p: number, replace = false, query = listQuery) => {
    const to = `#/page/${d}/${p}?${query}`;
    if (replace) window.location.replace(to); else window.location.hash = to;
  }, [listQuery]);
  const starting = Number.isNaN(doc);
  useEffect(() => {
    let live = true;
    setItems(undefined);
    get<{ items: [number, number][]; start: number }>("list?" + listQuery).then(({ items, start }) => {
      if (!live) return;
      if (starting) { if (items[start]) go(...items[start], true); }
      else if (!items.some(([d, p]) => d === doc && p === page)) {
        const at = q.get("list") === "doc" ? items.findIndex(([, p]) => p > page) : 0;
        items = at < 0 ? [...items, [doc, page]] : [...items.slice(0, at), [doc, page], ...items.slice(at)];
      }
      setItems(items);
    }).catch((e) => live && setError(String(e.message ?? e)));
    return () => { live = false; };
  }, [listQuery]);
  const at = items?.findIndex(([d, p]) => d === doc && p === page) ?? -1;
  const step = useCallback((by: number) => { const to = items?.[at + by]; if (to && at >= 0) go(...to); }, [items, at, go]);

  // ---- the page
  useEffect(() => {
    if (starting) return;
    let live = true;
    setData(undefined); setError(""); setSelected(null); setUndo(null); setReview(EMPTY);
    current.current = { doc, page, review: EMPTY, seen: "" };
    loadPage(doc, page).then((d) => {
      if (!live) return;
      const r = { ...EMPTY, ...latest(doc, d) };
      const { verdict, note, marks, missing } = r;
      current.current = { doc, page, review: { verdict, note, marks, missing }, seen: d.seen };
      setReview(current.current.review);
      setData(d);
      const wanted = q.get("entry");
      if (wanted) { const e = d.rows.find((r) => r.key === wanted); if (e) setSelected({ type: "entry", id: e.key }); }
    }).catch((e) => live && setError(String(e.message ?? e)));
    return () => { live = false; };
  }, [doc, page]);
  useEffect(() => { if (data && items && at >= 0) for (const to of [items[at + 1], items[at + 2]]) if (to) prepare(...to); }, [data, items, at]);
  useEffect(() => { onSaving(setSaving); return () => onSaving(() => {}); }, []);

  const inTest = list === "test";
  useEffect(() => {
    if (!inTest) return;
    let live = true;
    const t = setTimeout(() => get<TestState>("test").then((x) => live && setTest(x)).catch(() => {}), saving === "saving" ? 1000 : 100);
    return () => { live = false; clearTimeout(t); };
  }, [inTest, doc, page, saving, review.verdict]);

  // ---- answers: every change is saved by itself
  const change = useCallback((next: Partial<Review>, wait = 0) => {
    const c = current.current;
    c.review = { ...c.review, ...next };
    setReview(c.review);
    clearTimeout(noteTimer.current);
    const send = () => { noteTimer.current = undefined; save(c.doc, c.page, c.review, c.seen); };
    if (wait) noteTimer.current = setTimeout(send, wait); else send();
  }, []);
  const flush = useCallback(() => { if (noteTimer.current) { clearTimeout(noteTimer.current); noteTimer.current = undefined; const c = current.current; save(c.doc, c.page, c.review, c.seen); } }, []);
  useEffect(() => { window.addEventListener("pagehide", flush); return () => { window.removeEventListener("pagehide", flush); flush(); }; }, [doc, page, flush]);

  const correct = useCallback(() => {
    if (!data?.read) return;
    const was = current.current.review;
    if (was.verdict === "correct") return change({ verdict: null });
    const had = was.marks.length + was.missing > 0;
    change({ verdict: "correct", marks: [], missing: 0 });
    if (had) setUndo(was); else if (move) step(1);
  }, [data, change, move, step]);
  const wrong = useCallback(() => { if (data?.read) { setUndo(null); change({ verdict: current.current.review.verdict === "wrong" ? null : "wrong" }); } }, [data, change]);
  const mark = useCallback((e: Entry, field: string, value: string) => {
    const old = current.current.review.marks, has = old.some((m) => m.entry === e.key && m.field === field);
    const marks: Mark[] = has ? old.filter((m) => !(m.entry === e.key && m.field === field)) : [...old, { entry: e.key, field, name: e.name, npi: e.npi, value }];
    setUndo(null);
    change({ marks, ...(has ? {} : { verdict: "wrong" as const }) });
  }, [change]);
  /** One click: on the chosen entry if there is one, otherwise on the page as a whole. */
  const chosen = selected?.type === "entry" ? data?.rows.find((r) => r.key === selected.id) : undefined;
  const flag = (field: string) => {
    if (chosen) return mark(chosen, field, String(chosen[field as keyof Entry] ?? ""));
    const old = current.current.review.marks, has = old.some((m) => m.entry === "page" && m.field === field);
    setUndo(null);
    change(has ? { marks: old.filter((m) => !(m.entry === "page" && m.field === field)) } : { marks: [...old, { entry: "page", field, name: "", npi: "", value: "" }], verdict: "wrong" });
  };
  const missing = (by: number) => { const m = Math.max(0, review.missing + by); setUndo(null); change({ missing: m, ...(by > 0 ? { verdict: "wrong" as const } : {}) }); };

  // ---- keys
  const pick = useCallback((by: number) => {
    if (!data?.rows.length) return;
    setSelected((s) => {
      const i = s?.type === "entry" ? data.rows.findIndex((r) => r.key === s.id) : by > 0 ? -1 : data.rows.length;
      return { type: "entry", id: data.rows[Math.min(data.rows.length - 1, Math.max(0, i + by))].key };
    });
  }, [data]);
  const nextFailing = useCallback(() => {
    if (!data) return;
    const bad = data.rows.filter((r) => r.problems.length);
    if (!bad.length) return;
    setSelected((s) => {
      const i = s?.type === "entry" ? data.rows.findIndex((r) => r.key === s.id) : -1;
      return { type: "entry", id: (bad.find((r) => data.rows.indexOf(r) > i) ?? bad[0]).key };
    });
  }, [data]);
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (t.matches("input:not([type=checkbox]), select, textarea")) { if (e.key === "Escape" || (e.key === "Enter" && t === note.current)) t.blur(); return; }
      const does: Record<string, () => void> = {
        c: correct, w: wrong, f: () => { if (!data?.blind) nextFailing(); }, n: () => note.current?.focus(), ArrowLeft: () => step(-1), ArrowRight: () => step(1), ArrowUp: () => pick(-1), ArrowDown: () => pick(1), Escape: () => setSelected(null),
      };
      const act = does[e.key.length === 1 ? e.key.toLowerCase() : e.key];
      if (act) { e.preventDefault(); if (!e.repeat || e.key.startsWith("Arrow")) act(); }
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [correct, wrong, step, pick, nextFailing]);

  const filter = (k: string, v: string) => {
    const x = new URLSearchParams(listQuery);
    v ? x.set(k, v) : x.delete(k);
    // the page you are on stays only where it can belong to the new list
    window.location.hash = list === "doc" ? `#/page/${doc}/${page}?${x}` : `#/page/next/x?${x}`;
  };
  const show = q.get("show") ?? "todo";
  // a second PDF reader counts the printed NPIs, so "none printed" does not rest on the reader being checked
  const table = data?.doc.layout === "table";
  const noNpi = !!data?.read && !data.rows.some((r) => r.npi) && (table || data.info?.npi === 0);
  const noSpecialty = !!data?.read && !data.rows.some((r) => r.specialty);

  return (
    <div className="review">
      <header className="answer">
        <a className="back" href="#/">Overview</a>
        <div className="verdict" role="group" aria-label="Is this page read correctly?">
          <button className={"yes" + (review.verdict === "correct" ? " on" : "")} aria-pressed={review.verdict === "correct"} onClick={correct} disabled={!data?.read}>Correct <kbd>C</kbd></button>
          <button className={"no" + (review.verdict === "wrong" ? " on" : "")} aria-pressed={review.verdict === "wrong"} onClick={wrong} disabled={!data?.read}>Wrong <kbd>W</kbd></button>
        </div>
        <input ref={note} className="note" placeholder="Note (N)" aria-label="Note" value={review.note} disabled={!data} onChange={(e) => change({ note: e.target.value }, 600)} onBlur={flush} />
        <span className={"saving " + saving} role="status">{saving === "saved" ? "Saved" : saving === "saving" ? "Saving…" : saving === "failed" ? "Not saved, trying again" : ""}</span>
        <div className="steps">
          <button onClick={() => step(-1)} disabled={at <= 0}>Previous <kbd>←</kbd></button>
          <button onClick={() => step(1)} disabled={!items || at < 0 || at >= items.length - 1}>Next <kbd>→</kbd></button>
        </div>
      </header>

      <div className="where">
        <div className="title">
          {data ? <><b title={data.doc.file}>{data.doc.title}</b><span>page {n(page)}</span></> : <b>{starting ? LISTS[list] : "Loading…"}</b>}
        </div>
        <span className="quiet">{LISTS[list]}{inTest && test && test.done < test.all && <b> ({test.done} of {test.all} done)</b>}{list === "random" && `, ${q.get("layout")}`}{items && at >= 0 && <>: {n(at + 1)} of {n(items.length)}</>}</span>
        {(list === "risk" || list === "random") && (
          <label>Show: <select value={show} onChange={(e) => filter("show", e.target.value)}><option value="todo">not reviewed yet</option><option value="all">all</option><option value="wrong">marked wrong</option><option value="correct">marked correct</option><option value="changed">changed since my answer</option></select></label>
        )}
        {list === "risk" && (
          <label>Show pages with: <select value={q.get("cause") ?? ""} onChange={(e) => filter("cause", e.target.value)}><option value="">any problem</option>{causes.map((c) => <option key={c.cause} value={c.cause}>{causeName(c.cause)} ({n(c.pages)})</option>)}</select></label>
        )}
        {list === "doc" && (
          <label>Show: <select value={show} onChange={(e) => filter("show", e.target.value)}><option value="all">all pages read</option><option value="problems">pages with problems</option><option value="todo">not reviewed yet</option><option value="wrong">marked wrong</option></select></label>
        )}
        {list !== "doc" && !inTest && data && !data.blind && <a href={`#/page/${doc}/${page}?list=doc&doc=${doc}&show=all`}>Go through this document</a>}
        {list === "doc" && data && <GoTo key={`${doc}/${page}`} near={data.near} go={(p) => go(doc, p)} items={items} />}
        <label className="right"><input type="checkbox" checked={move} onChange={(e) => { setMove(e.target.checked); remember("move-on", e.target.checked ? "yes" : "no"); }} /> Next page after Correct</label>
      </div>

      {undo && <p className="alert" role="status">Marked correct, so your {plural(undo.marks.length + undo.missing, "mark")} on this page {undo.marks.length + undo.missing === 1 ? "was" : "were"} removed. <button onClick={() => { change(undo); setUndo(null); }}>Undo</button></p>}
      {inTest && test && test.done === test.all && <p className="alert">All {test.all} test pages are done. Thank you. <a href="#/">Back to the overview</a></p>}
      {inTest && test && test.done < test.all && items && at === items.length - 1 && review.verdict && <p className="alert">This was the last page, and {plural(test.all - test.done, "page has", "pages have")} no answer yet. <a href="#/page/next/test?list=test">Go to {test.all - test.done === 1 ? "it" : "them"}</a></p>}
      {data && !data.read && <p className="alert">The code has not read this page, or is reading it again now. There is nothing to answer yet. Go on with Next.</p>}
      {data?.old && !review.verdict && (
        <p className="alert">The code read this page again after your answer on {data.old.at?.slice(0, 10)}. Please answer again. Your earlier answer is kept: <b>{data.old.verdict ?? "no answer"}</b>
          {data.old.marks.map((m, i) => <span key={i}>, {m.field.replace(/_/g, " ")}{m.entry !== "page" && ` of ${m.name || "an entry without a name"} (${m.value || "empty"})`}</span>)}
          {data.old.missing > 0 && `, ${plural(data.old.missing, "entry", "entries")} missing`}{data.old.note && `, note: ${data.old.note}`}</p>
      )}
      {error && <p className="alert">{error}</p>}
      {items && !items.length && starting && <div className="empty"><p>No pages in this list{show === "todo" ? " are left to review" : ""}.</p><a className="go" href="#/">Back to the overview</a></div>}

      {!starting && (
        <div className="panes">
          <Pdf doc={doc} page={page} data={data} selected={selected} select={setSelected} zoom={zoom} setZoom={(z) => { setZoom(z); remember("zoom", String(z)); }} />
          <section className="right-side">
          <Flags chosen={chosen} clear={() => setSelected(null)} marks={review.marks} missing={review.missing} flag={flag} addMissing={missing} disabled={!data?.read} />
          <section className="entries" key={`${doc}/${page}`} aria-label="What was read">
            {data && <Facts data={data} selected={selected} select={setSelected} nextFailing={nextFailing} />}
            {data?.before && <p className="flow">The page starts with the end of {data.before.entry ? <b>{data.before.entry.name}</b> : "an entry"} from page {n(page - 1)}{data.before.entry ? "." : ", which is not read yet."}</p>}
            {data?.rows.map((r) => (
              <Item key={r.key} r={r} on={selected?.type === "entry" && selected.id === r.key} marks={review.marks} mark={mark} select={setSelected} blind={data.blind} noNpi={noNpi} noSpecialty={noSpecialty} sample={data.doc.status === "sample"} />
            ))}
            {data?.flows_on && <p className="flow">The last entry goes on at the top of page {n(page + 1)}.</p>}
          </section>
          </section>
        </div>
      )}
    </div>
  );
}

const FLAGS = [["name", "Name"], ["npi", "NPI"], ["address", "Address"], ["city", "City"], ["state", "State"], ["zip", "ZIP"], ["phone", "Phone"]];

/** What is wrong, in one click. Always in view above the entries. */
function Flags({ chosen, clear, marks, missing, flag, addMissing, disabled }: { chosen?: Entry; clear: () => void; marks: Mark[]; missing: number; flag: (f: string) => void; addMissing: (by: number) => void; disabled: boolean }) {
  const where = chosen ? chosen.key : "page";
  const on = (f: string) => marks.some((m) => m.entry === where && m.field === f);
  return (
    <div className="flags">
      <p>{chosen ? <>What is wrong with entry <b>{chosen.n}, {chosen.name || "no name"}</b>? <button className="link" onClick={clear}>Whole page</button></> : <><b>What is wrong on this page?</b> <span className="quiet">Click an entry first to mark just that one.</span></>}</p>
      <div>
        {FLAGS.map(([f, name]) => <button key={f} disabled={disabled} className={on(f) ? "on" : ""} aria-pressed={on(f)} onClick={() => flag(f)}>{name}</button>)}
        <button disabled={disabled} className={missing ? "on" : ""} onClick={() => addMissing(1)}>Missed provider{missing > 0 && `: ${missing}`}</button>
        {missing > 0 && <button aria-label="One missed provider less" onClick={() => addMissing(-1)}>−</button>}
      </div>
    </div>
  );
}

function GoTo({ near, go, items }: { near: PageData["near"]; go: (p: number) => void; items?: [number, number][] }) {
  const [v, set] = useState("");
  const [no, setNo] = useState("");
  return (
    <form onSubmit={(e) => {
      e.preventDefault();
      const p = parseInt(v, 10);
      if (!p) return;
      const pages = (items ?? []).map((i) => i[1]);
      if (!pages.length || pages.includes(p)) return go(p);
      const best = pages.reduce((a, b) => (Math.abs(b - p) < Math.abs(a - p) ? b : a));
      setNo(`Page ${p} is not in this list. Nearest: ${best}`); set(String(best));
    }}>
      <input className="goto" inputMode="numeric" placeholder="Go to page" aria-label="Go to page" value={v} onChange={(e) => { set(e.target.value); setNo(""); }} />
      {no && <span className="quiet"> {no}</span>}
      {!no && near.previous === null && near.next === null && <span className="quiet"> only page read</span>}
    </form>
  );
}

const state = (r: Entry, blind = false) => blind ? "plain" : (r.problems.length ? "fails" : r.odd.length ? "odd" : "passes");

function Pdf({ doc, page, data, selected, select, zoom, setZoom }: { doc: number; page: number; data?: PageData; selected: Selected; select: (s: Selected) => void; zoom: number; setZoom: (z: number) => void }) {
  const pane = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState("");
  const [failed, setFailed] = useState(false);
  const key = `${doc}/${page}`;
  useEffect(() => { setFailed(false); pane.current?.scrollTo(0, 0); }, [key]);
  useEffect(() => {
    if (!selected || !pane.current) return;
    const on = [...pane.current.querySelectorAll(".box.on")], view = pane.current.getBoundingClientRect();
    if (on.some((b) => { const r = b.getBoundingClientRect(); return r.bottom > view.top && r.top < view.bottom; })) return;
    on[0]?.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "smooth" });
  }, [selected, data]);
  const place = (b: number[]) => ({ left: `${(b[0] / data!.w) * 100}%`, top: `${(b[1] / data!.h) * 100}%`, width: `${((b[2] - b[0]) / data!.w) * 100}%`, height: `${((b[3] - b[1]) / data!.h) * 100}%` });
  const all = data ? [...(data.before?.boxes ?? []), ...data.rows.flatMap((r) => r.boxes)].map((b) => b.box) : [];
  /** The number sits above its own box, or on its left edge where the entry above is too close. */
  const tight = (b: number[]) => all.some((o) => o !== b && o[0] < b[0] + 30 && o[2] > b[0] && o[3] <= b[1] + 3 && ((b[1] - o[3]) * 9 * zoom) / data!.w < 14) ? "tight" : "";
  return (
    <section className="pdf" aria-label="PDF page">
      <div className="legend">
        {data?.blind ? <span className="k plain">one entry</span> : <><span className="k passes">passes the checks</span><span className="k fails">fails a check</span><span className="k odd">looks strange</span><span className="k lost">not captured</span></>}<span className="k before">from the page before</span>
        <span className="right">
          <button aria-label="Smaller" disabled={zoom <= 60} onClick={() => setZoom(Math.max(60, zoom - 20))}>−</button> {zoom}% <button aria-label="Larger" disabled={zoom >= 260} onClick={() => setZoom(Math.min(260, zoom + 20))}>+</button>
        </span>
      </div>
      <div className="paper" ref={pane}>
        <div className="sheet" style={{ width: `${zoom}%`, aspectRatio: data ? `${data.w} / ${data.h}` : "612 / 792" }}>
          <img key={key} src={picture(doc, page)} alt={`Page ${page} of the PDF`} onLoad={() => setReady(key)} onError={() => setFailed(true)} />
          {failed && <p className="alert">The page picture could not be made.</p>}
          {data && ready === key && (
            <>
              {data.before?.boxes.map((b, i) => <span key={i} className="box before" style={place(b.box)} title="End of an entry from the page before"><i className={tight(b.box)}>{b.box[2] - b.box[0] > 90 ? `from page ${data.before!.entry?.page ?? page - 1}` : "before"}</i></span>)}
              {data.rows.map((r) => r.boxes.map((b: Box, i) => (
                <button key={r.key + i} tabIndex={-1} className={`box ${state(r, data.blind)}${selected?.type === "entry" && selected.id === r.key ? " on" : ""}`} style={place(b.box)} title={r.name || "no name"}
                  onClick={() => select({ type: "entry", id: r.key })}><i className={tight(b.box)}>{r.n}{i > 0 && " continued"}</i></button>
              )))}
              {data.missed.map((m) => m.boxes.map((b, i) => (
                <button key={m.kind + m.value + i} tabIndex={-1} className={`box lost${selected?.type === "missed" && selected.id === m.kind + m.value ? " on" : ""}`} style={place([b[0] - 2, b[1] - 1, b[2] + 2, b[3] + 1])}
                  title={`${KIND[m.kind]} ${m.value} was not captured`} onClick={() => select({ type: "missed", id: m.kind + m.value })} />
              )))}
            </>
          )}
        </div>
      </div>
    </section>
  );
}

/** Which reading of the PDF the page shows. */
const VERSION = ({ version: v }: PageData) => {
  const when = new Date(v.at * 1000).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  return v.final ? `Final data (${v.run}), read ${when}.` : `Earlier data (${v.run}), read ${when}. ${v.why === "test" ? "Test pages stay as you checked them." : !v.why ? "This document was read only once." : "Kept because you answered this page on it; the final data reads it differently."}`;
};

function Facts({ data, selected, select, nextFailing }: { data: PageData; selected: Selected; select: (s: Selected) => void; nextFailing: () => void }) {
  const bad = data.rows.filter((r) => r.problems.length), fails = bad.length;
  const at = selected?.type === "entry" ? bad.findIndex((r) => r.key === selected.id) : -1;
  const npis = data.read && data.rows.length > 0 && !data.rows.some((r) => r.npi);
  const left = [npis && data.doc.layout === "table" ? "The code does not look for NPIs in tables." : npis && data.info?.npi === 0 ? "No NPIs are printed on this page." : "",
    data.read && data.rows.length > 0 && !data.rows.some((r) => r.specialty) ? `No specialty heading was found for these entries${data.doc.status === "sample" ? "; it may be on an earlier page that is not read yet" : ""}.` : ""].filter(Boolean).join(" ");
  const groups = (["name", "npi", "pid", "zip", "phone"] as const).map((k) => [k, data.missed.filter((m) => m.kind === k)] as [Missed["kind"], Missed[]]).filter(([, m]) => m.length);
  return (
    <div className="facts">
      <p>
        <b>{plural(data.rows.length, "entry", "entries")}</b>{data.blind ? " read" : data.rows.length > 0 && (fails ? <>, <button className="jump" onClick={nextFailing}>
          {at >= 0 ? `failing entry ${at + 1} of ${fails}${fails > 1 ? ", show the next" : ""}` : `${n(fails)} failing a check, show ${fails > 1 ? "them" : "it"}`} <kbd>F</kbd></button></> : ", all pass the checks")}
        {!data.read && ". This page is waiting for the code."}
        {data.read && data.kind === "index" && ". This is an index page, so nothing is read from it."}
        {data.read && data.kind === "other" && !data.rows.length && ". The reader did not recognize a provider list here."}
      </p>
      {left && <p className="quiet small">{left}</p>}
      {data.read && <p className="quiet small">{VERSION(data)}</p>}
      {data.lost.length > 0 && <p className="lost-list"><b>Read, but not part of any entry:</b> {data.lost.join(" / ")}</p>}
      {groups.map(([k, ms]) => (
        <div key={k} className="lost-list">
          <b>{n(ms.reduce((a, m) => a + m.times, 0))} printed {KIND[k]}{ms.length === 1 ? "" : "s"} not captured:</b>{" "}
          {ms.map((m) => (
            <button key={m.value} className={selected?.type === "missed" && selected.id === k + m.value ? "on" : ""} onClick={() => select({ type: "missed", id: k + m.value })}>
              {m.value}{m.times > 1 && ` ×${m.times}`}{!m.boxes.length && " (place not found)"}
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

const MAIN: [keyof Entry, string][] = [["npi", "NPI"], ["specialty", "Specialty"], ["address", "Address"], ["city", "City"], ["state", "State"], ["zip", "ZIP"], ["phone", "Phone"]];
const MORE: [keyof Entry, string][] = [["group", "Group"], ["provider_id", "Provider ID"], ["license", "License"], ["section", "Section"], ["county", "County"], ["accepting", "Accepting"], ["codes", "Codes"], ["notes", "Note numbers"]];
/** The checks in plain words, and the field each one is about. */
const WHY: Record<string, [string, string]> = {
  "no name": ["No name was read.", "name"],
  "no address": ["No street address was read.", "address"],
  "no zip": ["No ZIP was read.", "zip"],
  "no phone": ["No phone was read, and the page has a phone number that was not captured.", "phone"],
  "no npi": ["No NPI was read, and the page has an NPI that was not captured.", "npi"],
  "npi fails its check digit": ["This NPI can't be right: its last digit does not fit the others. It may be printed that way.", "npi"],
  "two providers in one row": ["Two providers may be mixed together in this entry.", ""],
  "text in no field": ["This text was read, but the code did not know which field it belongs to:", "unplaced"],
  "more than a name in the name": ["There is more than a name in the name.", "name"],
  "a label inside the name": ["The name contains a label that belongs to another field.", "name"],
  "a label inside the group": ["The group contains a label that belongs to another field.", "group"],
  "a label inside the address": ["The address contains a label that belongs to another field.", "address"],
  "a person or symbol inside the section heading": ["The section contains a person or a symbol, so names may have been read as part of the heading.", "section"],
  "odd provider ID or phone": ["The provider ID or the phone number has an unusual form.", ""],
  "odd web address": ["The web address looks broken.", "web"],
  "odd email address": ["The email address looks broken.", "email"],
  "name differs from other rows with this npi": ["The same NPI has a different name elsewhere.", "name"],
};
const words = (k: string) => { const t = k.replace(/_/g, " "); return k === "unplaced" ? "Text in no field" : t[0].toUpperCase() + t.slice(1); };

const Item = memo(function Item({ r, on, marks, mark, select, blind, noNpi, noSpecialty, sample }: { r: Entry; blind: boolean; noNpi: boolean; noSpecialty: boolean; sample: boolean; on: boolean; marks: Mark[]; mark: (e: Entry, field: string, value: string) => void; select: (s: Selected) => void }) {
  const el = useRef<HTMLElement>(null);
  useEffect(() => { if (on) el.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [on]);
  const bad = new Set(marks.filter((m) => m.entry === r.key).map((m) => m.field));
  const about = new Set(r.problems.map((p) => WHY[p]?.[1]));
  const field = (key: string, name: string, value: string) => (
    <div className={"field" + (bad.has(key) ? " marked" : "") + (about.has(key) ? " cause" : "")} key={key}>
      <dt>{name}</dt>
      <dd>{value || <span className="quiet">{key === "specialty" ? (sample ? "no heading above it on the pages read" : "no heading above it") : "empty"}</span>}</dd>
      <button aria-pressed={bad.has(key)} aria-label={`${name} is wrong`} onClick={(e) => { e.stopPropagation(); mark(r, key, value); }}>{bad.has(key) ? "Wrong ✕" : "Wrong?"}</button>
    </div>
  );
  return (
    <article ref={el} className={`item ${state(r, blind)}${on ? " on" : ""}`} onClick={() => select({ type: "entry", id: r.key })}>
      <h3><i>{r.n}</i>{r.name || <span className="quiet">no name</span>}
        <button className={"flag" + (bad.has("name") ? " marked" : "")} aria-pressed={bad.has("name")} aria-label="Name is wrong" onClick={(e) => { e.stopPropagation(); mark(r, "name", r.name); }}>{bad.has("name") ? "Wrong ✕" : "Wrong?"}</button>
      </h3>
      {r.problems.map((p) => <p key={p} className="why bad"><b>Fails a check.</b> {WHY[p]?.[0] ?? p}{p === "text in no field" && ` ${r.fields.unplaced || "a very long name"}`}</p>)}
      {r.odd.map((p) => <p key={p} className="why strange">Looks strange: {p}</p>)}
      {r.more && <p className="why quiet">Further address of the same provider</p>}
      <dl>
        {MAIN.filter(([k]) => !(k === "npi" && noNpi) && !(k === "specialty" && noSpecialty)).map(([k, name]) => field(k, name, String(r[k])))}
        {MORE.filter(([k]) => r[k]).map(([k, name]) => field(k, name, String(r[k])))}
        {r.meanings.length > 0 && field("meanings", "Footnotes", r.meanings.map(([c, m, where]) => `${c}: ${where === "none" ? "no meaning printed" : m}${where === "facing" ? " (printed on the facing page)" : ""}`).join("\n"))}
        {Object.entries(r.fields).filter(([, v]) => v).map(([k, v]) => field(k, words(k), v))}
      </dl>
    </article>
  );
}, (a, b) => a.r === b.r && a.on === b.on && a.mark === b.mark && a.blind === b.blind && a.noNpi === b.noNpi && a.noSpecialty === b.noSpecialty && a.sample === b.sample && (a.marks === b.marks || (!a.marks.some((m) => m.entry === a.r.key) && !b.marks.some((m) => m.entry === b.r.key))));
