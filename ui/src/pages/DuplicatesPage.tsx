import React, { useEffect, useMemo, useState } from "react";
import { apiGet, apiPut } from "../api/client";
import BoxReview from "../components/BoxReview";
import { ComparePanes, shortPath } from "../components/DocScroller";
import StatusBadge from "../components/StatusBadge";
import type { DupData, ExactGroup, SplitBoxes, SplitCase, SplitMember, Verdict } from "../types";

const VERDICT_LABELS: Record<Verdict, string> = { same: "Same", different: "Different", unsure: "Unsure" };

function ExactDetail({ g }: { g: ExactGroup }) {
  const canon = g.members.find((m) => m.canonical) ?? g.members[0];
  const [selected, setSelected] = useState<string>(canon.path);

  useEffect(() => {
    setSelected(g.members.find((m) => !m.canonical)?.path ?? canon.path);
  }, [g.key]);

  return (
    <div className="space-y-3">
      <div className="max-h-44 overflow-y-auto rounded border border-slate-200 bg-white">
        {g.members.map((m) => (
          <div
            key={m.path}
            onClick={() => setSelected(m.path)}
            className={`cursor-pointer border-b border-slate-100 px-3 py-1.5 text-xs ${
              selected === m.path ? "bg-blue-50 font-medium text-blue-900" : "hover:bg-slate-50"
            }`}
          >
            {m.canonical && <span className="mr-1.5 font-bold text-emerald-700">canonical</span>}
            {shortPath(m.path)} <span className="ml-1 text-slate-400">{m.signals}</span>
          </div>
        ))}
      </div>
      <ComparePanes
        key={g.key + selected}
        a={{ path: canon.path, title: "canonical" }}
        b={selected !== canon.path ? { path: selected, title: "selected" } : undefined}
      />
    </div>
  );
}

function SplitDetail({ c, boxes }: { c: SplitCase; boxes: SplitBoxes }) {
  const boxesOf = (m: SplitMember) => boxes[String(c.case)]?.[m.path]?.boxes ?? [];
  const whole = c.members.filter((m) => m.pieces === 1);
  const parts = c.members.filter((m) => m.pieces > 1);
  const [left, setLeft] = useState<SplitMember | null>(null);
  const [right, setRight] = useState<SplitMember | null>(null);
  const [mode, setMode] = useState<"boxes" | "compare">("boxes");

  useEffect(() => {
    setLeft(whole[0] ?? null);
    setRight(parts[0] ?? null);
  }, [c.key]);

  const openInCompare = (m: SplitMember) => {
    if (m.pieces === 1) setLeft(m);
    else setRight(m);
    setMode("compare");
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-xs">
        <button
          className={`rounded border px-3 py-1 font-medium ${mode === "boxes" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white"}`}
          onClick={() => setMode("boxes")}
        >
          Box review
        </button>
        <button
          className={`rounded border px-3 py-1 font-medium ${mode === "compare" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white"}`}
          onClick={() => setMode("compare")}
        >
          Compare two PDFs page by page
        </button>
      </div>

      {mode === "boxes" ? (
        <BoxReview c={c} boxes={boxes} onOpen={openInCompare} />
      ) : (
        <div className="space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {[
              { title: `Whole on one page (${whole.length})`, rows: whole, cur: left, set: setLeft },
              { title: `Split across pages (${parts.length})`, rows: parts, cur: right, set: setRight },
            ].map((col) => (
              <div key={col.title} className="space-y-1">
                <div className="text-xs font-semibold text-slate-700">{col.title}</div>
                <div className="max-h-36 overflow-y-auto rounded border border-slate-200 bg-white">
                  {col.rows.map((m) => (
                    <div
                      key={m.path}
                      onClick={() => col.set(m)}
                      className={`cursor-pointer border-b border-slate-100 px-3 py-1 text-xs ${
                        col.cur?.path === m.path ? "bg-blue-50 font-medium text-blue-900" : "hover:bg-slate-50"
                      }`}
                    >
                      {shortPath(m.path)} · p{m.first}
                      {m.last !== m.first ? `–${m.last}` : ""}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
          {left && right && (
            <ComparePanes
              key={left.path + right.path}
              a={{ path: left.path, title: `whole · p${left.first}`, boxes: boxesOf(left) }}
              b={{ path: right.path, title: `split · p${right.first}–${right.last}`, boxes: boxesOf(right) }}
              startA={left.first}
              startB={right.first}
            />
          )}
        </div>
      )}
    </div>
  );
}

export default function DuplicatesPage({ initialGroup = "" }: { initialGroup?: string }) {
  const [data, setData] = useState<DupData>({ exact: [], split: [], decisions: {} });
  const [boxes, setBoxes] = useState<SplitBoxes>({});
  const [tab, setTab] = useState<"split" | "exact">(initialGroup ? "exact" : "split");
  const [signal, setSignal] = useState("all");
  const [grp, setGrp] = useState(initialGroup || "all");
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [curKey, setCurKey] = useState<string | null>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    apiGet<DupData>("/api/dups").then(setData).catch(() => {});
    apiGet<SplitBoxes>("/api/split-boxes").then(setBoxes).catch(() => {});
  }, []);

  const rows = useMemo(() => {
    let list: (ExactGroup | SplitCase)[] = tab === "exact" ? data.exact : data.split;
    if (tab === "exact") {
      list = (list as ExactGroup[])
        .filter((g) => (signal === "all" || g.signals === signal) && (grp === "all" || g.group === grp))
        .sort((a, b) => a.group.localeCompare(b.group) || b.size - a.size);
    }
    if (onlyOpen) list = list.filter((item) => !data.decisions[item.key]);
    return list;
  }, [data, tab, signal, grp, onlyOpen]);

  useEffect(() => {
    setCurKey(rows[0]?.key ?? null);
  }, [tab, signal, grp, onlyOpen, data.exact.length]);

  const item = rows.find((r) => r.key === curKey);
  const decision = item ? data.decisions[item.key] : undefined;

  useEffect(() => setNote(decision?.note ?? ""), [curKey]);

  const groupCounts = useMemo(() => {
    const map: Record<string, { n: number; pdfs: number }> = {};
    for (const g of data.exact) {
      map[g.group] = map[g.group] ?? { n: 0, pdfs: 0 };
      map[g.group].n += 1;
      map[g.group].pdfs += g.size;
    }
    return map;
  }, [data.exact]);

  const signals = useMemo(() => ["all", ...new Set(data.exact.map((g) => g.signals))], [data.exact]);

  const saveDecision = (verdict: Verdict | null) => {
    if (!item) return;
    apiPut("/api/dup-decision", { key: item.key, verdict, note }).then(() => {
      setData((prev) => {
        const next = { ...prev.decisions };
        if (verdict) next[item.key] = { verdict, note };
        else delete next[item.key];
        return { ...prev, decisions: next };
      });
    });
  };

  return (
    <div className="flex h-[calc(100vh-52px)] flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-slate-100 px-4 py-2 text-sm">
        <button
          className={`rounded border px-3 py-1 text-xs font-medium ${tab === "split" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white"}`}
          onClick={() => setTab("split")}
        >
          Split tables ({data.split.length})
        </button>
        <button
          className={`rounded border px-3 py-1 text-xs font-medium ${tab === "exact" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white"}`}
          onClick={() => setTab("exact")}
        >
          Duplicate groups ({data.exact.length})
        </button>
        {tab === "exact" && (
          <>
            <select className="rounded border border-slate-300 bg-white px-2 py-1 text-xs" value={signal} onChange={(e) => setSignal(e.target.value)}>
              {signals.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
            <select className="rounded border border-slate-300 bg-white px-2 py-1 text-xs" value={grp} onChange={(e) => setGrp(e.target.value)}>
              <option value="all">all groups</option>
              {Object.entries(groupCounts)
                .sort(([a], [b]) => a.localeCompare(b))
                .map(([g, c]) => (
                  <option key={g} value={g}>
                    {g.replace(/^group-/, "")} — {c.n} groups, {c.pdfs} PDFs
                  </option>
                ))}
            </select>
          </>
        )}
        <label className="flex items-center gap-1.5 text-xs text-slate-700">
          <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} />
          not reviewed yet
        </label>
        <span className="ml-auto text-xs text-slate-500">
          {rows.length} shown · {Object.keys(data.decisions).length} reviewed (`dedup/decisions.json`)
        </span>
      </div>

      <div className="flex min-h-0 flex-1">
        <aside className="w-80 flex-none overflow-y-auto border-r border-slate-200 bg-white">
          {rows.map((r, i) => {
            const dec = data.decisions[r.key];
            const isExact = tab === "exact";
            const eg = r as ExactGroup;
            const sc = r as SplitCase;
            const showGroupHeader = isExact && (i === 0 || (rows[i - 1] as ExactGroup).group !== eg.group);
            return (
              <React.Fragment key={r.key}>
                {showGroupHeader && (
                  <div className="sticky top-0 border-b border-slate-200 bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
                    {eg.group.replace(/^group-/, "")}{" "}
                    <span className="font-normal text-slate-500">
                      ({groupCounts[eg.group].n} groups · {groupCounts[eg.group].pdfs} PDFs)
                    </span>
                  </div>
                )}
                <div
                  onClick={() => setCurKey(r.key)}
                  className={`flex cursor-pointer items-center justify-between gap-2 border-b border-slate-100 px-3 py-2 text-xs ${
                    curKey === r.key ? "bg-blue-50 font-medium text-blue-900" : "hover:bg-slate-50"
                  }`}
                >
                  <span className="truncate">
                    {isExact
                      ? `#${eg.dup_id} · ${eg.size} PDFs (${eg.signals})`
                      : `case ${sc.case} · ${sc.table_rows}-row · ${sc.members.length} PDFs (${sc.whole}w/${sc.split}s)`}
                  </span>
                  {dec && (
                    <StatusBadge tone={dec.verdict === "same" ? "success" : dec.verdict === "different" ? "danger" : "warning"}>
                      {VERDICT_LABELS[dec.verdict]}
                    </StatusBadge>
                  )}
                </div>
              </React.Fragment>
            );
          })}
        </aside>

        <section className="min-w-0 flex-1 overflow-y-auto p-4">
          {item ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-2.5 text-xs">
                <span className="font-semibold text-slate-900">
                  {tab === "exact"
                    ? `${(item as ExactGroup).group} · group ${(item as ExactGroup).dup_id} · ${(item as ExactGroup).signals}`
                    : `case ${(item as SplitCase).case}: ${(item as SplitCase).table_rows}-row table (${(item as SplitCase).whole} whole / ${(item as SplitCase).split} split)`}
                </span>
                {(["same", "different", "unsure"] as Verdict[]).map((v) => (
                  <button
                    key={v}
                    onClick={() => saveDecision(v)}
                    className={`rounded border px-2.5 py-1 font-medium ${
                      decision?.verdict === v
                        ? "border-emerald-700 bg-emerald-700 text-white"
                        : "border-slate-300 bg-white hover:bg-slate-50"
                    }`}
                  >
                    {v === "same" ? (tab === "exact" ? "Duplicate" : "Same table") : v === "different" ? (tab === "exact" ? "Not duplicate" : "Different") : "Unsure"}
                  </button>
                ))}
                <button className="rounded border border-slate-300 bg-white px-2 py-1 disabled:opacity-40" onClick={() => saveDecision(null)} disabled={!decision}>
                  clear
                </button>
                <input
                  className="min-w-[160px] flex-1 rounded border border-slate-300 px-2 py-1"
                  placeholder="note"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
              </div>

              {tab === "exact" ? <ExactDetail g={item as ExactGroup} /> : <SplitDetail c={item as SplitCase} boxes={boxes} />}
            </div>
          ) : (
            <div className="p-8 text-center text-sm text-slate-500">Nothing to show.</div>
          )}
        </section>
      </div>
    </div>
  );
}
