import { useEffect, useRef, useState } from "react";
import { get, number } from "./api";
import { Share } from "./Evals";
import { kind, VERSIONS } from "./Large";

type Right = { mode: string; count: number; who: { npi: string; name: string; specialty: string; place: string }[] };
type Q = { id: string; set: "tune" | "check"; state: string; type: string; text: string; got: Record<string, number>; right: Right };
type Kinds = { total: number; kinds: { kind: string; n: number; scores: Record<string, number>; examples: Q[] }[]; states: Record<string, string[]> };
type List = { total: number; start: number; rows: Q[] };
const NAMES = ["plain", "in use", "left"], SIDES: Record<string, string> = { tune: "Tuning", check: "Checking" }, STEP = 25;
const ASKS: Record<string, string> = {
  NPI: "Whose NPI is this?", phone: "Whose phone number is this?", name: "A name and a place", "name misspelled": "A name with a typing error, and a place", "last name and field": "Only the last name, a specialty and a place",
  facility: "The name of a clinic or company, and a place", "field as printed": "A specialty as the directory prints it, and a place", "field misspelled": "A specialty with a typing error, and a place", "everyday word": "A word like “heart doctor”, and a place",
  "city misspelled": "A specialty, and a city with a typing error", "ZIP code": "A specialty and a ZIP code", "short list": "Everyone of a specialty in a place, 2 to 8 providers", "unknown NPI": "A made-up NPI. Right means that nothing comes back",
};

function Expected({ r }: { r: Right }) {
  if (r.mode === "none") return <>Nothing: this NPI is in no directory</>;
  return <>{r.count > 1 && <span className="muted">{r.mode === "set" ? `All ${r.count}: ` : `Any of ${number(r.count)}: `}</span>}
    {r.who.map((p, i) => <span className="who" key={i}>{p.name || p.npi}<span className="muted">{p.name && p.npi ? `, NPI ${p.npi}` : ""}{p.place && `, ${p.place}`}</span></span>)}
    {r.count > r.who.length && <span className="muted">and {number(r.count - r.who.length)} more</span>}</>;
}

function Got({ v, r }: { v: number; r: Right }) {
  if (v === 1) return <span className="found">✓ {r.mode === "none" ? "Nothing shown" : r.mode === "set" ? "All found" : "Found"}</span>;
  if (v > 0) return <span>{Math.round(v * r.count)} of {r.count} found</span>;
  return <span className="missing">✕ {r.mode === "none" ? "Showed others" : "Not found"}</span>;
}

export function Questions() {
  const [k, setK] = useState<Kinds>(), [d, setD] = useState<List>(), [bad, setBad] = useState("");
  const [f, setF] = useState({ kind: "", side: "", result: "", text: "" }), [start, setStart] = useState(0);
  const list = useRef<HTMLElement>(null);
  const change = (x: Partial<typeof f>) => { setF((o) => ({ ...o, ...x })); setStart(0); };
  const failed = (e: any) => setBad(String(e.message ?? e));
  useEffect(() => { window.scrollTo(0, 0); get<Kinds>("/api/large/kinds").then(setK, failed); }, []);
  useEffect(() => {
    let old = false;
    const t = setTimeout(() => get<List>("/api/large?" + new URLSearchParams({ ...f, start: String(start) })).then((x) => { if (!old) setD(x); }, failed), f.text ? 250 : 0);
    return () => { old = true; clearTimeout(t); };
  }, [f, start]);
  if (bad) return <main className="page"><p className="banner bad">{bad}</p></main>;
  if (!k) return <main className="page"><p className="muted">Loading</p></main>;
  const pick = (kind: string) => { change({ kind, result: "", text: "" }); list.current?.scrollIntoView(); };
  return (
    <main className="page">
      <section className="card">
        <p><a href="#/climbing">Back to Hill climbing</a></p>
        <h2>The {number(k.total)} questions of the large check</h2>
        <p>Practice questions, written by code. It picks a real entry from the directories and asks for it in a sentence like people type, with greetings, “thanks” and small mistakes. Everyday words and typing errors come from Wikipedia. The locked test questions are not here.</p>
        <p>Half are from {k.states.tune.length} states used for tuning ({k.states.tune.join(", ")}), half from {k.states.check.length} states only for checking ({k.states.check.join(", ")}).</p>
        <div className="wide"><table className="kinds">
          <thead><tr><th>Kind of question</th><th>Questions</th>{NAMES.map((n) => <th key={n}>{VERSIONS[n]}</th>)}<th>Examples</th></tr></thead>
          <tbody>{k.kinds.map((x) => <tr key={x.kind}>
            <td><button className="link" onClick={() => pick(x.kind)}>{kind(x.kind)}</button><br /><span className="muted">{ASKS[x.kind]}</span></td><td className="num">{number(x.n)}</td>
            {NAMES.map((n) => <td key={n}><Share v={x.scores[n]} /></td>)}
            <td>{x.examples.map((q) => <span className="who" key={q.id}>“{q.text}”</span>)}</td></tr>)}</tbody>
        </table></div>
        <p className="muted">Scores are the share of the right providers in the first 10 results, tuning and checking states together.</p>
      </section>
      <section className="card" ref={list}>
        <h2>Browse the questions</h2>
        <div className="row">
          <label>Kind <select value={f.kind} onChange={(e) => change({ kind: e.target.value })}><option value="">All</option>{k.kinds.map((x) => <option key={x.kind} value={x.kind}>{kind(x.kind)}</option>)}</select></label>
          <label>States <select value={f.side} onChange={(e) => change({ side: e.target.value })}><option value="">All</option><option value="tune">Used for tuning</option><option value="check">Only for checking</option></select></label>
          <label>Result <select value={f.result} onChange={(e) => change({ result: e.target.value })}><option value="">All</option><option value="broken">Earlier version did worse than plain BM25</option><option value="better">Parts that hold up did better than plain BM25</option><option value="worse">Parts that hold up did worse than plain BM25</option><option value="missed">Parts that hold up still miss it</option></select></label>
          <label>Words <input type="search" value={f.text} onChange={(e) => change({ text: e.target.value })} /></label>
        </div>
        {d && <><p aria-live="polite">{number(d.total)} {d.total === 1 ? "question" : "questions"}{d.total > 0 && `, showing ${number(d.start + 1)} to ${number(d.start + d.rows.length)}`}</p>
          {d.rows.length > 0 && <div className="wide"><table className="browse">
            <thead><tr><th>Question</th><th>Kind</th><th>State</th><th>Right answer</th>{NAMES.map((n) => <th key={n}>{VERSIONS[n]}</th>)}</tr></thead>
            <tbody>{d.rows.map((q) => <tr key={q.id}><td>{q.text}</td><td>{kind(q.type)}</td><td>{q.state}<br /><span className="muted">{SIDES[q.set]}</span></td><td><Expected r={q.right} /></td>{NAMES.map((n) => <td key={n} className="num"><Got v={q.got[n]} r={q.right} /></td>)}</tr>)}</tbody>
          </table></div>}
          <div className="row"><button className="link" disabled={start === 0} onClick={() => setStart(Math.max(0, start - STEP))}>Previous</button><button className="link" disabled={start + STEP >= d.total} onClick={() => setStart(start + STEP)}>Next</button></div></>}
      </section>
    </main>
  );
}
