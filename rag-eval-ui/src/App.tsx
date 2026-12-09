import { useEffect, useMemo, useState } from "react";

type View = "overview" | "corpus" | "runs" | "failures";
type RunStatus = "passed" | "running" | "failed";

type Group = {
  id: number;
  name: string;
  family: string;
  documents: number;
  pages: number;
  sampled: number;
  accuracy: number;
  risk: "Low" | "Medium" | "High";
};

type Run = {
  id: string;
  date: string;
  scope: string;
  questions: number;
  recall: number;
  accuracy: number;
  status: RunStatus;
};

const groupNames = [
  "Pre-sale material", "Forms", "Other UHC", "Sample medical policy",
  "Evidence of coverage", "Guides & how-to", "Notices & letters",
  "Flyers & brochures", "Studies & reports", "Enrollment guides",
  "Summary benefits", "Other Medicare", "CDC research",
  "Member handbooks", "Dental plan documents", "Other UHC",
  "Guides & how-to", "Drug formularies", "Studies & reports",
  "Newsletters", "Flyers & brochures", "Member handbooks", "Forms",
  "Newsletters", "Guides & how-to", "Provider directories",
  "Provider directories", "Drug formularies", "Notices & letters",
  "Flyers & brochures", "Member handbooks", "Other UHC", "Forms",
  "Notices & letters", "Summary benefits", "Newsletters", "Drug formularies",
  "Guides & how-to", "Provider directories", "Individual & family plans",
  "Drug formularies", "Forms", "Flyers & brochures", "Newsletters",
  "Other UHC", "Studies & reports", "Other UHC", "Provider directories",
  "Member handbooks", "Summary benefits", "Studies & reports",
  "Member handbooks", "Forms", "Studies & reports", "Forms",
  "Guides & how-to", "Other UHC", "Summary benefits", "Long-tail text",
  "Long-tail layouts",
];

const familyFor = (id: number) => {
  if (id <= 12 || [18, 20, 22, 26].includes(id)) return "Single column";
  if (id <= 24 || [28, 29, 39].includes(id)) return "Two column";
  if ([47, 53, 54].includes(id)) return "Fillable form";
  if (id >= 49 && id <= 58) return "Scanned / OCR";
  if ([32, 34, 38, 41, 42, 43, 44, 48, 50, 51, 52].includes(id)) return "Table heavy";
  return "Graphic heavy";
};

const groups: Group[] = groupNames.map((name, index) => {
  const id = index + 1;
  const risk = familyFor(id) === "Scanned / OCR" ? "High" : id % 5 === 0 ? "Medium" : "Low";
  return {
    id,
    name,
    family: familyFor(id),
    documents: 24 + ((id * 47) % 330),
    pages: 1_850 + ((id * 8_419) % 18_600),
    sampled: id <= 10 ? 20 : id <= 30 ? 5 : 1,
    accuracy: Math.max(71.8, 98.6 - ((id * 1.73) % 18)),
    risk,
  };
});

const initialRuns: Run[] = [
  { id: "EVAL-104", date: "Dec 8, 4:42 PM", scope: "Regression · 60 groups", questions: 6120, recall: 96.8, accuracy: 94.2, status: "passed" },
  { id: "EVAL-103", date: "Dec 8, 2:18 PM", scope: "Table-heavy stratum", questions: 840, recall: 93.1, accuracy: 89.7, status: "failed" },
  { id: "EVAL-102", date: "Dec 7, 6:05 PM", scope: "Scanned / OCR", questions: 510, recall: 90.4, accuracy: 86.9, status: "passed" },
  { id: "EVAL-101", date: "Dec 7, 11:24 AM", scope: "Canary · 10 documents", questions: 50, recall: 100, accuracy: 98, status: "passed" },
];

const failures = [
  { label: "Evidence not retrieved", count: 126, share: 37, color: "#d6603c" },
  { label: "Table row split", count: 84, share: 25, color: "#e5a23f" },
  { label: "Wrong answer from correct evidence", count: 59, share: 17, color: "#7d6fc2" },
  { label: "Citation mismatch", count: 41, share: 12, color: "#4f8c79" },
  { label: "OCR corruption", count: 31, share: 9, color: "#8b96a3" },
];

function Metric({ label, value, note, tone = "ink" }: { label: string; value: string; note: string; tone?: string }) {
  return (
    <article className={`metric-card tone-${tone}`}>
      <span className="metric-label">{label}</span>
      <strong>{value}</strong>
      <small>{note}</small>
    </article>
  );
}

function AccuracyRing({ value }: { value: number }) {
  return (
    <div className="accuracy-ring" style={{ "--score": `${value * 3.6}deg` } as React.CSSProperties}>
      <div><strong>{value.toFixed(1)}%</strong><span>answer accuracy</span></div>
    </div>
  );
}

function Overview({ onNavigate, runs, startRun, running, progress }: {
  onNavigate: (view: View) => void;
  runs: Run[];
  startRun: () => void;
  running: boolean;
  progress: number;
}) {
  return (
    <main className="content">
      <section className="hero">
        <div>
          <span className="eyebrow">Evaluation control plane</span>
          <h1>Make every answer<br /><em>earn its confidence.</em></h1>
          <p>Measure the full 500K-page corpus with hierarchical sampling, grounded questions, and a closed optimization loop.</p>
        </div>
        <div className="hero-actions">
          <button className="primary-button" onClick={startRun} disabled={running}>{running ? "Evaluation running" : "Run evaluation"}</button>
          <button className="text-button" onClick={() => onNavigate("corpus")}>Review sampling plan →</button>
        </div>
      </section>

      {running && (
        <section className="run-banner">
          <div><span className="pulse" /><strong>Evaluation EVAL-105 in progress</strong><span>{Math.round(progress)}%</span></div>
          <div className="progress-track"><i style={{ width: `${progress}%` }} /></div>
          <small>Generating questions · retrieving evidence · scoring citations</small>
        </section>
      )}

      <section className="metric-grid">
        <Metric label="Corpus" value="500,000" note="pages under continuous checks" />
        <Metric label="Strata" value="60 / 60" note="layout and document groups covered" tone="green" />
        <Metric label="Evaluation set" value="6,120" note="verified questions across 1,224 docs" tone="violet" />
        <Metric label="Retrieval" value="96.8%" note="Recall@10 · +1.9 this iteration" tone="orange" />
      </section>

      <section className="dashboard-grid">
        <article className="panel score-panel">
          <header><div><span className="eyebrow">Current release</span><h2>Grounding health</h2></div><span className="status good">Stable</span></header>
          <div className="score-layout">
            <AccuracyRing value={94.2} />
            <div className="score-list">
              <div><span>Evidence recall</span><strong>96.8%</strong></div>
              <div><span>Citation precision</span><strong>97.4%</strong></div>
              <div><span>Unsupported claims</span><strong>0.8%</strong></div>
              <div><span>p95 latency</span><strong>1.42s</strong></div>
            </div>
          </div>
          <footer><span>Release gate</span><strong>3 of 4 targets passing</strong></footer>
        </article>

        <article className="panel hierarchy-panel">
          <header><div><span className="eyebrow">Coverage hierarchy</span><h2>Three levels of truth</h2></div></header>
          <div className="hierarchy">
            <button onClick={() => onNavigate("corpus")}><b>01</b><div><strong>Exhaustive page checks</strong><span>500K pages · extraction, OCR, structure</span></div><em>100%</em></button>
            <button onClick={() => onNavigate("corpus")}><b>02</b><div><strong>Stratified retrieval set</strong><span>1,224 docs · 60 groups · 6 layouts</span></div><em>82%</em></button>
            <button onClick={() => onNavigate("runs")}><b>03</b><div><strong>Held-out answer set</strong><span>1,200 questions · human verified</span></div><em>74%</em></button>
          </div>
        </article>

        <article className="panel loop-panel">
          <header><div><span className="eyebrow">Optimization loop</span><h2>Last accepted change</h2></div><span className="iteration">Iteration 14</span></header>
          <div className="change-row"><span>Changed</span><strong>Table-aware chunks: row + section context</strong></div>
          <div className="delta-row"><div><small>Retrieval recall</small><strong>+2.4%</strong></div><div><small>Answer accuracy</small><strong>+1.7%</strong></div><div><small>Latency</small><strong>+80ms</strong></div></div>
          <div className="loop-flow"><span>Generate</span><i>→</i><span>Retrieve</span><i>→</i><span>Score</span><i>→</i><span>Diagnose</span><i>→</i><span>Promote</span></div>
        </article>

        <article className="panel risk-panel">
          <header><div><span className="eyebrow">Attention queue</span><h2>Highest-risk strata</h2></div><button onClick={() => onNavigate("failures")}>View failures</button></header>
          {groups.filter(g => g.risk === "High" || g.accuracy < 83).slice(0, 4).map(group => (
            <div className="risk-row" key={group.id}><span className={`risk-dot ${group.risk.toLowerCase()}`} /><div><strong>Group {String(group.id).padStart(2, "0")} · {group.name}</strong><small>{group.family} · {group.sampled} sampled docs</small></div><b>{group.accuracy.toFixed(1)}%</b></div>
          ))}
        </article>
      </section>

      <section className="panel recent-panel">
        <header><div><span className="eyebrow">Recent activity</span><h2>Evaluation runs</h2></div><button onClick={() => onNavigate("runs")}>All runs →</button></header>
        <RunTable runs={runs.slice(0, 3)} />
      </section>
    </main>
  );
}

function Corpus() {
  const [query, setQuery] = useState("");
  const [family, setFamily] = useState("All layouts");
  const [selected, setSelected] = useState<Group | null>(groups[0]);
  const visible = useMemo(() => groups.filter(group =>
    (family === "All layouts" || group.family === family) &&
    `${group.id} ${group.name}`.toLowerCase().includes(query.toLowerCase()),
  ), [query, family]);

  return (
    <main className="content">
      <section className="page-heading"><div><span className="eyebrow">Corpus intelligence</span><h1>Stratified coverage</h1><p>Every group earns representation across layout, length, duplication, language, and extraction risk.</p></div><button className="primary-button">Export manifest</button></section>
      <section className="coverage-strip">
        {[['Groups','60 / 60'],['Documents','1,224'],['Questions','6,120'],['High-risk sampled','100%']].map(([a,b]) => <div key={a}><span>{a}</span><strong>{b}</strong></div>)}
      </section>
      <section className="corpus-layout">
        <article className="panel group-table-panel">
          <div className="toolbar"><input aria-label="Search groups" placeholder="Search groups" value={query} onChange={e => setQuery(e.target.value)} /><select value={family} onChange={e => setFamily(e.target.value)}><option>All layouts</option>{Array.from(new Set(groups.map(g => g.family))).map(f => <option key={f}>{f}</option>)}</select></div>
          <div className="group-table header"><span>Group</span><span>Layout</span><span>Sample</span><span>Accuracy</span></div>
          <div className="group-scroll">{visible.map(group => <button className={`group-table ${selected?.id === group.id ? "selected" : ""}`} key={group.id} onClick={() => setSelected(group)}><span><b>{String(group.id).padStart(2, "0")}</b><i>{group.name}</i></span><span>{group.family}</span><span>{group.sampled} docs</span><span><em>{group.accuracy.toFixed(1)}%</em></span></button>)}</div>
        </article>
        {selected && <aside className="panel detail-panel"><span className="eyebrow">Group {String(selected.id).padStart(2, "0")}</span><h2>{selected.name}</h2><p>{selected.family}</p><div className="detail-stats"><div><span>Documents</span><strong>{selected.documents}</strong></div><div><span>Pages</span><strong>{selected.pages.toLocaleString()}</strong></div><div><span>Sampled</span><strong>{selected.sampled}</strong></div><div><span>Risk</span><strong>{selected.risk}</strong></div></div><h3>Sampling recipe</h3>{["Median representative", "Longest document", "Most duplicated cluster", "Lowest extraction score", "Language / layout outlier"].map((item, i) => <div className="recipe" key={item}><span>{i < selected.sampled ? "✓" : "+"}</span>{item}</div>)}<button className="secondary-button">Review selected documents</button></aside>}
      </section>
    </main>
  );
}

function RunTable({ runs }: { runs: Run[] }) {
  return <div className="runs-table"><div className="run-row run-header"><span>Run</span><span>Scope</span><span>Questions</span><span>Recall@10</span><span>Accuracy</span><span>Status</span></div>{runs.map(run => <div className="run-row" key={run.id}><span><strong>{run.id}</strong><small>{run.date}</small></span><span>{run.scope}</span><span>{run.questions.toLocaleString()}</span><span>{run.recall.toFixed(1)}%</span><span>{run.accuracy.toFixed(1)}%</span><span><i className={`run-status ${run.status}`}>{run.status}</i></span></div>)}</div>;
}

function Runs({ runs, startRun, running }: { runs: Run[]; startRun: () => void; running: boolean }) {
  return <main className="content"><section className="page-heading"><div><span className="eyebrow">Experiment history</span><h1>Evaluation runs</h1><p>Compare configurations and promote only changes that improve held-out performance.</p></div><button className="primary-button" onClick={startRun} disabled={running}>{running ? "Running…" : "New evaluation"}</button></section><section className="panel configuration"><div><span>Active candidate</span><strong>table-aware-v14</strong></div><div><span>Chunking</span><strong>Row + section · 480 tokens</strong></div><div><span>Retrieval</span><strong>Hybrid · BM25 0.42</strong></div><div><span>Reranker</span><strong>BGE · top 20 → 8</strong></div></section><section className="panel recent-panel"><header><div><span className="eyebrow">All experiments</span><h2>Run history</h2></div></header><RunTable runs={runs} /></section></main>;
}

function Failures() {
  const [active, setActive] = useState(0);
  return <main className="content"><section className="page-heading"><div><span className="eyebrow">Error analysis</span><h1>Failure laboratory</h1><p>Turn every miss into a permanent regression case and a targeted pipeline change.</p></div><button className="primary-button">Create fix branch</button></section><section className="failure-layout"><article className="panel failure-chart"><header><div><span className="eyebrow">341 failures</span><h2>Root-cause distribution</h2></div></header>{failures.map((failure, index) => <button className={active === index ? "active" : ""} key={failure.label} onClick={() => setActive(index)}><div><span>{failure.label}</span><strong>{failure.count}</strong></div><div className="failure-bar"><i style={{ width: `${failure.share}%`, background: failure.color }} /></div></button>)}</article><article className="panel failure-detail"><span className="eyebrow">Selected failure class</span><h2>{failures[active].label}</h2><strong className="large-number">{failures[active].count}</strong><p>cases in the latest full regression run</p><h3>Recommended experiment</h3><div className="experiment-card"><span>Candidate change</span><strong>{active === 0 ? "Increase hybrid retrieval depth and add group metadata filters" : active === 1 ? "Use row-aware chunks with repeated header context" : active === 2 ? "Tighten DSPy evidence-only signature" : active === 3 ? "Require page-level citation validation" : "Route low-confidence pages through OCR fallback"}</strong></div><button className="secondary-button">Open example trajectories</button></article></section></main>;
}

export default function App() {
  const [view, setView] = useState<View>("overview");
  const [runs, setRuns] = useState(initialRuns);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setProgress(current => {
      const next = Math.min(100, current + 2.5);
      if (next === 100) {
        window.clearInterval(timer);
        window.setTimeout(() => {
          setRuns(existing => [{ id: "EVAL-105", date: "Just now", scope: "Regression · 60 groups", questions: 6120, recall: 97.3, accuracy: 94.8, status: "passed" }, ...existing]);
          setRunning(false);
          setProgress(0);
        }, 500);
      }
      return next;
    }), 160);
    return () => window.clearInterval(timer);
  }, [running]);

  const startRun = () => { if (!running) { setProgress(4); setRunning(true); } };
  const nav = [
    ["overview", "Overview"], ["corpus", "Corpus strata"], ["runs", "Evaluation runs"], ["failures", "Failure lab"],
  ] as [View, string][];

  return <div className="app-shell"><aside className="sidebar"><div className="brand"><span>S</span><div><strong>Strata</strong><small>RAG evaluation</small></div></div><nav>{nav.map(([key, label], index) => <button key={key} className={view === key ? "active" : ""} onClick={() => setView(key)}><i>0{index + 1}</i>{label}</button>)}</nav><div className="sidebar-note"><span>Corpus sync</span><strong><i /> Healthy</strong><small>500,000 pages indexed</small></div><div className="user"><span>DC</span><div><strong>Evaluation workspace</strong><small>Local development</small></div></div></aside><div className="main-shell"><header className="topbar"><div className="breadcrumb">United corpus <span>/</span> Evaluation workspace</div><div><span className="environment">Development</span><button className="icon-button" aria-label="Notifications">3</button></div></header>{view === "overview" && <Overview onNavigate={setView} runs={runs} startRun={startRun} running={running} progress={progress} />}{view === "corpus" && <Corpus />}{view === "runs" && <Runs runs={runs} startRun={startRun} running={running} />}{view === "failures" && <Failures />}</div></div>;
}
