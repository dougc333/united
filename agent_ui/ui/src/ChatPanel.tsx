import { useEffect, useState } from "react";
import { number, phone, type Card, type Turn } from "./api";
import type { Shown } from "./PageDrawer";

const SAMPLES = [
  "How many neurology providers are in Phoenix, AZ?",
  "I need a heart doctor in Durango, CO. Who can I call?",
  "What are the offices of the first one?",
  "I'm looking for William Klein. Which providers have that name, and what are their NPIs?",
  "What is the phone number of Molly Behrens in Ivanhoe, CA?",
  "Is Justin Wilkins in Franklin, KY accepting new patients?",
  "Only look in Texas from now on.",
];
const FIRST = 10;

function Provider({ c, show }: { c: Card; show: (s: Shown) => void }) {
  const [all, setAll] = useState(false);
  const offices = all ? c.offices : c.offices.slice(0, 3);
  return (
    <li className="provider">
      <b>{c.name}</b>{c.specialty && <span className="muted">{c.specialty.split(";")[0].split(" / ")[0]}</span>}
      {c.npi ? <code>NPI {c.npi}</code> : <span className="muted">NPI not printed</span>}
      {offices.map((o, i) => (
        <div className="office" key={i}>
          <span>{o.address}{o.zip && !o.address.includes(o.zip) ? ` ${o.zip}` : ""}</span>
          {o.phone && <span className="phone">{phone(o.phone)}</span>}
          {o.page ? <button className="link" onClick={() => show({ ...o.page!, npi: c.npi, name: c.name })}>PDF page {number(o.page.page)}</button> : <span className="muted">no page found</span>}
        </div>
      ))}
      {c.offices.length > 3 && !all && <button className="link" onClick={() => setAll(true)}>{c.offices.length - 3} more offices</button>}
    </li>
  );
}

function Reply({ t, show }: { t: Turn; show: (s: Shown) => void }) {
  const [all, setAll] = useState(false);
  if (t.error) return <div className="bubble agent bad">That didn't work: {t.error}</div>;
  if (!t.answer) return t.done || t.text ? <div className="bubble agent">{t.text}</div> : <div className="bubble agent muted">Working</div>;
  const cards = t.cards ?? [], shown = all ? cards : cards.slice(0, FIRST), a = t.answer;
  const lists = t.events.filter((e) => e.type === "tool" && e.of === "providers");
  const list = lists.length > 0 && (cards.length > 1 || (a.count ?? 0) > 1);
  const total = list ? a.count ?? null : null;
  const longer = lists.some((e) => e.total > e.shown || e.cut);
  const names = lists.length === 1 ? (lists[0].by_name as number | null) : null;        // without printed NPIs only the names can be counted
  return (
    <div className={"bubble agent " + a.status}>
      {a.status !== "found" && <span className="state">{a.status === "not_found" ? "Not in the directories" : "Not clear"}</span>}
      {list && cards.length > 0 && (total != null || longer) && <p className="total"><b>{total == null ? "Long lists" : names ? `${number(names)} names` : `${number(total)} found`}</b>{total != null && names ? ` in ${number(total)} entries` : ""}, showing {shown.length}</p>}
      <p>{a.text}</p>
      {cards.length > 0 && <ul className="providers">{shown.map((c, i) => <Provider key={i} c={c} show={show} />)}</ul>}
      {cards.length > shown.length && <button className="link" onClick={() => setAll(true)}>Show {cards.length - shown.length} more{longer ? " (the agent has not loaded the rest)" : ""}</button>}
      {all && longer && <p className="muted">The agent has only loaded these {cards.length}.</p>}
    </div>
  );
}

export function ChatPanel({ turns, busy, send, restart, show, evalRules }: { evalRules: boolean; turns: Turn[]; busy: boolean; send: (m: string) => void; restart: () => void; show: (s: Shown) => void }) {
  const [text, setText] = useState("");
  const last = turns[turns.length - 1];
  useEffect(() => { if (last) document.getElementById(`turn-${last.id}`)?.scrollIntoView({ block: "start" }); }, [last?.id, last?.done]);
  const go = () => { if (!busy && text.trim()) { send(text); setText(""); } };
  return (
    <section className="panel chat" aria-label="Chat">
      <h2>Chat {(turns.length > 0 || evalRules) && <button className="plain" disabled={busy} onClick={restart}>New chat</button>}</h2>
      <div className="scroll" aria-live="polite">
        {!turns.length && <p className="muted empty">Ask for a doctor, clinic or other provider: by name, NPI, phone number, or specialty and place. Every answer links to the page that prints it.</p>}
        {turns.map((t) => <div key={t.id} id={`turn-${t.id}`} className="exchange"><div className="bubble user">{t.question}</div><Reply t={t} show={show} /></div>)}
      </div>
      {evalRules && <p className="note">These are the rules from the evals, which only know the wording of the practice questions. Press New chat to ask your own.</p>}
      <div className="samples" aria-label="Sample questions">{SAMPLES.map((s) => <button key={s} disabled={busy} onClick={() => send(s)}>{s}</button>)}</div>
      <form onSubmit={(e) => { e.preventDefault(); go(); }}>
        <textarea rows={2} value={text} placeholder="Ask about a provider" aria-label="Your question" onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); go(); } }} />
        <button className="send" disabled={busy || !text.trim()}>Ask</button>
      </form>
    </section>
  );
}
