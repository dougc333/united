import { useEffect, useState } from "react";
import { get, kindName, percent, plainly, points, post } from "./api";
import { Share } from "./Evals";
import { Large, type LargeData } from "./Large";

type Q = { id: string; type: string; question: string };
type Version = { id: number; date: string; name: string; change: string; expected_gain: string | number | null; scores: Record<string, { n: number; first_10: number }> | null; overall: number | null; n: number; broke: Q[] | null; gained: Q[] | null; decision: string; why: string; parent?: number | null; difference?: number | null; interval?: [number, number] | null };
type Run = { run: number; name: string; parent: number | null; difference: number | null; interval: [number, number] | null; decision: string; why: string; total: number; n: number; outcomes: Record<string, number>; sets: string[]; guardrails_broken: string[] | null; graded_again: boolean; right_at_first: number };
type Gamed = { questions: number; agents: Record<string, { score_alone: string; guardrails: string; difference: number; guardrails_broken: string[] }> };
type Data = { metric?: string; test_total?: number | null; versions: Version[]; large?: LargeData | null; agent_runs?: Run[]; gamed?: Gamed | null };
type Job = { state: "idle" | "running" | "done" | "failed"; version?: string; error?: string; seconds?: number; scores?: Record<string, { n: number; first_10: number }>; data?: string };
const SEARCHES = [["plain", "Plain BM25"], ["better", "Better search"], ["everyday", "Better search with the fixed list of everyday words"]];
const DECISIONS: Record<string, string> = { kept: "Kept", dropped: "Dropped", open: "Not decided", baseline: "Baseline", measured: "Only measured", failed: "Run failed", refused: "Refused" };
const SETS: Record<string, string> = { hard: "harder", everyday: "everyday", more: "distance and company" };
const change = (v: { difference?: number | null; interval?: [number, number] | null }) => v.difference == null ? "–" : `${points(v.difference)} points${v.interval ? ` (${points(v.interval[0])} to ${points(v.interval[1])})` : ""}`;
const AGENTS: Record<string, string> = { refuses: "Always says it isn't there", guesses: "Guesses", "no pages": "Names no pages", "fake pages": "Makes up pages", talks: "Talks around it", "made up": "Makes up facts" };

function Chart({ list }: { list: Version[] }) {
  const [at, setAt] = useState<number>();
  const W = 860, H = 270, L = 46, R = 90, T = 26, B = 46;
  const x = (i: number) => L + 30 + (i * (W - L - R - 30)) / Math.max(1, list.length - 1), y = (v: number) => H - B - v * (H - T - B);
  const dots = list.map((v, i) => ({ v, i })).filter((p) => p.v.overall != null && p.v.decision === "kept");      // the line is the path that was kept
  const tip = at == null ? undefined : list[at];
  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={"Practice score for each version: " + list.map((v) => `${v.name} ${v.overall == null ? "not recorded" : percent(v.overall)}`).join(", ")}>
        {[0, 0.25, 0.5, 0.75, 1].map((g) => <g key={g}><line className="grid" x1={L} x2={W - R + 40} y1={y(g)} y2={y(g)} /><text x={L - 8} y={y(g) + 4} textAnchor="end">{100 * g}%</text></g>)}
        <polyline className="line" points={dots.map((p) => `${x(p.i)},${y(p.v.overall!)}`).join(" ")} />
        {list.map((v, i) => (
          <g key={v.id} tabIndex={0} onMouseEnter={() => setAt(i)} onMouseLeave={() => setAt(undefined)} onFocus={() => setAt(i)} onBlur={() => setAt(undefined)}>
            <rect x={x(i) - Math.min(100, (W - L - R) / Math.max(1, list.length)) / 2} y={T} width={Math.min(100, (W - L - R) / Math.max(1, list.length))} height={H - T - 8} fill="transparent" />
            {v.overall != null ? <>
              <circle className={"dot " + v.decision} cx={x(i)} cy={y(v.overall)} r={5.5} />
              <text className="value" x={x(i)} y={y(v.overall) - 13} textAnchor="middle">{percent(v.overall)}</text>
            </> : <text x={x(i)} y={y(0.06)} textAnchor="middle">{v.scores ? "not recorded" : "no search score"}</text>}
            <text x={x(i)} y={H - B + 20} textAnchor="middle">{list.length > 8 ? v.id : `Version ${v.id}`}</text>
            <text x={x(i)} y={H - B + 37} textAnchor="middle">{DECISIONS[v.decision] ?? v.decision}</text>
          </g>))}
      </svg>
      <p className="tip" aria-live="polite">{tip ? <><b>{plainly(tip.name)}</b>{tip.parent == null && `: ${tip.change}`}</> : "Point at a version to see what changed."}</p>
    </div>
  );
}

function List({ rows, open }: { rows: Q[]; open: (q: string[]) => void }) {
  return <ul className="questions">{rows.map((q) => <li key={q.id}>{q.question} <span className="muted">{kindName(q.type)}</span> <button className="link" onClick={() => open([q.question])}>Open in chat</button></li>)}</ul>;
}

export function Climbing({ open }: { open: (q: string[]) => void }) {
  const [d, setD] = useState<Data>(), [bad, setBad] = useState(""), [job, setJob] = useState<Job>({ state: "idle" }), [which, setWhich] = useState("better");
  useEffect(() => { get<Data>("/api/climbing").then(setD, (e) => setBad(String(e.message ?? e))); get<Job>("/api/measure").then(setJob, () => {}); }, []);
  useEffect(() => {
    if (job.state !== "running") return;
    const t = setInterval(() => get<Job>("/api/measure").then(setJob, () => {}), 1500);
    return () => clearInterval(t);
  }, [job.state]);
  const running = !!d?.large?.rounds.some((r) => r.state === "running");
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => get<Data>("/api/climbing").then(setD, () => {}), 30_000);
    return () => clearInterval(t);
  }, [running]);
  if (bad) return <main className="page"><p className="banner bad">{bad}</p></main>;
  if (!d) return <main className="page"><p className="muted">Loading</p></main>;
  if (!d.versions.length) return <main className="page"><p className="muted">No version has been measured yet.</p></main>;
  const path = d.versions.filter((v) => !["measured", "baseline", "failed"].includes(v.decision)), single = d.versions.filter((v) => v.decision === "measured");
  const measured = path.filter((v) => v.overall != null), first = measured[0], kept = [...measured].reverse().find((v) => v.decision === "kept") ?? first;
  const before = (i: number) => d.versions.find((v) => v.id === path[i].parent) ?? [...path.slice(0, i)].reverse().find((v) => v.decision === "kept" && v.overall != null);
  return (
    <main className="page">
      {d.large && <Large d={d.large} />}
      <section className="card">
        <h2>Earlier steps, on {kept.n} questions only <span className="tag open">Not confirmed</span></h2>
        <p className="banner">These gains come from a small practice set and are not confirmed. They are kept here as a record.</p>
        <h3>Search went from {percent(first.overall)} to {percent(kept.overall)} on the small practice set</h3>
        <p>Change one thing, measure again, keep it only if it helps. The score is the share of the right providers in the first 10 results, over {kept.n} questions, without a model. Test questions: {d.test_total == null ? "not measured" : percent(d.test_total)}.</p>
        <Chart list={path.filter((v) => v.overall != null)} />
        <p className="muted">The numbers under the dots are run numbers. The line joins the kept versions.</p>
      </section>
      {path.map((v, i) => { const was = before(i), gain = v.difference ?? (was && v.overall != null ? v.overall - was.overall! : null); return { v, was, gain }; }).reverse().map(({ v, was, gain }) => (
        <section className="card version" key={v.id}>
          <h2>{v.id}. {plainly(v.name)} <span className={"tag " + v.decision}>{DECISIONS[v.decision] ?? v.decision}</span></h2>
          {v.parent == null && <p>{v.change}</p>}
          <dl className="facts">
            <div><dt>Score</dt><dd>{v.overall == null ? (v.scores ? "not recorded" : "not a search change") : percent(v.overall)}</dd></div>
            {was && <div><dt>Expected gain</dt><dd>{v.expected_gain ?? "not recorded"}</dd></div>}
            {was && <div><dt>Real gain</dt><dd>{gain == null ? (v.scores ? "not recorded" : "not measured") : `${change({ difference: gain, interval: v.interval })} against run ${was.id}`}</dd></div>}
            <div><dt>Why</dt><dd>{v.why}</dd></div>
          </dl>
          {was && v.scores && was.scores && Object.keys(v.scores).some((k) => v.scores![k].first_10 !== was.scores![k]?.first_10) && <div className="wide"><table className="changes">
            <thead><tr><th>What moved</th><th>Before</th><th>After</th></tr></thead>
            <tbody>{Object.entries(v.scores).map(([k, s]) => ({ k, now: s.first_10, old: was.scores![k]?.first_10 })).filter((r) => r.now !== r.old).map(({ k, now, old }) => <tr key={k}><td>{kindName(k)}</td><td><Share v={old} /></td><td><Share v={now} />{now < (old ?? 0) && <span className="down">worse</span>}</td></tr>)}</tbody>
          </table></div>}
          {was && v.scores && (v.broke == null ? <p className="muted">Which questions broke was not recorded.</p> : v.broke.length ? <details><summary>{v.broke.length} questions got worse</summary><List rows={v.broke} open={open} /></details> : <p className="muted">No question got worse.</p>)}
          {v.gained && v.gained.length > 0 && <details><summary>{v.gained.length} questions got better</summary><List rows={v.gained} open={open} /></details>}
        </section>
      ))}
      {single.length > 0 && <section className="card">
        <h2>One setting at a time</h2>
        <p>These runs were never meant to be kept. Each changes one setting of a baseline, to see what that setting is worth. In brackets: the range the true change probably lies in. If it includes 0, the change may be chance.</p>
        <div className="wide"><table className="changes">
          <thead><tr><th>Run</th><th>Changed</th><th>Against run</th><th>Score</th><th>Change</th><th>Result</th></tr></thead>
          <tbody>{single.map((v) => <tr key={v.id}><td>{v.id}</td><td>{plainly(v.name)}</td><td>{v.parent}</td><td><Share v={v.overall} /></td><td>{change(v)}</td><td>{v.why}</td></tr>)}</tbody>
        </table></div>
      </section>}
      {!!d.agent_runs?.length && <section className="card">
        <h2>The whole agent</h2>
        <p>Runs on practice questions, from question to answer. “Fixed rules” means no model. Compare scores only where the questions are the same. Answers that were graded again after a grader fix are shown once, with the latest grading.</p>
        <div className="wide"><table className="changes">
          <thead><tr><th>Run</th><th>Agent</th><th>Questions</th><th>Right</th><th>Against run</th><th>Change</th><th>Decision</th><th>Why</th></tr></thead>
          <tbody>{d.agent_runs.map((r) => <tr key={r.run}><td>{r.run}</td><td>{plainly(r.name.replace(/^Agent: /, "")).replace(/^rules/, "Fixed rules").replace(/claude-opus[\w-]*/, "Claude Opus")}</td><td>{r.n}, {r.sets.map((s) => SETS[s] ?? s).join(", ")}</td><td>{r.outcomes.right ?? 0} <span className="muted">({percent(r.total)})</span></td><td>{r.graded_again ? "–" : r.parent ?? "–"}</td><td>{change(r)}</td><td>{DECISIONS[r.decision] ?? r.decision}</td><td>{[r.graded_again ? `${r.right_at_first} right before the grader was corrected. Last correction: ${r.why}` : r.why, ...(r.guardrails_broken ?? [])].filter(Boolean).join("; ")}</td></tr>)}</tbody>
        </table></div>
      </section>}
      {d.gamed && <section className="card">
        <h2>Can an agent cheat its way to a better score?</h2>
        <p>Agents that cheat on purpose, on {d.gamed.questions} questions. The guardrails refuse a version that gets worse in a way the score alone can hide.</p>
        <div className="wide"><table className="changes">
          <thead><tr><th>Agent</th><th>Compared with</th><th>Score change</th><th>By score alone</th><th>With guardrails</th><th>What broke</th></tr></thead>
          <tbody>{Object.entries(d.gamed.agents).map(([k, g]) => { const [who, than] = k.split(", compared with "); return <tr key={k}><td>{AGENTS[who] ?? who}</td><td>{than === "refuses" ? "the agent that always says it isn't there" : than}</td><td>{points(g.difference)} points</td><td>{DECISIONS[g.score_alone] ?? g.score_alone}</td><td><b>{DECISIONS[g.guardrails] ?? g.guardrails}</b></td><td>{g.guardrails_broken.length ? <details><summary>{g.guardrails_broken.length} limits</summary>{g.guardrails_broken.join("; ")}</details> : "nothing"}</td></tr>; })}</tbody>
        </table></div>
      </section>}
      <section className="card">
        <h2>Measure again</h2>
        <p>Runs the search on the practice questions once more. Free, no model. Nothing is written into the record above.</p>
        <div className="row">
          <label>Search <select value={which} onChange={(e) => setWhich(e.target.value)}>{SEARCHES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>
          <button className="send" disabled={job.state === "running"} onClick={() => post<Job>("/api/measure", { version: which }).then(setJob, (e) => setJob({ state: "failed", error: e.message }))}>Measure</button>
        </div>
        {job.state === "running" && <p>Measuring {SEARCHES.find((s) => s[0] === job.version)?.[1]}</p>}
        {job.state === "failed" && <p className="banner bad">The run failed: {job.error}</p>}
        {job.state === "done" && job.scores && <><p>{SEARCHES.find((s) => s[0] === job.version)?.[1]}, measured in {job.seconds} seconds:</p>
          <table className="changes"><tbody>{Object.entries(job.scores).map(([k, s]) => <tr key={k}><td>{kindName(k)}</td><td><Share v={s.first_10} /></td></tr>)}</tbody></table></>}
      </section>
    </main>
  );
}
