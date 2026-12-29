import { useEffect, useMemo, useState } from "react";
import { Cause, Doc, RandomCheck, Summary, causeName, get, n, pct, plural } from "./api";

const READ = { all: "All pages", sample: "Sample", waiting: "Waiting for the code", none: "No list to read" };
/** Problem pages in the whole document, worked out from the pages read so far. */
const likely = (d: Doc) => (d.pages ? (d.risky / d.pages) * d.total : -1);

type Column = { key: string; name: string; value: (d: Doc) => string | number; num?: boolean };
const COLUMNS: Column[] = [
  { key: "title", name: "Document", value: (d) => d.title.toLowerCase() },
  { key: "state", name: "State", value: (d) => d.state },
  { key: "layout", name: "Layout", value: (d) => d.layout },
  { key: "pages", name: "Pages read", value: (d) => d.pages, num: true },
  { key: "rows", name: "Entries", value: (d) => d.rows, num: true },
  { key: "likely", name: "Pages with problems", value: likely, num: true },
  { key: "miss_npi", name: "Missed NPIs", value: (d) => d.miss_npi, num: true },
  { key: "bad", name: "Entries failing", value: (d) => d.bad, num: true },
  { key: "reviewed", name: "You reviewed", value: (d) => d.reviewed, num: true },
];

export function Overview() {
  const [s, setS] = useState<Summary>();
  const [docs, setDocs] = useState<Doc[]>([]);
  const [error, setError] = useState("");
  const [causes, setCauses] = useState<Cause[]>([]);
  useEffect(() => {
    let live = true;
    const load = () => Promise.all([get<Summary>("summary"), get<Doc[]>("docs")])
      .then(([a, b]) => { if (live) { setS(a); setDocs(b); setError(""); } })
      .catch(() => live && setError("The review server does not answer. Start it again, and this page picks up by itself."));
    load();
    get<Cause[]>("causes").then((c) => live && setCauses(c)).catch(() => {});
    const t = setInterval(load, 15000);
    return () => { live = false; clearInterval(t); };
  }, []);
  if (!s) return <p className="quiet pad">{error || "Loading…"}</p>;
  return (
    <>
      {error && <p className="alert">{error}</p>}
      <section className="progress">
        <p>
          <b>{n(s.pages)}</b> of {n(s.total_pages)} pages are read, with <b>{n(s.rows)}</b> entries. {plural(s.status.all ?? 0, "document")} fully read, {n(s.status.sample ?? 0)} as a
          sample of 10 pages, {n((s.status.none ?? 0) + (s.status.waiting ?? 0))} not read.
        </p>
        <div className="bar"><i style={{ width: `${Math.max(0.3, (s.pages / s.total_pages) * 100)}%` }} /></div>
        <p className="quiet">These are the final results, with what the footnotes mean. You have reviewed {plural(s.reviewed, "page")} and marked {n(s.wrong)} wrong.</p>
        {s.changed > 0 && <p className="quiet">{plural(s.changed, "more answer")} {s.changed === 1 ? "is" : "are"} kept but not counted, because the pages were read again with newer code. <a href="#/page/next/mine?list=mine&show=changed">See them</a></p>}
      </section>
      {s.test.all > 0 && (
        <section className="test">
          <div>
            <h2>Test pages: first {s.test.all}</h2>
            <p>{s.test.done === s.test.all ? `All ${s.test.all} are done, ${n(s.test.wrong)} marked wrong. Thank you.`
              : "Random pages that show how good the reader really is. Compare each one with the PDF. A provider is right only if name, NPI, address, city, state, ZIP and phone all match. The site gives no hints here, so that the result is fair."}</p>
            <div className="bar"><i style={{ width: `${(s.test.done / s.test.all) * 100}%` }} /></div>
            <p className="quiet">{Object.entries(s.test.layouts).map(([k, v]) => `${k}: ${v.done} of ${v.all}`).join(", ")}</p>
          </div>
          <div className="count"><b>{s.test.done} of {s.test.all}</b><a className="go" href="#/page/next/test?list=test">{s.test.done === 0 ? "Start" : s.test.done < s.test.all ? "Continue" : "Look again"}</a></div>
        </section>
      )}
      <div className="two">
        <section>
          <h2>Riskiest pages</h2>
          <p>
            The automatic checks point at <b>{plural(s.risky, "page")}</b>: {plural(s.miss_npi, "missed NPI")} and {plural(s.bad, "entry", "entries")} that fail a check. The three worst pages
            of each document come first.
          </p>
          <a className="go" href="#/page/next/risk?list=risk">Review the riskiest pages</a>
          <div className="links">
            <span>Show only pages with:</span>
            {causes.map((c) => <a key={c.cause} href={`#/page/next/risk?list=risk&cause=${encodeURIComponent(c.cause)}`}>{causeName(c.cause)} ({n(c.pages)})</a>)}
          </div>
        </section>
        <section>
          <h2>Random check</h2>
          <p>Random pages from each layout, good and bad alike. Your answers here show how often the reader is really wrong.</p>
          <RandomTable rows={s.random} />
        </section>
      </div>
      <Documents docs={docs} />
    </>
  );
}

function RandomTable({ rows }: { rows: RandomCheck[] }) {
  return (
    <table className="random">
      <thead><tr><th>Layout</th><th className="num">Reviewed</th><th>Wrong pages</th><th /></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.layout}>
            <td>{r.layout}<small>{n(r.all_pages)} pages</small></td>
            <td className="num">{r.reviewed} of {r.ready + r.waiting}{r.ready > r.reviewed && <small className="ready">{r.ready - r.reviewed} ready for you</small>}{r.waiting > 0 && <small>{r.waiting} waiting for the code</small>}</td>
            <td>
              {r.reviewed ? (
                <>{r.wrong} ({pct(r.wrong / r.reviewed)})
                  <small>likely {pct(r.range[0])} to {pct(r.range[1])} of all; {n(r.wrong_entries)} of {plural(r.entries, "entry", "entries")} wrong</small></>
              ) : <span className="quiet">no answers yet</span>}
            </td>
            <td>{r.ready > r.reviewed ? <a href={`#/page/next/random?list=random&layout=${encodeURIComponent(r.layout)}`}>{r.reviewed ? "Continue" : "Start"}</a>
              : r.ready ? <a href={`#/page/next/random?list=random&show=all&layout=${encodeURIComponent(r.layout)}`}>Look again</a> : <span className="quiet">nothing ready yet</span>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Documents({ docs }: { docs: Doc[] }) {
  const [sort, setSort] = useState({ key: "likely", down: true });
  const [show, setShow] = useState("read");
  const [state, setState] = useState("");
  const [text, setText] = useState("");
  const states = useMemo(() => [...new Set(docs.map((d) => d.state).filter(Boolean))].sort(), [docs]);
  const rows = useMemo(() => {
    const col = COLUMNS.find((c) => c.key === sort.key)!;
    const words = text.toLowerCase().split(/\s+/).filter(Boolean);
    return docs
      .filter((d) => (!state || d.state === state) && words.every((w) => `${d.title} ${d.file}`.toLowerCase().includes(w)))
      .filter((d) => show === "every" || (show === "unread" ? !d.pages : d.pages > 0) && (show !== "problems" || d.risky > 0) && (show !== "npi" || d.miss_npi > 0) && (show !== "full" || d.status === "all") && (show !== "todo" || !d.reviewed) && (show !== "extra" || d.source === "extra"))
      .sort((a, b) => {
        const x = col.value(a), y = col.value(b);
        return (x < y ? -1 : x > y ? 1 : 0) * (sort.down ? -1 : 1) || b.risky - a.risky || a.id - b.id;
      });
  }, [docs, sort, show, state, text]);
  return (
    <section>
      <div className="filters">
        <h2>Documents</h2>
        <label>Show: <select value={show} onChange={(e) => setShow(e.target.value)}>
          <option value="read">all that are read</option><option value="problems">with problems</option><option value="npi">with missed NPIs</option><option value="full">fully read</option>
          <option value="todo">not reviewed by you</option><option value="extra">found outside the 300 directories</option><option value="unread">not read</option><option value="every">every document</option>
        </select></label>
        <label>State: <select value={state} onChange={(e) => setState(e.target.value)}><option value="">all</option>{states.map((x) => <option key={x}>{x}</option>)}</select></label>
        <input type="search" placeholder="Find a document" aria-label="Find a document" value={text} onChange={(e) => setText(e.target.value)} />
        <span className="quiet">{plural(rows.length, "document")}</span>
      </div>
      <table className="docs">
        <thead>
          <tr>{COLUMNS.map((c) => (
            <th key={c.key} className={c.num ? "num" : ""} aria-sort={sort.key === c.key ? (sort.down ? "descending" : "ascending") : undefined}>
              <button onClick={() => setSort({ key: c.key, down: sort.key === c.key ? !sort.down : !!c.num })}>{c.name}{sort.key === c.key ? (sort.down ? " ▼" : " ▲") : ""}</button>
            </th>))}
          </tr>
        </thead>
        <tbody>
          {rows.map((d) => (
            <tr key={d.id}>
              <td>{d.pages ? <a href={`#/page/next/doc?list=doc&doc=${d.id}&show=${d.risky ? "problems" : "all"}`} title={d.file}>{d.title}</a> : <span title={d.file}>{d.title}</span>}</td>
              <td>{d.state}</td>
              <td>{d.layout}</td>
              <td className="num">{d.pages ? <>{n(d.pages)} of {n(d.total)}</> : READ[d.status]}</td>
              <td className="num">{d.pages ? n(d.rows) : ""}</td>
              <td className="num">{d.pages ? <>{n(d.risky)} <small className="in">{d.risky ? pct(d.risky / d.pages) : ""}</small></> : ""}</td>
              <td className={"num" + (d.miss_npi ? " bad" : "")}>{!d.pages ? "" : d.npi ? n(d.miss_npi) : <span className="quiet">none printed</span>}</td>
              <td className={"num" + (d.bad ? " bad" : "")}>{d.pages ? n(d.bad) : ""}</td>
              <td className="num">{d.reviewed ? <>{n(d.reviewed)}{d.wrong > 0 && <span className="bad">, {n(d.wrong)} wrong</span>}</> : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="quiet">Worst first: the order counts how many problem pages the whole document probably has, so a large document read as a sample can stand above a small one.</p>
    </section>
  );
}
