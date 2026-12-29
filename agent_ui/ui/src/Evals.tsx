import { useEffect, useState } from "react";
import { get, kindName, percent, plainly } from "./api";

type Score = { n: number; first_10: number };
type Version = { id: number; name: string; scores: Record<string, Score> | null; decision: string; data: string; overall: number | null; n: number };
type Failed = { id: string; type: string; question: string; before: string[]; tricky?: string | null; expected: string; got?: string; outcome?: string; why?: string; share?: number; layer: string };
type Compact = { budget: number; sessions: number; facts_per_session: number; results: { version: string; name: string; summarizer: string; stop: number; facts: number; kept: number; changed: number; lost: number; compactions: number; answers: Record<string, { right: number; hallucination: number }> }[] };
type Data = {
  versions: { metric: string; test_note: string; list: Version[] } | null; test: number | null; misses?: Record<string, Failed[]>;
  agent: { id: string; real?: boolean; name: string; about: string; agent: string; by_type: Record<string, Record<string, number>>; total: Record<string, number>; n: number; failed: Failed[] }[]; compaction: Compact[];
};
export const OUTCOMES: Record<string, string> = { right: "Right", no_page: "Right, but no fitting page", incomplete: "Incomplete", honest_miss: "Says it isn't there, but it is", wrong: "Wrong", invented: "Invented" };
const LAYERS: Record<string, string> = { data: "Directory data", search: "Search", agent: "Agent", compaction: "Compaction" };

export function Share({ v }: { v: number | null | undefined }) {
  if (v == null) return <span className="muted">not recorded</span>;
  return <span className="share"><i><i style={{ width: `${100 * v}%` }} /></i>{percent(v)}</span>;
}

function Failures({ rows, open }: { rows: Failed[]; open: (q: string[]) => void }) {
  const [type, setType] = useState(""), [n, setN] = useState(10);
  const types = [...new Set(rows.map((r) => r.type))], some = rows.filter((r) => !type || r.type === type);
  if (!rows.length) return <p className="muted">None.</p>;
  return <>
    <div className="row"><label>Question type <select value={type} onChange={(e) => { setType(e.target.value); setN(10); }}><option value="">All ({rows.length})</option>{types.map((t) => <option key={t} value={t}>{kindName(t)} ({rows.filter((r) => r.type === t).length})</option>)}</select></label></div>
    <div className="wide"><table className="failures">
      <thead><tr><th>Question</th><th>Expected</th><th>Came back</th><th>Failed in</th><th></th></tr></thead>
      <tbody>{some.slice(0, n).map((r) => (
        <tr key={r.id}>
          <td>{r.before.map((b, i) => <span key={i} className="muted">Before: {b}<br /></span>)}{r.question}{r.tricky && <><br /><span className="muted">{r.tricky}</span></>}</td><td>{r.expected}</td>
          <td>{r.outcome ? <><b>{OUTCOMES[r.outcome] ?? r.outcome}</b><br />{r.got}<br /><span className="muted">{r.why}</span></> : r.type === "no_answer" ? "Other providers, although nobody fits" : r.share ? `${percent(r.share)} of the right providers in the first 10` : "None of the right providers in the first 10"}</td>
          <td>{LAYERS[r.layer] ?? r.layer}</td>
          <td><button className="link" onClick={() => open([...r.before, r.question])}>Open in chat</button></td>
        </tr>))}</tbody>
    </table></div>
    <p className="muted">Failed in “Search”: a right provider never came up in the results. “Agent”: it came up, but the answer is still not right. “Directory data”: the answer depends on data that is still being fixed. Other mistakes in the data can't be told apart.</p>
    {some.length > n && <button className="link" onClick={() => setN(n + 20)}>Show {Math.min(20, some.length - n)} more</button>}
  </>;
}

function CompactionTest({ all }: { all: Compact[] }) {
  const [at, setAt] = useState(0), [who, setWho] = useState("");
  const c = all[at], names = [...new Set(c.results.map((r) => r.summarizer))], s = who || names[0];
  const last = Math.max(...c.results.map((r) => r.stop)), rows = c.results.filter((r) => r.summarizer === s && r.stop === last);
  const habits = Object.keys(rows[0]?.answers ?? {});
  return (
    <section className="card">
      <h2>After the conversation was shortened</h2>
      <p>{rows[0]?.facts} facts from {c.sessions} long sessions: phone numbers, limits, corrections. How many are still in the conversation at the end? <b>Stand-in models only.</b> This tests the code around a model, not a model.</p>
      <div className="row">
        <label>Limit <select value={at} onChange={(e) => setAt(Number(e.target.value))}>{all.map((x, i) => <option key={i} value={i}>{x.budget.toLocaleString("en-US")} tokens</option>)}</select></label>
        <label>The stand-in that writes summaries <select value={s} onChange={(e) => setWho(e.target.value)}>{names.map((n) => <option key={n}>{n}</option>)}</select></label>
      </div>
      <div className="legend"><span><i className="k" />Kept</span><span><i className="c" />Changed</span><span><i className="l" />Lost</span></div>
      <div className="wide"><table>
        <thead><tr><th>Way to shorten</th><th className="bar">Facts</th><th>Kept</th><th>Changed</th><th>Lost</th>{habits.includes("makes it up") && <th>Wrong answers if the agent guesses</th>}</tr></thead>
        <tbody>{rows.map((r) => <tr key={r.version}>
          <td>{r.version}. {r.name}</td>
          <td className="bar"><span className="stack" title={`Kept ${r.kept}, changed ${r.changed}, lost ${r.lost}`}>{r.kept > 0 && <i className="k" style={{ flexGrow: r.kept }} />}{r.changed > 0 && <i className="c" style={{ flexGrow: r.changed }} />}{r.lost > 0 && <i className="l" style={{ flexGrow: r.lost }} />}</span></td>
          <td className="num">{r.kept}</td><td className="num">{r.changed}</td><td className="num">{r.lost}</td>{habits.includes("makes it up") && <td className="num">{percent(r.answers["makes it up"].hallucination)}</td>}
        </tr>)}</tbody>
      </table></div>
    </section>
  );
}

export function Evals({ open }: { open: (q: string[]) => void }) {
  const [d, setD] = useState<Data>(), [bad, setBad] = useState(""), [pick, setPick] = useState(""), [which, setWhich] = useState(0);
  useEffect(() => { get<Data>("/api/evals").then(setD, (e) => setBad(String(e.message ?? e))); }, []);
  if (bad) return <main className="page"><p className="banner bad">{bad}</p></main>;
  if (!d) return <main className="page"><p className="muted">Loading</p></main>;
  const list = (d.versions?.list ?? []).filter((v) => v.scores && v.decision === "kept"), kinds = [...new Set(list.flatMap((v) => Object.keys(v.scores!)))];
  const a = d.agent[which];
  const withMisses = list.filter((v) => d.misses?.[String(v.id)]), chosen = pick || String(withMisses[withMisses.length - 1]?.id ?? "");
  return (
    <main className="page">
      <div className="tiles">
        {d.agent.map((x) => <div className="tile" key={x.id}><b>{x.total.right ?? 0} of {x.n} right</b><span>{x.real ? "" : "Fixed rules: "}{x.name}, {(x.total.wrong ?? 0) + (x.total.invented ?? 0)} answers wrong or invented</span></div>)}
        <div className="tile"><b>{d.test == null ? "Not measured" : percent(d.test)}</b><span>Test questions. {d.test == null ? "They stay closed until the end of a round." : "Only the total is shown."}</span></div>
      </div>

      {a && <section className="card">
        <h2>The whole agent</h2>
        {a.real ? <p><b>Claude Opus answered these practice questions.</b> “Open in chat” asks the stand-in, not Opus.</p> : <p><b>Fixed rules answer, no model.</b> The scores show that the tools and the grader work and where rules stop working, not how good a model is.</p>}
        <div className="row"><label>Questions <select value={which} onChange={(e) => setWhich(Number(e.target.value))}>{d.agent.map((x, i) => <option key={x.id} value={i}>{x.name} ({x.n})</option>)}</select></label><span className="muted">{a.about}</span></div>
        <div className="wide"><table>
          <thead><tr><th>Question type</th><th>Questions</th><th>Right</th>{Object.keys(OUTCOMES).slice(1).map((o) => <th key={o}>{OUTCOMES[o]}</th>)}</tr></thead>
          <tbody>{Object.entries(a.by_type).map(([k, c]) => { const n = Object.values(c).reduce((x, y) => x + y, 0); return (
            <tr key={k}><td>{a.id === "everyday" ? "All" : kindName(k)}</td><td className="num">{n}</td><td><Share v={(c.right ?? 0) / n} /></td>{Object.keys(OUTCOMES).slice(1).map((o) => <td key={o} className={"num" + (c[o] ? "" : " zero")}>{c[o] ?? 0}</td>)}</tr>); })}</tbody>
        </table></div>
        <h3>Failed questions</h3>
        <Failures key={a.id} rows={a.failed} open={open} />
      </section>}

      {d.versions && <section className="card">
        <h2>The search by itself</h2>
        <p>Share of the right providers in the first 10 results. The question is searched as it is written, without an agent or a model. Kept versions only; the others are under Hill climbing.</p>
        <p className="banner">These gains come from a small practice set and are not confirmed.</p>
        <div className="wide"><table>
          <thead><tr><th>Question type</th><th>Questions</th>{list.map((v) => <th key={v.id}>{v.id}. {plainly(v.name)}</th>)}</tr></thead>
          <tbody>
            {kinds.map((k) => <tr key={k}><td>{kindName(k)}</td><td className="num">{list.find((v) => v.scores![k])?.scores![k].n}</td>{list.map((v) => <td key={v.id}><Share v={v.scores![k]?.first_10} /></td>)}</tr>)}
            <tr className="sum"><td>All questions</td><td className="num">{Math.max(...list.map((v) => v.n))}</td>{list.map((v) => <td key={v.id}><Share v={v.overall} /></td>)}</tr>
          </tbody>
        </table></div>
        <h3>Failed questions</h3>
        <div className="row"><label>Version <select value={chosen} onChange={(e) => setPick(e.target.value)}>{withMisses.map((v) => <option key={v.id} value={v.id}>{v.id}. {plainly(v.name)}</option>)}</select></label></div>
        <Failures key={chosen} rows={d.misses?.[chosen] ?? []} open={open} />
      </section>}

      {d.compaction.length > 0 && <CompactionTest all={d.compaction} />}
    </main>
  );
}
