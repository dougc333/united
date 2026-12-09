import React, { useCallback, useEffect, useState } from "react";
import { Markdown } from "./MarkdownPage";

type Gate = "pending_review" | "approved" | "rejected" | "not_table";
type Item = { key: string; source: string; group: string; pdf: string; page: number; flag: "docling" | "pymupdf"; gate: Gate };
type Resp = { total: number; all: number; counts: Record<string, number>; groups: string[]; items: Item[]; md_root: string; md_root_exists: boolean };

const GATE_LABEL: Record<Gate, string> = { pending_review: "awaiting review", approved: "approved", rejected: "rejected", not_table: "not a table" };
const GATE_DOT: Record<Gate, string> = { pending_review: "bg-slate-300", approved: "bg-green-500", rejected: "bg-red-500", not_table: "bg-amber-500" };
const PAGE = 200;

// One table page from the Colab job: the rendered source page beside the Docling page.md.
export default function TablePagesPage() {
  const [gate, setGate] = useState<Gate | "all">("pending_review");
  const [group, setGroup] = useState("");
  const [flag, setFlag] = useState("");
  const [hasMd, setHasMd] = useState("");
  const [q, setQ] = useState("");
  const [data, setData] = useState<Resp | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [sel, setSel] = useState("");
  const [md, setMd] = useState<string | null>(null);
  const [mdMissing, setMdMissing] = useState("");
  const [raw, setRaw] = useState(false);
  const [err, setErr] = useState("");

  const query = (offset: number) => {
    const p = new URLSearchParams({ gate, group, flag, has_md: hasMd, q, offset: String(offset), limit: String(PAGE) });
    return fetch(`/api/table-pages?${p}`).then((r) => r.json() as Promise<Resp>);
  };
  const reload = useCallback(() => {
    query(0).then((d) => { setData(d); setItems(d.items); setErr(""); }).catch((e) => setErr(String(e)));
  }, [gate, group, flag, hasMd, q]);
  useEffect(() => { reload(); }, [reload]);

  const more = () => query(items.length).then((d) => setItems((a) => [...a, ...d.items]));
  const cur = items.find((i) => i.key === sel) ?? items[0];

  useEffect(() => {
    if (!cur) { setMd(null); setMdMissing(""); return; }
    setMd(null); setMdMissing("");
    fetch(`/api/table-page-md?source=${encodeURIComponent(cur.source)}&page=${cur.page}`)
      .then((r) => (r.ok ? r.json() : r.json().then((d) => Promise.reject(d.detail ?? String(r.status)))))
      .then((d) => setMd(d.md ?? ""))
      .catch((e) => { setMd(""); setMdMissing(String(e)); });
  }, [cur?.key]);

  const setGateFor = useCallback((item: Item, g: Gate) => {
    fetch("/api/table-page-gate", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ source: item.source, page: item.page, gate: g }) })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); })
      .then(() => {
        const idx = items.findIndex((x) => x.key === item.key);
        const next = items[idx + 1] ?? items[idx - 1];
        setItems((all) => (gate === "pending_review" && g !== "pending_review" ? all.filter((x) => x.key !== item.key) : all.map((x) => (x.key === item.key ? { ...x, gate: g } : x))));
        setData((d) => d && { ...d, counts: { ...d.counts, [item.gate]: (d.counts[item.gate] ?? 1) - 1, [g]: (d.counts[g] ?? 0) + 1 } });
        if (next) setSel(next.key);
      })
      .catch((e) => setErr(`Could not save: ${e}`));
  }, [items, gate]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = (e.target as HTMLElement)?.tagName;
      if (t === "INPUT" || t === "SELECT") return;
      const idx = cur ? items.findIndex((x) => x.key === cur.key) : -1;
      if (e.key === "ArrowDown" && items[idx + 1]) { e.preventDefault(); setSel(items[idx + 1].key); }
      else if (e.key === "ArrowUp" && items[idx - 1]) { e.preventDefault(); setSel(items[idx - 1].key); }
      else if (e.key === "a" && cur) setGateFor(cur, "approved");
      else if (e.key === "r" && cur) setGateFor(cur, "rejected");
      else if (e.key === "n" && cur) setGateFor(cur, "not_table");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const c = data?.counts ?? {};
  return (
    <div className="flex h-[calc(100vh-52px)] flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2 text-sm">
        <span className="font-bold">Table pages (Colab page.md)</span>
        <span className="text-slate-500">{data?.all ?? "…"} pages · {c.approved ?? 0} approved · {c.rejected ?? 0} rejected · {c.not_table ?? 0} not a table · {c.pending_review ?? (data ? data.all - (c.approved ?? 0) - (c.rejected ?? 0) - (c.not_table ?? 0) : 0)} awaiting</span>
        <select className="rounded border px-1 py-0.5" value={gate} onChange={(e) => setGate(e.target.value as Gate | "all")}>
          <option value="all">all</option><option value="pending_review">awaiting review</option><option value="approved">approved</option><option value="rejected">rejected</option><option value="not_table">not a table</option>
        </select>
        <select className="max-w-[14rem] rounded border px-1 py-0.5" value={group} onChange={(e) => setGroup(e.target.value)}>
          <option value="">all groups</option>{data?.groups.map((g) => <option key={g} value={g}>{g}</option>)}
        </select>
        <select className="rounded border px-1 py-0.5" value={flag} onChange={(e) => setFlag(e.target.value)} title="which engine found the table">
          <option value="">any engine</option><option value="docling">Docling found a table</option><option value="pymupdf">PyMuPDF only</option>
        </select>
        <select className="rounded border px-1 py-0.5" value={hasMd} onChange={(e) => setHasMd(e.target.value)}>
          <option value="">markdown: any</option><option value="yes">markdown pulled</option><option value="no">markdown missing</option>
        </select>
        <input className="rounded border px-2 py-0.5" placeholder="search PDF path" value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="text-xs text-slate-500">↑/↓ page · a approve · r reject · n not a table</span>
        {err && <span className="text-red-600">{err}</span>}
      </div>
      {data && !data.md_root_exists && (
        <div className="border-b border-amber-300 bg-amber-50 px-4 py-1 text-xs text-amber-800">
          No markdown folder at <code>{data.md_root}</code> yet. Pull it from the bucket: <code>gcloud storage rsync -r gs://…/md table-extraction/colab-md</code>. Page images still show.
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <aside className="w-72 shrink-0 overflow-y-auto border-r border-slate-200 bg-white">
          {items.map((i) => (
            <button key={i.key} onClick={() => setSel(i.key)} className={`flex w-full items-start gap-2 border-b border-slate-100 px-3 py-2 text-left hover:bg-slate-50 ${cur?.key === i.key ? "bg-blue-50" : ""}`}>
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${GATE_DOT[i.gate]}`} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{i.pdf} · p{i.page}</span>
                <span className="block truncate text-xs text-slate-500">{i.group.slice(0, 8)} · {i.flag === "docling" ? "Docling" : "PyMuPDF only"}</span>
              </span>
            </button>
          ))}
          {data && items.length < data.total && <button className="w-full p-3 text-sm text-blue-600" onClick={more}>Load more ({items.length} of {data.total})</button>}
          {data && !data.total && <div className="p-4 text-sm text-slate-500">Nothing matches.</div>}
        </aside>
        <main className="flex min-w-0 flex-1 flex-col">
          {cur ? (
            <>
              <div className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2">
                <div className="min-w-0 flex-1">
                  <div className="truncate font-semibold">{cur.pdf} · page {cur.page}</div>
                  <div className="truncate text-xs text-slate-500">{cur.group} · {cur.flag === "docling" ? "Docling found a table" : "PyMuPDF only (check for a false positive)"}</div>
                </div>
                <span className="text-sm text-slate-600">{GATE_LABEL[cur.gate]}</span>
                <button className="rounded bg-green-600 px-3 py-1 text-sm font-medium text-white hover:bg-green-700" onClick={() => setGateFor(cur, "approved")}>Approve</button>
                <button className="rounded bg-red-600 px-3 py-1 text-sm font-medium text-white hover:bg-red-700" onClick={() => setGateFor(cur, "rejected")}>Reject</button>
                <button className="rounded bg-amber-500 px-3 py-1 text-sm font-medium text-white hover:bg-amber-600" onClick={() => setGateFor(cur, "not_table")}>Not a table</button>
                <button className="rounded border px-3 py-1 text-sm disabled:opacity-40" disabled={cur.gate === "pending_review"} onClick={() => setGateFor(cur, "pending_review")}>Reset</button>
                <label className="flex items-center gap-1 text-xs text-slate-600"><input type="checkbox" checked={raw} onChange={(e) => setRaw(e.target.checked)} />raw</label>
                <a className="text-xs text-blue-600" target="_blank" rel="noreferrer" href={`/api/pdf?path=${encodeURIComponent(cur.source)}#page=${cur.page}`}>open PDF</a>
              </div>
              <div className="grid min-h-0 flex-1 grid-cols-2">
                <div className="min-h-0 overflow-auto border-r border-slate-200 bg-slate-200 p-2">
                  <img key={cur.key} alt={`${cur.pdf} page ${cur.page}`} className="mx-auto max-w-full bg-white shadow"
                       src={`/api/render?path=${encodeURIComponent(cur.source)}&page=${cur.page}&scale=1.8`} />
                </div>
                <div className="min-h-0 overflow-y-auto bg-white px-5 py-3">
                  {md === null ? <div className="text-slate-500">Loading…</div>
                    : mdMissing ? <div className="text-sm text-slate-500">{mdMissing}</div>
                    : raw ? <pre className="whitespace-pre-wrap break-words text-xs">{md}</pre> : <Markdown text={md} />}
                </div>
              </div>
            </>
          ) : <div className="p-6 text-slate-500">{data ? "Nothing matches the filters." : "Loading…"}</div>}
        </main>
      </div>
    </div>
  );
}
