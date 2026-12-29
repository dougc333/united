import { kindName, percent, plainly, points, SETTINGS } from "./api";

type Range = [number, number, number];
type Group = { n: number; score: Range; kinds: Record<string, number> };
type Gain = { n: number; gain: Range; worse: Record<string, Range> };
type Sides<T> = { tune: T; check: T };
type Part = Record<string, Sides<Gain> & { stays: boolean }>;
type Try = { round: number; name: string; decision: string; why: string; gains: Record<string, Sides<Range>> };
type Round = { run: number; at: string; tries: string[]; expected: Record<string, string>; done: Try[]; scores: Record<string, Record<string, Sides<Group>>> | null; ended: string | null; state: "running" | "done" | "silent" };
export type LargeData = { first: { run: number; parts: Record<string, Part>; keep: string[]; drop: string[]; scores: Record<string, Sides<Group>> } | null; rounds: Round[] };

export const VERSIONS: Record<string, string> = { plain: "Plain BM25", "in use": "The earlier “improved” version", before: "The earlier “improved” version", left: "Only the parts that hold up", kept: "The version kept at the end" };
const FORMS: Record<string, string> = { asked: "Questions as people ask them", keywords: "Keywords, as an agent types them" };
const ALONE = "alone, added to plain", INSIDE = "taken out of the version in use";
const WHAT: Record<string, string> = {
  numbers_decide: "An NPI or phone number in the question decides alone.",
  drop_filler: "Words like “find”, “the” and “provider” are left out.",
  every_word_first: "Looks first for entries with every word of the question. This broke the search: people also write “thanks” or “my husband”, no entry holds such words, so the right one is passed over. The small practice set had no such words.",
  near_spellings: "Rare words also match known words one letter away. Finds some misspelled names, but adds wrong matches elsewhere.",
  everyday_list: "“Heart doctor” also searches for cardiology. A small gain on plain BM25, almost none in the earlier version.",
  drop_phrases: "Leaves out phrases like “who can I call”. Made no difference here.",
};
export const KINDS: Record<string, string> = { "last name and field": "Last name and specialty", "field as printed": "Specialty as printed", "field misspelled": "Specialty misspelled", "ZIP code": "ZIP code", "unknown NPI": "NPI in no directory", phone: "Phone number", name: "Name", NPI: "NPI", "everyday word": "Everyday word" };
export const kind = (k: string) => KINDS[k] ?? kindName(k);
const whole = (v: number) => (100 * v).toFixed(1);
const count = (n: number) => n.toLocaleString("en-US");
const clock = (s: string) => new Date(s).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });

function Score({ g }: { g: Group }) {
  const [v, low, high] = g.score;
  return <div className="score"><b>{percent(v)}</b> <span className="muted">{whole(low)} to {whole(high)}</span>
    <i className="track" title={`${percent(v)}, range ${whole(low)} to ${whole(high)}%, ${count(g.n)} questions`}><i className="range" style={{ left: `${100 * low}%`, width: `${100 * (high - low)}%` }} /><i className="point" style={{ left: `${100 * v}%` }} /></i>
    <span className="muted">{count(g.n)} questions</span></div>;
}

function Scores({ rows }: { rows: [string, Sides<Group>][] }) {
  return <div className="wide"><table className="scores">
    <thead><tr><th>Search</th><th>States used for tuning</th><th>States only for checking</th></tr></thead>
    <tbody>{rows.map(([k, s]) => <tr key={k}><td>{VERSIONS[k] ?? k}</td><td><Score g={s.tune} /></td><td><Score g={s.check} /></td></tr>)}</tbody>
  </table></div>;
}

const Effect = ({ g }: { g: Range }) => <><b className={g[2] < 0 ? "down flat" : ""}>{points(g[0])}</b><br /><span className="muted">{points(g[1])} to {points(g[2])}</span></>;

function ByKind({ rows }: { rows: [string, Sides<Group>][] }) {
  return <details><summary>Scores by kind of question, checking states</summary><div className="wide"><table className="changes">
    <thead><tr><th>Kind of question</th>{rows.map(([k]) => <th key={k}>{VERSIONS[k] ?? k}</th>)}</tr></thead>
    <tbody>{Object.keys(rows[0][1].check.kinds).map((q) => <tr key={q}><td>{kind(q)}</td>{rows.map(([k, s]) => <td key={k} className="num">{percent(s.check.kinds[q])}</td>)}</tr>)}</tbody>
  </table></div></details>;
}

function RoundCard({ r }: { r: Round }) {
  const forms = Object.keys(FORMS), last = Math.max(0, ...r.done.map((t) => t.round));
  return <section className="card">
    <h2>Next round: one change at a time, from the parts that hold up <span className={"tag " + (r.state === "done" ? "kept" : "open")}>{r.state === "done" ? "Finished" : r.state === "running" ? "Running" : "No result yet"}</span></h2>
    {r.state === "done" ? <p>Started from the parts that hold up. Each question was measured in two forms. The best change that helps on both groups of states is kept, then the others are tried again.</p>
      : <p>{r.state === "running" ? `Started at ${clock(r.at)}. The results appear here by themselves when they are written.` : `Started at ${clock(r.at)}, and nothing has been written for three hours. It may have stopped.`}{last > 0 && ` ${last === 1 ? "The first pass is" : `${last} passes are`} finished.`}</p>}
    {r.scores && forms.map((f) => { const rows = Object.entries(r.scores!).filter(([, s]) => s[f]).map(([k, s]) => [k, s[f]] as [string, Sides<Group>]); return rows.length ? <div key={f}><h3>{FORMS[f]}</h3><Scores rows={rows} /><ByKind rows={rows} /></div> : null; })}
    {r.done.length > 0 ? <><h3>What was tried</h3><div className="wide"><table>
      <thead><tr><th>Pass</th><th>Change</th><th>Expected</th>{forms.map((f) => <th key={f} colSpan={2}>{f === "asked" ? "As people ask" : "Keywords"}: tuning, checking</th>)}<th>Result</th></tr></thead>
      <tbody>{r.done.map((t, i) => <tr key={i}><td>{t.round}</td><td>{t.name}</td><td>{r.expected[t.name]}</td>{forms.flatMap((f) => (["tune", "check"] as const).map((s) => <td key={f + s} className="num">{t.gains[f] ? <Effect g={t.gains[f][s]} /> : "–"}</td>))}
        <td><b>{t.decision === "kept" ? "Kept" : t.decision === "passes" ? "Passes, tried again next" : "Dropped"}</b><br /><span className="muted">{t.why}</span></td></tr>)}</tbody>
    </table></div><p className="muted">Changes are in points, with the range below.</p></>
      : <div className="wide"><table className="changes"><thead><tr><th>Will be tried</th><th>Expected</th></tr></thead><tbody>{r.tries.map((t) => <tr key={t}><td>{t}</td><td>{r.expected[t]}</td></tr>)}</tbody></table></div>}
  </section>;
}

export function Large({ d }: { d: LargeData }) {
  const f = d.first;
  if (!f) return <>{d.rounds.map((r) => <RoundCard key={r.run} r={r} />)}</>;
  const rows = ["plain", "in use", "left"].filter((k) => f.scores[k]).map((k) => [k, f.scores[k]] as [string, Sides<Group>]);
  const total = f.scores.plain.tune.n + f.scores.plain.check.n, score = (k: string) => Math.round(100 * f.scores[k].check.score[0]);
  const order = Object.entries(f.parts).sort(([, a], [, b]) => b[INSIDE].check.gain[0] - a[INSIDE].check.gain[0]);
  return <>
    <section className="card">
      <h2>On <a href="#/questions">{count(total)} questions</a>, the earlier “improved” search is worse than plain BM25</h2>
      <p>Plain BM25 finds {score("plain")}%, the earlier improved version {score("in use")}%, and with only the {f.keep.length} parts that hold up it is {score("left")}%. The score is the share of the right providers in the first 10 results, without a model. <a href="#/questions">See the questions</a></p>
      <Scores rows={rows} />
      <p className="muted">The bar goes from 0 to 100%. The shaded part is the range the true score probably lies in, worked out by drawing whole states again and again. Half of the states were never used for tuning. Code wrote the questions, so real people's questions may be harder.</p>
      <ByKind rows={rows} />
    </section>
    <section className="card">
      <h2>Which parts hold up</h2>
      <p>What each part adds, in points, with the range below. A part stays only if it helps above the noise on both groups of states, both alone and in the earlier version, and makes no kind of question clearly worse.</p>
      <div className="wide"><table className="parts">
        <thead><tr><th rowSpan={2}>Part</th><th colSpan={2}>In the earlier version</th><th colSpan={2}>Alone, added to plain BM25</th><th rowSpan={2}>Decision</th></tr><tr><th>Tuning</th><th>Checking</th><th>Tuning</th><th>Checking</th></tr></thead>
        <tbody>{order.map(([k, p]) => <tr key={k}><td><b>{SETTINGS[k] ?? plainly(k)}</b><br /><span className="muted">{WHAT[k]}</span></td>
          {[INSIDE, ALONE].flatMap((h) => (["tune", "check"] as const).map((s) => <td key={h + s} className="num"><Effect g={p[h][s].gain} /></td>))}
          <td><span className={"tag flat " + (f.keep.includes(k) ? "kept" : "dropped")}>{f.keep.includes(k) ? "Keep" : "Drop"}</span></td></tr>)}</tbody>
      </table></div>
      <p className="muted">{count(f.scores.plain.tune.n)} questions in each group for every number.</p>
    </section>
    {d.rounds.map((r) => <RoundCard key={r.run} r={r} />)}
  </>;
}
