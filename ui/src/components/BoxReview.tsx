import React, { useEffect, useMemo, useRef, useState } from "react";
import { apiGet, apiPut } from "../api/client";
import type { BoxVerdicts, SplitBoxes, SplitCase, SplitMember } from "../types";
import { shortPath } from "./DocScroller";
import StatusBadge from "./StatusBadge";

type FilterKind = "all" | "whole" | "split" | "failed" | "todo" | "passed" | "marked_fail";
const FAIL_REASONS = ["truncated", "shifted", "oversized", "wrong_table", "missing_piece", "footnote_missing", "other"];

export default function BoxReview({
  c,
  boxes,
  onOpen,
}: {
  c: SplitCase;
  boxes: SplitBoxes;
  onOpen: (m: SplitMember) => void;
}) {
  const [kind, setKind] = useState<FilterKind>("all");
  const [idx, setIdx] = useState(0);
  const [verdicts, setVerdicts] = useState<BoxVerdicts>({});
  const [reason, setReason] = useState("truncated");
  const [note, setNote] = useState("");

  useEffect(() => {
    apiGet<BoxVerdicts>("/api/box-verdicts").then(setVerdicts).catch(() => {});
  }, []);

  const caseVerdicts = verdicts[String(c.case)] ?? {};
  const infoOf = (m: SplitMember) => boxes[String(c.case)]?.[m.path];

  const list = useMemo(
    () =>
      c.members.filter((m) => {
        const info = infoOf(m);
        const v = caseVerdicts[m.path]?.verdict;
        if (kind === "todo") return !v;
        if (kind === "passed") return v === "pass";
        if (kind === "marked_fail") return v === "fail";
        if (kind === "whole") return m.pieces === 1;
        if (kind === "split") return m.pieces > 1;
        if (kind === "failed") {
          return !info?.boxes.length || Boolean(info.check && (info.check.rows_found < info.check.rows_expected || info.check.footnote === false));
        }
        return true;
      }),
    [c, kind, boxes, verdicts]
  );

  useEffect(() => setIdx(0), [c.key, kind]);
  const cur = list[Math.min(idx, list.length - 1)];
  const curInfo = cur ? infoOf(cur) : undefined;
  const go = (delta: number) => setIdx((v) => Math.min(Math.max(v + delta, 0), Math.max(list.length - 1, 0)));

  const mark = (verdict: "pass" | "fail" | null) => {
    if (!cur) return;
    const body = { case: String(c.case), path: cur.path, verdict, reason: verdict === "fail" ? reason : null, note };
    apiPut("/api/box-verdict", body).then(() => {
      setVerdicts((prev) => {
        const nextCase = { ...(prev[body.case] ?? {}) };
        if (verdict) nextCase[cur.path] = { verdict, reason: body.reason, note };
        else delete nextCase[cur.path];
        return { ...prev, [body.case]: nextCase };
      });
      setNote("");
      if (verdict && kind !== "todo") go(1);
    });
  };

  const markRef = useRef(mark);
  markRef.current = mark;

  useEffect(() => {
    setNote(cur ? caseVerdicts[cur.path]?.note ?? "" : "");
  }, [cur?.path]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "SELECT") return;
      if (e.key === "ArrowRight" || e.key === "j") go(1);
      if (e.key === "ArrowLeft" || e.key === "k") go(-1);
      if (e.key === "p") markRef.current("pass");
      if (e.key === "f") markRef.current("fail");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [list.length]);

  const failedCount = c.members.filter((m) => {
    const info = infoOf(m);
    return !info?.boxes.length || Boolean(info.check && (info.check.rows_found < info.check.rows_expected || info.check.footnote === false));
  }).length;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-2.5 text-sm">
        <button className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40" onClick={() => go(-1)} disabled={idx <= 0}>
          ◀ prev
        </button>
        <button className="rounded border border-slate-300 px-2.5 py-1 hover:bg-slate-50 disabled:opacity-40" onClick={() => go(1)} disabled={idx >= list.length - 1}>
          next ▶
        </button>
        <span className="font-semibold text-slate-800">
          {list.length ? Math.min(idx, list.length - 1) + 1 : 0} / {list.length}
        </span>
        <select
          className="rounded border border-slate-300 bg-white px-2 py-1 text-sm"
          value={kind}
          onChange={(e) => setKind(e.target.value as FilterKind)}
        >
          <option value="all">all {c.members.length} PDFs</option>
          <option value="whole">whole only ({c.whole})</option>
          <option value="split">split only ({c.split})</option>
          <option value="failed">box check failed ({failedCount})</option>
          <option value="todo">not reviewed ({c.members.length - Object.keys(caseVerdicts).length})</option>
          <option value="passed">marked pass ({Object.values(caseVerdicts).filter((v) => v.verdict === "pass").length})</option>
          <option value="marked_fail">marked fail ({Object.values(caseVerdicts).filter((v) => v.verdict === "fail").length})</option>
        </select>
        <span className="ml-auto text-xs text-slate-500">
          {Object.keys(caseVerdicts).length}/{c.members.length} reviewed · keys: ←/→ or j/k, p = pass, f = fail
        </span>
      </div>

      {cur && curInfo ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-sm">
            <span className="font-semibold">{cur.pieces === 1 ? "whole" : `split (${cur.pieces} pages)`}</span>
            <code className="text-xs text-slate-600">{shortPath(cur.path)}</code>
            <span className="text-xs text-slate-500">
              p{cur.first}
              {cur.last !== cur.first ? `–${cur.last}` : ""}
            </span>
            {curInfo.check && (
              <StatusBadge tone={curInfo.check.rows_found === curInfo.check.rows_expected && curInfo.check.footnote !== false ? "success" : "danger"}>
                {curInfo.check.rows_found}/{curInfo.check.rows_expected} rows
                {curInfo.check.footnote === true ? " + footnote" : curInfo.check.footnote === false ? " · FOOTNOTE OUTSIDE" : ""}
              </StatusBadge>
            )}
            <button className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs hover:bg-slate-100" onClick={() => onOpen(cur)}>
              open in compare
            </button>
            <div className="ml-auto flex flex-wrap items-center gap-1.5">
              <button
                className={`rounded border px-2.5 py-1 text-xs font-medium ${
                  caseVerdicts[cur.path]?.verdict === "pass"
                    ? "border-emerald-700 bg-emerald-700 text-white"
                    : "border-slate-300 bg-white hover:bg-emerald-50"
                }`}
                onClick={() => mark("pass")}
              >
                Pass (p)
              </button>
              <button
                className={`rounded border px-2.5 py-1 text-xs font-medium ${
                  caseVerdicts[cur.path]?.verdict === "fail"
                    ? "border-rose-700 bg-rose-700 text-white"
                    : "border-slate-300 bg-white hover:bg-rose-50"
                }`}
                onClick={() => mark("fail")}
              >
                Fail (f)
              </button>
              <select className="rounded border border-slate-300 bg-white px-2 py-1 text-xs" value={reason} onChange={(e) => setReason(e.target.value)}>
                {FAIL_REASONS.map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </select>
              <input
                className="w-40 rounded border border-slate-300 bg-white px-2 py-1 text-xs"
                placeholder="note"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <button
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs disabled:opacity-40"
                onClick={() => mark(null)}
                disabled={!caseVerdicts[cur.path]}
              >
                clear
              </button>
            </div>
          </div>

          <div className="flex max-w-4xl flex-col gap-3">
            {curInfo.boxes.map((b, k) => (
              <div key={k} className="overflow-hidden rounded-lg border-2 border-purple-700 bg-white shadow-sm">
                <div className="border-b border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-600">
                  page {b.page}
                  {curInfo.boxes.length > 1 ? ` · piece ${k + 1} of ${curInfo.boxes.length}` : ""}
                </div>
                <img
                  className="block w-full"
                  src={`/api/crop?path=${encodeURIComponent(cur.path)}&page=${b.page}&x0=${b.bbox[0]}&y0=${b.bbox[1]}&x1=${b.bbox[2]}&y1=${b.bbox[3]}&pw=${b.page_w}${b.table_bottom !== undefined ? `&tb=${b.table_bottom}` : ""}`}
                  alt=""
                />
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="rounded-lg border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500">
          {kind === "failed" ? "No PDF fails the box check." : "Nothing to show."}
        </div>
      )}
    </div>
  );
}
