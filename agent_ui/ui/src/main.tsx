import { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { ask, get, number, type Event, type Memory, type Settings, type Setup, type Turn } from "./api";
import { AgentPanel } from "./AgentPanel";
import { ChatPanel } from "./ChatPanel";
import { Climbing } from "./Climbing";
import { Evals } from "./Evals";
import { Questions } from "./Questions";
import { PageDrawer, type Shown } from "./PageDrawer";
import "./styles.css";

const TABS = [["chat", "Chat"], ["evals", "Evals"], ["climbing", "Hill climbing"]] as const;

function useTab() {
  const read = () => window.location.hash.replace(/^#\/?/, "") || "chat";
  const [tab, set] = useState(read);
  useEffect(() => {
    const f = () => set(read());
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  return tab;
}

function App() {
  const tab = useTab();
  const [setup, setSetup] = useState<Setup>();
  const [failed, setFailed] = useState("");
  const [settings, setSettings] = useState<Settings>({ model: "stand-in", version: "F", budget: 12000 });
  const [turns, setTurns] = useState<Turn[]>([]);
  const [memory, setMemory] = useState<Memory>();
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState<Shown>();
  const session = useRef(""), next = useRef(1), running = useRef(false);

  useEffect(() => { get<Setup>("/api/setup").then(setSetup, (e) => setFailed(String(e.message ?? e))); }, []);

  const restart = useCallback((s?: Partial<Settings>) => {
    session.current = "";
    setTurns([]); setMemory(undefined);
    if (s) setSettings((old) => ({ ...old, ...s }));
  }, []);

  const send = useCallback(async (message: string, use: Settings) => {
    if (running.current || !message.trim()) return;
    running.current = true;
    setBusy(true);
    const id = next.current++;
    const change = (f: (t: Turn) => Turn) => setTurns((ts) => ts.map((t) => (t.id === id ? f(t) : t)));
    setTurns((ts) => [...ts, { id, question: message, events: [], done: false }]);
    try {
      await ask({ ...use, message, session: session.current }, (e: Event) => {
        if (e.type === "session") session.current = e.session;
        else if (e.type === "memory") setMemory(e as unknown as Memory);
        else if (e.type === "failed") change((t) => ({ ...t, error: e.content }));
        else if (e.type === "end") change((t) => ({ ...t, text: e.text, events: [...t.events, e] }));
        else change((t) => ({ ...t, events: [...t.events, e], ...(e.type === "answer" ? { answer: e.answer, cards: e.cards } : {}) }));
      });
    } catch (e: any) {
      change((t) => ({ ...t, error: String(e.message ?? e) }));
    }
    change((t) => ({ ...t, done: true }));
    running.current = false;
    setBusy(false);
  }, []);

  /** A practice question opens with the rules that the evals use, so that the result is the one that was scored. */
  const openQuestion = async (questions: string[]) => {
    if (running.current) return;
    const use = { ...settings, model: "eval-rules" };
    restart({ model: "eval-rules" });
    window.location.hash = "#/chat";
    for (const q of questions) await send(q, use);           // a follow-up needs what was asked before it
  };

  const model = setup?.models.find((m) => m.id === settings.model);
  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <h1>Provider search agent</h1>
          {setup && <p>{number(setup.data.entries)} entries from {number(setup.data.directories)} health insurance directories</p>}
        </div>
        <nav aria-label="Views">{TABS.map(([id, name]) => <a key={id} href={"#/" + id} aria-current={tab === id || (tab === "questions" && id === "climbing") ? "page" : undefined}>{name}</a>)}</nav>
        <span className={"pill " + (model?.real ? "real" : "standin")} title={model?.about}>{model?.real ? model.name : "Chat: fixed rules, no real model"}</span>
      </header>
      {failed && <p className="banner bad">The page can't load its data: {failed}</p>}
      {setup && !setup.data.current && <p className="banner">The directories have changed since the search index was made. Answers come from the earlier index.</p>}
      {tab === "evals" ? <Evals open={openQuestion} /> : tab === "questions" && setup?.large ? <Questions /> : tab === "climbing" || tab === "questions" ? <Climbing open={openQuestion} /> : (
        <main className="split">
          <AgentPanel turns={turns} memory={memory} setup={setup} settings={settings} busy={busy} change={restart} />
          <ChatPanel turns={turns} busy={busy} send={(m) => send(m, settings)} restart={() => restart({ model: settings.model === "eval-rules" ? "stand-in" : settings.model })} evalRules={settings.model === "eval-rules"} show={setPage} />
        </main>
      )}
      {page && <PageDrawer shown={page} close={() => setPage(undefined)} />}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
