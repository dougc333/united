import React, { useEffect, useMemo, useRef, useState } from "react";
import { apiGet, apiPut } from "../api/client";
import BoxEditor from "../components/BoxEditor";
import { shortPath } from "../components/DocScroller";
import StatusBadge from "../components/StatusBadge";
import type { EditableBox, EditorTool, GoldRecord, GoldSeedItem } from "../types";

const withIds = (bs: GoldSeedItem["engine_boxes"]): EditableBox[] =>
  bs.map((b, i) => ({ id: "e" + i, bbox: [...b.bbox] as EditableBox["bbox"], table_bottom: b.table_bottom }));

const sameBoxes = (a: EditableBox[], b: EditableBox[]) =>
  a.length === b.length &&
  a.every(
    (x, i) =>
      x.bbox.every((v, k) => Math.abs(v - b[i].bbox[k]) < 0.5) &&
      Math.abs((x.table_bottom ?? x.bbox[3]) - (b[i].table_bottom ?? b[i].bbox[3])) < 0.5
  );

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

export default function GoldPage() {
  const [items, setItems] = useState<GoldSeedItem[]>([]);
  const [gold, setGold] = useState<Record<string, GoldRecord>>({});
  const [idx, setIdx] = useState(0);
  const [boxes, setBoxes] = useState<EditableBox[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [tool, setTool] = useState<EditorTool>("select");
  const [note, setNote] = useState("");
  const [onlyTodo, setOnlyTodo] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    apiGet<{ items: GoldSeedItem[]; gold: Record<string, GoldRecord> }>("/api/gold")
      .then((d) => {
        setItems(d.items);
        setGold(d.gold);
      })
      .catch((e) => setErr(String(e)));
  }, []);

  const list = useMemo(() => items.filter((it) => !onlyTodo || !gold[it.id]), [items, gold, onlyTodo]);
  const cur = list[Math.min(idx, list.length - 1)];
  const engine = useMemo(() => (cur ? withIds(cur.engine_boxes) : []), [cur?.id]);

  useEffect(() => {
    if (!cur) return;
    const saved = gold[cur.id];
    setBoxes(saved ? saved.boxes.map((b) => ({ ...b })) : withIds(cur.engine_boxes));
    setNote(saved?.note ?? "");
    setSelected(null);
    setTool("select");
  }, [cur?.id]);

  const dirty = Boolean(cur && !sameBoxes(boxes, gold[cur.id]?.boxes ?? engine));
  const go = (delta: number) => setIdx((v) => clamp(v + delta, 0, Math.max(list.length - 1, 0)));

  const save = (forced?: "unsure" | "no_table" | null) => {
    if (!cur) return;
    const status =
      forced === null ? null : forced ?? (boxes.length === 0 ? "no_table" : sameBoxes(boxes, engine) ? "confirmed" : "edited");
    if (status === "no_table") {
      setBoxes([]);
      setSelected(null);
    }
    apiPut("/api/gold-item", {
      pdf: cur.pdf,
      page: cur.page,
      status,
      boxes: status === "no_table" ? [] : boxes,
      engine_boxes: cur.engine_boxes,
      note,
    })
      .then(() => {
        setErr("");
        setGold((prev) => {
          const next = { ...prev };
          if (status) next[cur.id] = { status, boxes: status === "no_table" ? [] : boxes, note };
          else delete next[cur.id];
          return next;
        });
        if (status && !onlyTodo) go(1);
      })
      .catch((e) => setErr(`not saved: ${e instanceof Error ? e.message : String(e)}`));
  };

  const delSelected = () => {
    if (!selected) return;
    setBoxes((prev) => prev.filter((b) => b.id !== selected));
    setSelected(null);
  };

  const nudge = (dx: number, dy: number) => {
    if (!selected) return;
    setBoxes((prev) =>
      prev.map((b) =>
        b.id !== selected
          ? b
          : {
              ...b,
              bbox: [b.bbox[0] + dx, b.bbox[1] + dy, b.bbox[2] + dx, b.bbox[3] + dy],
              table_bottom: b.table_bottom === undefined ? undefined : b.table_bottom + dy,
            }
      )
    );
  };

  const actionsRef = useRef({ save, delSelected, nudge, go });
  actionsRef.current = { save, delSelected, nudge, go };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      const step = e.shiftKey ? 5 : 1;
      if (e.key === "s") actionsRef.current.save();
      else if (e.key === "n") actionsRef.current.save("no_table");
      else if (e.key === "u") actionsRef.current.save("unsure");
      else if (e.key === "d") setTool("draw");
      else if (e.key === "v") setTool("select");
      else if (e.key === "Delete" || e.key === "Backspace") {
        e.preventDefault();
        actionsRef.current.delSelected();
      } else if (e.key === "j") actionsRef.current.go(1);
      else if (e.key === "k") actionsRef.current.go(-1);
      else if (e.key === "ArrowLeft") {
        e.preventDefault();
        actionsRef.current.nudge(-step, 0);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        actionsRef.current.nudge(step, 0);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        actionsRef.current.nudge(0, -step);
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        actionsRef.current.nudge(0, step);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const countStatus = (s: GoldRecord["status"]) => Object.values(gold).filter((g) => g.status === s).length;

  return (
    <div className="flex h-[calc(100vh-52px)] flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-slate-100 px-4 py-2 text-sm">
        <span className="font-semibold text-slate-900">Gold Boxes</span>
        <label className="flex items-center gap-1.5 text-slate-700">
          <input
            type="checkbox"
            checked={onlyTodo}
            onChange={(e) => {
              setOnlyTodo(e.target.checked);
              setIdx(0);
            }}
          />
          Not reviewed yet
        </label>
        <span className="ml-auto text-xs text-slate-600">
          {Object.keys(gold).length}/{items.length} saved · {countStatus("confirmed")} confirmed · {countStatus("edited")} edited ·{" "}
          {countStatus("no_table")} no table · {countStatus("unsure")} unsure (`dedup/gold-boxes.json`)
        </span>
      </div>

      {err && <div className="border-b border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">{err}</div>}

      <div className="flex min-h-0 flex-1">
        <aside className="w-80 flex-none overflow-y-auto border-r border-slate-200 bg-white">
          {list.map((it, k) => {
            const saved = gold[it.id];
            const isCur = cur?.id === it.id;
            return (
              <div
                key={it.id}
                onClick={() => setIdx(k)}
                className={`flex cursor-pointer items-center justify-between gap-2 border-b border-slate-100 px-3 py-2 text-xs ${
                  isCur ? "bg-blue-50 font-medium text-blue-900" : "hover:bg-slate-50"
                }`}
              >
                <span className="truncate">
                  {it.layout ?? (it.case != null ? `case ${it.case}` : it.kind)} · {shortPath(it.pdf).split("/").pop()} · p{it.page}
                </span>
                <span className="flex flex-none items-center gap-1">
                  {it.split && (
                    <StatusBadge tone={it.split === "holdout" ? "warning" : "neutral"}>{it.split}</StatusBadge>
                  )}
                  {saved && (
                    <StatusBadge tone={saved.status === "unsure" ? "warning" : saved.status === "edited" ? "danger" : "success"}>
                      {saved.status.replace("_", " ")}
                    </StatusBadge>
                  )}
                </span>
              </div>
            );
          })}
        </aside>

        <section className="min-w-0 flex-1 overflow-y-auto p-4">
          {cur ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-semibold">
                  {Math.min(idx, list.length - 1) + 1} / {list.length}
                </span>
                {cur.layout && <StatusBadge tone="info">{cur.layout}</StatusBadge>}
                {cur.split && <StatusBadge tone={cur.split === "holdout" ? "warning" : "neutral"}>{cur.split}</StatusBadge>}
                <span className="text-slate-600">
                  {cur.engine_boxes.length ? `${cur.engine_boxes.length} detected box(es)` : "no detected box — save as no table or draw one"}
                </span>
                <code className="text-xs text-slate-500">
                  {shortPath(cur.pdf)} · p{cur.page}
                </code>
              </div>

              <div className="flex flex-wrap items-center gap-2 text-xs">
                <button
                  className={`rounded border px-2.5 py-1 font-medium ${tool === "select" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white"}`}
                  onClick={() => setTool("select")}
                >
                  Select / move (v)
                </button>
                <button
                  className={`rounded border px-2.5 py-1 font-medium ${tool === "draw" ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300 bg-white"}`}
                  onClick={() => setTool("draw")}
                >
                  Draw box (d)
                </button>
                <button className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40" onClick={delSelected} disabled={!selected}>
                  Delete box (Del)
                </button>
                <button
                  className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40"
                  onClick={() => {
                    setBoxes([]);
                    setSelected(null);
                  }}
                  disabled={boxes.length === 0}
                >
                  Clear all boxes
                </button>
                <button
                  className="rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40"
                  onClick={() => {
                    setBoxes(withIds(cur.engine_boxes));
                    setSelected(null);
                  }}
                  disabled={sameBoxes(boxes, engine)}
                >
                  Reset to detected
                </button>
                <span className="text-slate-500">drag box to move · handles resize · dashed bar sets end of table · arrows nudge (Shift = 5pt)</span>
              </div>

              <div className="flex flex-wrap items-center gap-2 text-sm">
                <button className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800" onClick={() => save()}>
                  {boxes.length === 0 ? "Save: no table (s)" : dirty || !sameBoxes(boxes, engine) ? "Save my boxes (s)" : "Boxes are right (s)"}
                </button>
                <button
                  className="rounded bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800"
                  onClick={() => save("no_table")}
                  title="Mark all detected boxes on this page as false positives (not tables)"
                >
                  Not a table (n)
                </button>
                <button className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs" onClick={() => save("unsure")}>
                  Unsure (u)
                </button>
                <button
                  className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs disabled:opacity-40"
                  onClick={() => save(null)}
                  disabled={!gold[cur.id]}
                >
                  clear saved
                </button>
                <input
                  className="min-w-[180px] flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                  placeholder="note"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                <button className="rounded border border-slate-300 bg-white px-2 py-1 text-xs disabled:opacity-40" onClick={() => go(-1)} disabled={idx <= 0}>
                  ◀ k
                </button>
                <button
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs disabled:opacity-40"
                  onClick={() => go(1)}
                  disabled={idx >= list.length - 1}
                >
                  j ▶
                </button>
                {gold[cur.id] && <StatusBadge tone="success">saved: {gold[cur.id].status.replace("_", " ")}</StatusBadge>}
                {dirty && <StatusBadge tone="warning">unsaved</StatusBadge>}
              </div>

              <div className="max-w-4xl">
                <BoxEditor
                  src={`/api/render?path=${encodeURIComponent(cur.pdf)}&page=${cur.page}&scale=1.6`}
                  w={cur.page_w}
                  h={cur.page_h}
                  boxes={boxes}
                  setBoxes={setBoxes}
                  selected={selected}
                  setSelected={setSelected}
                  tool={tool}
                  setTool={setTool}
                />
              </div>
            </div>
          ) : (
            <div className="p-8 text-center text-sm text-slate-500">{items.length ? "All reviewed." : "Loading…"}</div>
          )}
        </section>
      </div>
    </div>
  );
}
