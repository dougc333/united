import React from "react";

export default function ProgressBar({
  done,
  total,
  failed = 0,
}: {
  done: number;
  total: number;
  failed?: number;
}) {
  const pctDone = total ? (done / total) * 100 : 0;
  const pctFailed = total ? (failed / total) * 100 : 0;
  const pctOk = Math.max(0, pctDone - pctFailed);

  return (
    <div className="flex h-2.5 w-36 overflow-hidden rounded-full bg-slate-200">
      <div className="bg-emerald-500 transition-all" style={{ width: `${pctOk}%` }} />
      <div className="bg-rose-500 transition-all" style={{ width: `${pctFailed}%` }} />
    </div>
  );
}
