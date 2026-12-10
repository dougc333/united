import React, { useCallback, useEffect, useState } from "react";

type Label = "pending" | "chart" | "diagram" | "illustration" | "not_figure";
type Metrics = { n_img: number; img_frac: number; img_w: number; img_h: number; n_geha_img: number; n_draw: number; n_rect: number; n_line: number; n_curve: number; draw_frac: number };
type Item = { key: string; source: string; pdf: string; host: string; page: number; rule: "raster" | "vector"; sample: boolean; m: Metrics; label: Label };
type Resp = { total: number; all: number; counts: Record<string, number>; by_rule: Record<string, number>; items: Item[]; detection_exists: boolean };

const LABEL_TEXT: Record<Label, string> = { pending: "awaiting review", chart: "chart (data)", diagram: "diagram / infographic", illustration: "illustration / photo", not_figure: "not a figure" };
const DOT: Record<Label, string> = { pending: "bg-slate-300", chart: "bg-green-500", diagram: "bg-blue-500", illustration: "bg-purple-500", not_figure: "bg-red-500" };
const PAGE = 200;

// Candidate figure pages from src/figures/detect_figures.py: the source page, the detector's numbers, and a label to save.
export default function FigurePagesPage() {
  const [label, setLabel] = useState<Label | "all">("pending");
  const [rule, setRule] = useState("");
  const [sample, setSample] = useState("");
  const [q, setQ] = useState("");
  const [data, setData] = useState<Resp | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [sel, setSel] = useState("");
  const [err, setErr] = useState("");

  const query = (offset: number) => {
    const p = new URLSearchParams({ label, rule, sample, q, offset: String(offset), limit: String(PAGE) });
    return fetch(`/api/figure-pages?${p}`).then((r) => r.json() as Promise<Resp>);
  };
  const reload = useCallback(() => {
    query(0).then((d) => { setData(d); setItems(d.items); setErr(""); }).catch((e) => setErr(String(e)));
  }, [label, rule, sample, q]);
  useEffect(() => { reload(); }, [reload]);

  const more = () => query(items.length).then((d) => setItems((a) => [...a, ...d.items]));
  const cur = items.find((i) => i.key === sel) ?? items[0];

  const setLabelFor = useCallback((item: Item, l: Label) => {
    fetch("/api/figure-page-label", { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ source: item.source, page: item.page, label: l }) })
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); })
      .then(() => {
        const idx = items.findIndex((x) => x.key === item.key);
        const next = items[idx + 1] ?? items[idx - 1];
        setItems((all) => (label === "pending" && l !== "pending" ? all.filter((x) => x.key !== item.key) : all.map((x) => (x.key === item.key ? { ...x, label: l } : x))));
        setData((d) => d && { ...d, counts: { ...d.counts, [item.label]: (d.counts[item.label] ?? 1) - 1, [l]: (d.counts[l] ?? 0) + 1 } });
        if (next) setSel(next.key);
      })
      .catch((e) => setErr(`Could not save: ${e}`));
  }, [items, label]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = (e.target as HTMLElement)?.tagName;
      if (t === "INPUT" || t === "SELECT") return;
      const idx = cur ? items.findIndex((x) => x.key === cur.key) : -1;
      if (e.key === "ArrowDown" && items[idx + 1]) { e.preventDefault(); setSel(items[idx + 1].key); }
      else if (e.key === "ArrowUp" && items[idx - 1]) { e.preventDefault(); setSel(items[idx - 1].key); }
      else if (e.key === "c" && cur) setLabelFor(cur, "chart");
      else if (e.key === "d" && cur) setLabelFor(cur, "diagram");
      else if (e.key === "i" && cur) setLabelFor(cur, "illustration");
      else if (e.key === "n" && cur) setLabelFor(cur, "not_figure");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const c = data?.counts ?? {};
  const done = (c.chart ?? 0) + (c.diagram ?? 0) + (c.illustration ?? 0) + (c.not_figure ?? 0);
  return (
    <div className="flex h-[calc(100vh-52px)] flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2 text-sm">
        <span className="font-bold">Figure pages (detector candidates)</span>
        <span className="text-slate-500">{data?.all ?? "…"} candidates ({data?.by_rule.raster ?? 0} raster, {data?.by_rule.vector ?? 0} vector) · {done} labelled · {c.chart ?? 0} chart · {c.diagram ?? 0} diagram · {c.illustration ?? 0} illustration · {c.not_figure ?? 0} not a figure</span>
        <select className="rounded border px-1 py-0.5" value={label} onChange={(e) => setLabel(e.target.value as Label | "all")}>
          <option value="all">all</option><option value="pending">awaiting review</option><option value="chart">chart</option><option value="diagram">diagram</option><option value="illustration">illustration</option><option value="not_figure">not a figure</option>
        </select>
        <select className="rounded border px-1 py-0.5" value={rule} onChange={(e) => setRule(e.target.value)} title="which detector rule flagged the page">
          <option value="">any rule</option><option value="raster">embedded image (geha rule)</option><option value="vector">vector drawing only</option>
        </select>
        <select className="rounded border px-1 py-0.5" value={sample} onChange={(e) => setSample(e.target.value)}>
          <option value="">whole set</option><option value="yes">200-page sample</option>
        </select>
        <input className="rounded border px-2 py-0.5" placeholder="search PDF path" value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="text-xs text-slate-500">↑/↓ page · c chart · d diagram · i illustration · n not a figure</span>
        {err && <span className="text-red-600">{err}</span>}
      </div>
      {data && !data.detection_exists && (
        <div className="border-b border-amber-300 bg-amber-50 px-4 py-1 text-xs text-amber-800">
          No detection output yet. Run <code>bin/py src/figures/detect_figures.py</code> to create <code>table-extraction/figure-detection.jsonl</code>.
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <aside className="w-72 shrink-0 overflow-y-auto border-r border-slate-200 bg-white">
          {items.map((i) => (
            <button key={i.key} onClick={() => setSel(i.key)} className={`flex w-full items-start gap-2 border-b border-slate-100 px-3 py-2 text-left hover:bg-slate-50 ${cur?.key === i.key ? "bg-blue-50" : ""}`}>
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${DOT[i.label]}`} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{i.pdf} · p{i.page}</span>
                <span className="block truncate text-xs text-slate-500">{i.host} · {i.rule === "raster" ? "embedded image" : "vector only"}</span>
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
                  <div className="truncate text-xs text-slate-500">{cur.source}</div>
                </div>
                <span className="text-sm text-slate-600">{LABEL_TEXT[cur.label]}</span>
                <button className="rounded bg-green-600 px-3 py-1 text-sm font-medium text-white hover:bg-green-700" onClick={() => setLabelFor(cur, "chart")}>Chart</button>
                <button className="rounded bg-blue-600 px-3 py-1 text-sm font-medium text-white hover:bg-blue-700" onClick={() => setLabelFor(cur, "diagram")}>Diagram</button>
                <button className="rounded bg-purple-600 px-3 py-1 text-sm font-medium text-white hover:bg-purple-700" onClick={() => setLabelFor(cur, "illustration")}>Illustration</button>
                <button className="rounded bg-red-600 px-3 py-1 text-sm font-medium text-white hover:bg-red-700" onClick={() => setLabelFor(cur, "not_figure")}>Not a figure</button>
                <button className="rounded border px-3 py-1 text-sm disabled:opacity-40" disabled={cur.label === "pending"} onClick={() => setLabelFor(cur, "pending")}>Reset</button>
                <a className="text-xs text-blue-600" target="_blank" rel="noreferrer" href={`/api/pdf?path=${encodeURIComponent(cur.source)}#page=${cur.page}`}>open PDF</a>
              </div>
              <div className="grid min-h-0 flex-1 grid-cols-[1fr_16rem]">
                <div className="min-h-0 overflow-auto border-r border-slate-200 bg-slate-200 p-2">
                  <img key={cur.key} alt={`${cur.pdf} page ${cur.page}`} className="mx-auto max-w-full bg-white shadow"
                       src={`/api/render?path=${encodeURIComponent(cur.source)}&page=${cur.page}&scale=1.8`} />
                </div>
                <div className="min-h-0 overflow-y-auto bg-white px-4 py-3 text-sm">
                  <div className="mb-2 font-semibold">Detector numbers</div>
                  <table className="w-full text-xs"><tbody>
                    {([
                      ["rule", cur.rule === "raster" ? "embedded image" : "vector only"],
                      ["images on page", cur.m.n_img],
                      ["largest image, % of page", `${Math.round((cur.m.img_frac ?? 0) * 100)}%`],
                      ["largest image w × h", `${Math.round((cur.m.img_w ?? 0) * 100)}% × ${Math.round((cur.m.img_h ?? 0) * 100)}%`],
                      ["images passing geha rule", cur.m.n_geha_img],
                      ["vector items", cur.m.n_draw],
                      ["rects / lines / curves", `${cur.m.n_rect} / ${cur.m.n_line} / ${cur.m.n_curve}`],
                      ["drawing area, % of page", `${Math.round((cur.m.draw_frac ?? 0) * 100)}%`],
                    ] as [string, React.ReactNode][]).map(([k, v]) => (
                      <tr key={k} className="border-b border-slate-100"><td className="py-1 pr-2 text-slate-500">{k}</td><td className="py-1 text-right">{v}</td></tr>
                    ))}
                  </tbody></table>
                  <p className="mt-3 text-xs text-slate-500">Chart: plotted data (bars, lines, pies). Diagram: process steps, infographic, org chart. Illustration: photo, artwork, decorative graphic. Not a figure: directory listings, forms, ruled tables, text.</p>
                </div>
              </div>
            </>
          ) : <div className="p-6 text-slate-500">{data ? "Nothing matches the filters." : "Loading…"}</div>}
        </main>
      </div>
    </div>
  );
}
