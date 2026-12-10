import React, {useEffect, useMemo, useState, useRef } from "react";
import PageFixPanel from "../components/PageFixPanel";

type Item = { key: string; group: string; pdf: string; source: string; chars: number; gate: Gate; note: string };
type Gate = "pending_review" | "approved" | "rejected";
const GATE_LABEL: Record<Gate, string> = { pending_review: "awaiting review", approved: "approved", rejected: "rejected" };
const GATE_DOT: Record<Gate, string> = { pending_review: "bg-slate-300", approved: "bg-green-500", rejected: "bg-red-500" };

// Small markdown renderer for Docling output: headings, pipe tables, lists, paragraphs, **bold**, `code`, <!-- image -->.
function inline(s: string, k: string): React.ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? <strong key={`${k}${i}`}>{part.slice(2, -2)}</strong>
    : part.startsWith("`") && part.endsWith("`") && part.length > 2 ? <code key={`${k}${i}`} className="rounded bg-slate-100 px-1">{part.slice(1, -1)}</code>
    : part);
}
const cells = (line: string) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

export function Markdown({ text }: { text: string }) {
  const lines = text.split("\n");
  const out: React.ReactNode[] = [];
  let i = 0, n = 0;
  while (i < lines.length) {
    const ln = lines[i], t = ln.trim(), k = `b${n++}`;
    if (!t) { i++; continue; }
    if (/^<!--\s*image\s*-->$/.test(t)) { out.push(<div key={k} className="my-2 rounded border border-dashed border-slate-300 px-2 py-1 text-xs text-slate-400">[image]</div>); i++; continue; }
    const h = /^(#{1,6})\s+(.*)$/.exec(t);
    if (h) {
      const cls = ["text-xl font-bold", "text-lg font-bold", "text-base font-bold", "text-sm font-bold", "text-sm font-semibold", "text-xs font-semibold"][h[1].length - 1];
      out.push(<div key={k} className={`mt-4 mb-1 ${cls}`}>{inline(h[2], k)}</div>); i++; continue;
    }
    if (t.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) { if (!/^\|?[\s:|-]+\|?$/.test(lines[i].trim())) rows.push(cells(lines[i])); i++; }
      out.push(
        <div key={k} className="my-2 overflow-x-auto">
          <table className="border-collapse text-xs">
            <thead><tr>{rows[0]?.map((c, j) => <th key={j} className="border border-slate-300 bg-slate-100 px-2 py-1 text-left">{inline(c, `${k}h${j}`)}</th>)}</tr></thead>
            <tbody>{rows.slice(1).map((r, a) => <tr key={a}>{r.map((c, j) => <td key={j} className="border border-slate-200 px-2 py-1 align-top">{inline(c, `${k}${a}-${j}`)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^([-*]|\d+\.)\s+/.test(t)) {
      const items: string[] = [];
      while (i < lines.length && /^([-*]|\d+\.)\s+/.test(lines[i].trim())) { items.push(lines[i].trim().replace(/^([-*]|\d+\.)\s+/, "")); i++; }
      out.push(<ul key={k} className="my-1 list-disc pl-5 text-sm">{items.map((x, j) => <li key={j}>{inline(x, `${k}${j}`)}</li>)}</ul>);
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|\||([-*]|\d+\.)\s|<!--)/.test(lines[i].trim())) { para.push(lines[i].trim()); i++; }
    if (!para.length) { para.push(t); i++; }
    out.push(<p key={k} className="my-1 text-sm leading-relaxed">{inline(para.join(" "), k)}</p>);
  }
  return <div>{out}</div>;
}

export default function MarkdownPage() {
  const [items, setItems] = useState<Item[]>([]);
  const [err, setErr] = useState("");
  const [gate, setGate] = useState<Gate | "all">("pending_review");
  const [group, setGroup] = useState("all");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState("");
  const [md, setMd] = useState<string | null>(null);
  const [raw, setRaw] = useState(false);
  const [fixOpen, setFixOpen] = useState(false);
  const navRef = useRef<HTMLDivElement>(null);

  const load = () => fetch("/api/doc-markdown-list").then((r) => r.json()).then((d) => setItems(d.items)).catch((e) => setErr(String(e)));
  useEffect(() => { load(); }, []);

  const groups = useMemo(() => Array.from(new Set(items.map((i) => i.group))).sort(), [items]);
  const list = useMemo(() => items.filter((i) => (gate === "all" || i.gate === gate) && (group === "all" || i.group === group) && (!q || i.pdf.toLowerCase().includes(q.toLowerCase()))), [items, gate, group, q]);
  const cur = items.find((i) => i.key === sel) ?? list[0];

  useEffect(() => {
    if (!cur) { setMd(null); return; }
    setMd(null);
    fetch(`/api/doc-markdown?key=${encodeURIComponent(cur.key)}`).then((r) => r.json()).then((d) => setMd(d.md ?? "")).catch(() => setMd(""));
  }, [cur?.key]);

  useEffect(() => {
    if (!cur) return;
    const el = Array.from(navRef.current?.children ?? []).find((c) => (c as HTMLElement).dataset.key === cur.key) as HTMLElement | undefined;
    el?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [cur?.key]);

  const setGateFor = (item: Item, g: Gate) => {
    fetch("/api/doc-markdown-gate", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ key: item.key, gate: g }) })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); })
      .then(() => {
        const idx = list.findIndex((x) => x.key === item.key);
        const next = list[idx + 1] ?? list[idx - 1];
        setItems((all) => all.map((x) => (x.key === item.key ? { ...x, gate: g } : x)));
        if (g !== "pending_review" && gate === "pending_review" && next) setSel(next.key);   // move on to the next one awaiting review
      })
      .catch((e) => setErr(`Could not save: ${e}`));
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT" || (e.target as HTMLElement)?.tagName === "SELECT") return;
      const idx = cur ? list.findIndex((x) => x.key === cur.key) : -1;
      if (e.key === "ArrowDown" && list[idx + 1]) { e.preventDefault(); setSel(list[idx + 1].key); }
      else if (e.key === "ArrowUp" && list[idx - 1]) { e.preventDefault(); setSel(list[idx - 1].key); }
      else if (e.key === "a" && cur) setGateFor(cur, "approved");
      else if (e.key === "r" && cur) setGateFor(cur, "rejected");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const counts = useMemo(() => items.reduce<Record<string, number>>((a, i) => ({ ...a, [i.gate]: (a[i.gate] ?? 0) + 1 }), {}), [items]);

  return (
    <div className="flex h-[calc(100vh-52px)] flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2 text-sm">
        <span className="font-bold">Docling markdown review</span>
        <span className="text-slate-500">{items.length} PDFs · {counts.approved ?? 0} approved · {counts.rejected ?? 0} rejected · {counts.pending_review ?? 0} awaiting</span>
        <select className="rounded border px-1 py-0.5" value={gate} onChange={(e) => setGate(e.target.value as Gate | "all")}>
          <option value="all">all</option><option value="pending_review">awaiting review</option><option value="approved">approved</option><option value="rejected">rejected</option>
        </select>
        <select className="max-w-[16rem] rounded border px-1 py-0.5" value={group} onChange={(e) => setGroup(e.target.value)}>
          <option value="all">all groups</option>{groups.map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
        <input className="rounded border px-2 py-0.5" placeholder="search PDF name" value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="text-xs text-slate-500">↑/↓ document · a approve · r reject</span>
        {err && <span className="text-red-600">{err}</span>}
      </div>
      <div className="flex min-h-0 flex-1 flex-col">
        <nav className="flex shrink-0 items-stretch border-b border-slate-200 bg-white" aria-label="document navigator">
          <div className="flex shrink-0 items-center gap-1 border-r border-slate-200 px-2 text-xs text-slate-600">
            <button className="rounded border px-2 py-1 disabled:opacity-40" disabled={!cur || list.findIndex((x) => x.key === cur.key) <= 0} onClick={() => { const i = list.findIndex((x) => x.key === cur?.key); if (list[i - 1]) setSel(list[i - 1].key); }} title="previous document (↑)">‹</button>
            <span className="min-w-[5.5rem] text-center">{cur && list.some((x) => x.key === cur.key) ? `${list.findIndex((x) => x.key === cur.key) + 1} of ${list.length}` : `${list.length} docs`}</span>
            <button className="rounded border px-2 py-1 disabled:opacity-40" disabled={!cur || list.findIndex((x) => x.key === cur.key) >= list.length - 1} onClick={() => { const i = list.findIndex((x) => x.key === cur?.key); if (list[i + 1]) setSel(list[i + 1].key); }} title="next document (↓)">›</button>
          </div>
          <div ref={navRef} className="flex min-w-0 flex-1 overflow-x-auto">
            {list.map((i) => (
              <button key={i.key} data-key={i.key} onClick={() => setSel(i.key)} className={`flex w-56 shrink-0 items-start gap-2 border-r border-slate-100 px-3 py-1.5 text-left hover:bg-slate-50 ${cur?.key === i.key ? "bg-blue-50 shadow-[inset_0_-2px_0_#2563eb]" : ""}`}>
                <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${GATE_DOT[i.gate]}`} />
                <span className="min-w-0"><span className="block truncate text-sm font-medium">{i.pdf}</span><span className="block truncate text-xs text-slate-500">{i.group.slice(0, 8)} · {Math.round(i.chars / 1000)}k chars</span></span>
              </button>
            ))}
            {!list.length && <div className="p-3 text-sm text-slate-500">Nothing matches.</div>}
          </div>
        </nav>
        <main className="flex min-h-0 min-w-0 flex-1 flex-col">
          {cur ? (
            <>
              <div className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2">
                <div className="min-w-0 flex-1"><div className="truncate font-semibold">{cur.pdf}</div><div className="truncate text-xs text-slate-500">{cur.group}</div></div>
                <span className="text-sm text-slate-600">{GATE_LABEL[cur.gate]}</span>
                <button className="rounded bg-green-600 px-3 py-1 text-sm font-medium text-white hover:bg-green-700" onClick={() => setGateFor(cur, "approved")}>Approve</button>
                <button className="rounded bg-red-600 px-3 py-1 text-sm font-medium text-white hover:bg-red-700" onClick={() => setGateFor(cur, "rejected")}>Reject</button>
                <button className="rounded border px-3 py-1 text-sm disabled:opacity-40" disabled={cur.gate === "pending_review"} onClick={() => setGateFor(cur, "pending_review")}>Reset</button>
                <button className={`rounded border px-3 py-1 text-sm font-medium ${fixOpen ? "bg-purple-600 text-white" : "border-purple-600 text-purple-700"}`} disabled={!cur.source} onClick={() => setFixOpen(!fixOpen)} title="fix a page: draw a box and re-run Docling, or correct the page HTML with the model loop">{fixOpen ? "Back to markdown" : "Fix a page"}</button>
                <label className="flex items-center gap-1 text-xs text-slate-600"><input type="checkbox" checked={raw} onChange={(e) => setRaw(e.target.checked)} />raw</label>
                {cur.source && <a className="text-xs text-blue-600" target="_blank" rel="noreferrer" href={`/api/pdf?path=${encodeURIComponent(cur.source)}`}>open PDF</a>}
              </div>
              {fixOpen && cur.source ? <div className="min-h-0 flex-1"><PageFixPanel source={cur.source} renderMd={(m) => <Markdown text={m} />} /></div> : (
              <div className="grid min-h-0 flex-1 grid-cols-2">
                <div className="min-h-0 border-r border-slate-200 bg-slate-200">
                  {cur.source ? <iframe key={cur.key} title="pdf" className="h-full w-full" src={`/api/pdf?path=${encodeURIComponent(cur.source)}`} /> : <div className="p-4 text-sm text-slate-500">Source PDF not found.</div>}
                </div>
                <div className="min-h-0 overflow-y-auto bg-white px-5 py-3">
                  {md === null ? <div className="text-slate-500">Loading…</div> : raw ? <pre className="whitespace-pre-wrap break-words text-xs">{md}</pre> : <Markdown text={md} />}
                </div>
              </div>)}
            </>
          ) : <div className="p-6 text-slate-500">{items.length ? "Nothing matches the filters." : "Loading…"}</div>}
        </main>
      </div>
    </div>
  );
}
