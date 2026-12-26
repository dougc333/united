import { useState } from "react";
import { number, type Compaction, type Event, type Memory, type Settings, type Setup, type Turn } from "./api";

const TOOLS: Record<string, string> = {
  search_providers: "Searches by words", filter_providers: "Filters exactly", get_provider: "Looks up one provider",
  remember: "Saves a note", recall: "Reads its notes", search_history: "Searches older messages", answer: "Answers",
};

function found(e: Event) {
  if (e.status !== "ok") return "The call was refused";
  if (e.of === "best matches") return `${e.shown} best matches`;
  if (e.total == null) return "";
  if (e.total === 0) return "Nothing found";
  const what = e.of === "offices" ? (e.total === 1 ? "office" : "offices") : e.total === 1 ? "provider" : "providers";
  return `${number(e.total)} ${what}` + (e.shown < e.total ? `, first ${number(e.shown)} returned` : "") + (e.by_name ? `, not an exact count (${number(e.by_name)} names)` : "");
}

function Step({ n, call, result }: { n: number; call: Event; result?: Event }) {
  const { name, args } = call.call;
  return (
    <li className="step">
      <details>
        <summary>
          <span className="n">{n}</span>
          <span className="what"><b>{TOOLS[name] ?? name}</b> <code>{name}</code></span>
          <span className="ms">{result ? `${number(result.ms)} ms` : "running"}</span>
          <span className="args">{Object.entries(args).map(([k, v]) => <span key={k}><i>{k}</i> {String(v)}</span>)}</span>
          {result && <span className={"got" + (result.status !== "ok" ? " bad" : "")}>{found(result)}</span>}
          {result?.cut && <span className="got warn">Result was cut to fit the conversation</span>}
        </summary>
        {result && <pre>{result.content}</pre>}
      </details>
    </li>
  );
}

function Compacted({ e }: { e: Compaction }) {
  const lost = e.phones_before - e.phones_after;
  return (
    <li className="compaction">
      <b>Conversation shortened</b>
      <span className="ms">{number(e.tokens_before)} to {number(e.tokens_after)} tokens</span>
      <dl>
        <dt>Kept</dt><dd>Your messages, word for word, and {e.npis_after} of {e.npis_before} NPIs</dd>
        <dt>Dropped</dt><dd>{e.results_out} tool results and {e.steps_out} earlier steps{lost > 0 ? `, with ${number(lost)} phone numbers` : ""}. The agent can look them up again.</dd>
      </dl>
      {e.sample.length > 0 && <details><summary>Start of what was dropped</summary><pre>{e.sample.join("\n\n")}</pre></details>}
    </li>
  );
}

function Steps({ turn }: { turn: Turn }) {
  const items: JSX.Element[] = [];
  let n = 0;
  turn.events.forEach((e, i) => {
    if (e.type === "assistant" && e.call && e.call.name !== "answer") {
      const after = turn.events.slice(i + 1).find((x) => x.type === "tool" || x.type === "assistant");
      items.push(<Step key={i} n={++n} call={e} result={after?.type === "tool" ? after : undefined} />);
    } else if (e.type === "compaction") items.push(<Compacted key={i} e={e as unknown as Compaction} />);
    else if (e.type === "error") items.push(<li key={i} className="got bad">{e.content}</li>);
    else if (e.type === "answer") {
      const pages = e.answer.sources?.length ?? 0;
      items.push(
        <li key={i} className="step final"><span className="n">{++n}</span><span className="what"><b>Answers</b> <code>answer</code></span>
          <span className="got">{{ found: "Found", not_found: "Not in the directories", unclear: "Not clear" }[e.answer.status as string]}{pages ? `, names ${pages} ${pages === 1 ? "page" : "pages"} as proof` : ""}</span></li>);
    }
  });
  if (turn.done && !items.length) items.push(<li key="none" className="muted">Answered without a tool.</li>);
  return <ol className="steps">{items}</ol>;
}

export function AgentPanel({ turns, memory, setup, settings, busy, change }: {
  turns: Turn[]; memory?: Memory; setup?: Setup; settings: Settings; busy: boolean; change: (s: Partial<Settings>) => void;
}) {
  const [open, setOpen] = useState<Record<number, boolean>>({});
  const last = turns[turns.length - 1];
  const full = memory ? Math.min(1, memory.tokens / memory.budget) : 0;
  const pick = (what: keyof Settings, value: string | number) => change({ [what]: value } as Partial<Settings>);
  const about = setup?.models.find((m) => m.id === settings.model)?.about;
  return (
    <section className="panel" aria-label="Agent">
      <h2>Agent</h2>
      <div className="scroll">
        <div className="settings">
          <label>Model
            <select value={settings.model} disabled={busy} onChange={(e) => pick("model", e.target.value)}>
              {setup?.models.map((m) => <option key={m.id} value={m.id} disabled={!m.on}>{m.name}{m.on ? "" : " (not switched on)"}</option>)}
            </select></label>
          <label>When the conversation gets too long
            <select value={settings.version} disabled={busy} onChange={(e) => pick("version", e.target.value)}>
              {setup?.compaction.map((c) => <option key={c.id} value={c.id} disabled={!c.on}>{c.name}{c.on ? "" : " (needs a model)"}</option>)}
            </select></label>
          <label>Limit
            <select value={settings.budget} disabled={busy} onChange={(e) => pick("budget", Number(e.target.value))}>
              {setup?.budgets.map((b) => <option key={b} value={b}>{number(b)} tokens</option>)}
            </select></label>
          <p className="muted">{about} A change starts a new chat.</p>
        </div>

        <h3>Steps</h3>
        {!turns.length && <p className="muted empty">Ask something. Every tool the agent uses appears here, with its inputs, results and time.</p>}
        {[...turns].reverse().map((t) => {
          const show = open[t.id] ?? t === last;
          return (
            <article key={t.id} className="turn">
              <button aria-expanded={show} onClick={() => setOpen({ ...open, [t.id]: !show })}>{t.question}</button>
              {show && <Steps turn={t} />}
            </article>
          );
        })}

        <h3>What it remembers</h3>
        {!memory ? <p className="muted empty">Nothing yet.</p> : (
          <div className="memory">
            <div className="meter" role="meter" aria-label="Conversation size" aria-valuemin={0} aria-valuemax={memory.budget} aria-valuenow={memory.tokens}><i style={{ width: `${100 * full}%` }} /></div>
            <p>{number(memory.tokens)} of {number(memory.budget)} tokens used{settings.version === "A" ? ". Shortening is off." : memory.compactions ? `, shortened ${memory.compactions === 1 ? "once" : memory.compactions + " times"}.` : ", not shortened yet."}</p>
            <h4>Your words</h4>
            <ul className="words">{memory.words.slice(-6).map((w, i) => <li key={i}>{w}</li>)}</ul>
            {memory.words.length > 6 && <p className="muted">and {memory.words.length - 6} earlier</p>}
            {memory.providers_total > 0 && <>
              <h4>Providers it has seen by NPI ({number(memory.providers_total)})</h4>
              <ul className="seen">{memory.providers.slice(0, 6).map((p) => <li key={p.npi}><code>{p.npi}</code> {p.name}</li>)}</ul>
            </>}
          </div>
        )}
      </div>
    </section>
  );
}
