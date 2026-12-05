import React, { useEffect, useMemo, useState } from "react";
import { apiGet } from "../api/client";
import StatusBadge from "../components/StatusBadge";
import type { GroupInfo } from "../types";

export default function HomePage() {
  const [groups, setGroups] = useState<GroupInfo[]>([]);
  const [query, setQuery] = useState("");
  const [onlyDup, setOnlyDup] = useState(false);

  useEffect(() => {
    apiGet<GroupInfo[]>("/api/groups").then(setGroups).catch(() => {});
  }, []);

  const rows = useMemo(
    () =>
      groups.filter(
        (g) => (!onlyDup || g.dup_groups > 0) && `${g.name} ${g.title}`.toLowerCase().includes(query.toLowerCase())
      ),
    [groups, query, onlyDup]
  );

  const totalPdfs = groups.reduce((acc, g) => acc + g.pdfs, 0);

  return (
    <main className="mx-auto max-w-6xl space-y-5 p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">UHC PDF Groups</h1>
          <p className="text-sm text-slate-500">
            {rows.length} of {groups.length} groups · {totalPdfs.toLocaleString()} PDFs
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <input
            className="w-56 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm shadow-sm focus:border-slate-500 focus:outline-none"
            placeholder="Filter groups…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={onlyDup} onChange={(e) => setOnlyDup(e.target.checked)} />
            Only groups with duplicates
          </label>
        </div>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
        <table className="w-full border-collapse text-left text-sm">
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600">
            <tr>
              <th className="border-b border-slate-200 px-4 py-2.5">#</th>
              <th className="border-b border-slate-200 px-4 py-2.5">Group</th>
              <th className="border-b border-slate-200 px-4 py-2.5">PDFs</th>
              <th className="border-b border-slate-200 px-4 py-2.5">Duplicate Groups</th>
              <th className="border-b border-slate-200 px-4 py-2.5">Tables Extracted</th>
              <th className="border-b border-slate-200 px-4 py-2.5">Group Review</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((g) => (
              <tr key={g.name} className="hover:bg-slate-50">
                <td className="px-4 py-2 font-mono text-xs text-slate-500">{g.n}</td>
                <td className="px-4 py-2 font-medium text-slate-800" title={g.name}>
                  {g.title}
                </td>
                <td className="px-4 py-2 text-slate-700">{g.pdfs.toLocaleString()}</td>
                <td className="px-4 py-2">
                  {g.dup_groups ? (
                    <a className="font-medium text-blue-600 hover:underline" href={`#/duplicates/${encodeURIComponent(g.name)}`}>
                      {g.dup_groups} →
                    </a>
                  ) : (
                    <span className="text-slate-400">–</span>
                  )}
                </td>
                <td className="px-4 py-2">
                  {g.tables_extracted ? (
                    <a href="#/review">
                      <StatusBadge tone="success">extracted</StatusBadge>
                    </a>
                  ) : (
                    <span className="text-slate-400">–</span>
                  )}
                </td>
                <td className="px-4 py-2">
                  <div className="flex items-center gap-2">
                    {g.has_review && g.ready ? (
                      <a className="font-medium text-blue-600 hover:underline" href={g.review_url} target="_blank" rel="noreferrer">
                        review
                      </a>
                    ) : (
                      <span className="text-slate-400" title={g.has_review ? "Run python src/qc.py build first" : "No review app"}>
                        –
                      </span>
                    )}
                    <span
                      className={`inline-block h-2 w-2 rounded-full ${g.running ? "bg-emerald-500" : "bg-slate-300"}`}
                      title={g.running ? "Server running" : "Starts on open"}
                    />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
