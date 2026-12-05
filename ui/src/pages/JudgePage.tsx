import React, { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import StatusBadge from "../components/StatusBadge";
import type { JudgePayload } from "../types";

const pct = (x: number) => `${Math.round(x * 100)}%`;

const EXPECTED: Record<string, string> = {
  "mock-perfect": "100% / 0% / 0%",
  "mock-noisy": "~80% accuracy",
  "mock-yes": "accepts every bad box",
  "mock-garbage": "every answer unparseable",
};

const KINDS = ["all", "good", "truncated", "oversized", "shifted", "missing_piece", "footnote_missing", "wrong_table"];

export default function JudgePage() {
  const [data, setData] = useState<JudgePayload>({ tests: [], runs: {}, cases: [] });
  const [kind, setKind] = useState("all");

  useEffect(() => {
    apiGet<JudgePayload>("/api/judge").then(setData).catch(() => {});
  }, []);

  const runs = Object.values(data.runs);
  const passed = data.tests.filter((t) => t.status === "pass").length;
  const pdfs = [...new Set(data.cases.map((c) => c.pdf))];
  const cases = data.cases.filter((c) => kind === "all" || c.kind === kind);

  return (
    <main className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Box Judge: Offline &amp; Live Harness</h1>
        <p className="text-sm text-slate-500">
          Unit tests, mock provider checks, and Teacher VLM evaluation cases (`dedup/box-judge/`).
        </p>
      </div>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold text-slate-800" data-testid="tests-title">
          Unit Tests: {passed}/{data.tests.length} passed
        </h2>
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="w-full border-collapse text-left text-sm" data-testid="tests">
            <thead className="bg-slate-50 text-xs uppercase text-slate-600">
              <tr>
                <th className="border-b px-4 py-2">Group</th>
                <th className="border-b px-4 py-2">Test</th>
                <th className="border-b px-4 py-2">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.tests.map((t) => (
                <tr key={t.name}>
                  <td className="px-4 py-2 font-medium text-slate-700">{t.group}</td>
                  <td className="px-4 py-2 text-slate-700" title={t.doc}>
                    {t.name.replace(/^test_/, "").replace(/_/g, " ")}
                  </td>
                  <td className="px-4 py-2">
                    <StatusBadge tone={t.status === "pass" ? "success" : "danger"}>{t.status}</StatusBadge>
                    {t.detail && <pre className="mt-1 overflow-auto rounded bg-slate-50 p-2 text-xs">{t.detail}</pre>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold text-slate-800">Providers on {data.cases.length} Cases</h2>
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="w-full border-collapse text-left text-sm" data-testid="runs">
            <thead className="bg-slate-50 text-xs uppercase text-slate-600">
              <tr>
                <th className="border-b px-4 py-2">Provider</th>
                <th className="border-b px-4 py-2">Accuracy</th>
                <th className="border-b px-4 py-2">False Accept</th>
                <th className="border-b px-4 py-2">False Reject</th>
                <th className="border-b px-4 py-2">Unparseable</th>
                <th className="border-b px-4 py-2">Errors</th>
                <th className="border-b px-4 py-2">Expected</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {runs.map((r) => (
                <tr key={r.provider}>
                  <td className="px-4 py-2 font-mono text-xs">{r.provider}</td>
                  <td className="px-4 py-2 font-semibold">{pct(r.summary.accuracy)}</td>
                  <td className="px-4 py-2">{pct(r.summary.false_accept)}</td>
                  <td className="px-4 py-2">{pct(r.summary.false_reject)}</td>
                  <td className="px-4 py-2">{r.summary.parse_failures}</td>
                  <td className="px-4 py-2">{r.summary.errors}</td>
                  <td className="px-4 py-2 text-xs text-slate-500">{EXPECTED[r.provider] ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex items-center gap-3">
          <h2 className="text-lg font-semibold text-slate-800">Cases ({cases.length})</h2>
          <select className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-sm" value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {cases.map((c) => (
            <div key={c.id} className="space-y-2 rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-sm" data-testid="case">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <StatusBadge tone="warning">case {c.id.split("-")[0]}</StatusBadge>
                  <span className="font-semibold text-slate-900">{c.kind}</span>
                  <span className="text-slate-500">· truth: {c.truth.correct ? "correct" : c.truth.defect}</span>
                </div>
                <div className="truncate text-slate-500">
                  {c.pdf.split("/").pop()} · p{c.pages.join(", ")} · PDF {pdfs.indexOf(c.pdf) + 1}/{pdfs.length}
                </div>
              </div>
              {c.pages.map((_, i) => (
                <img
                  key={i}
                  loading="lazy"
                  className="w-full rounded border border-slate-200"
                  src={`/api/judge-image?id=${encodeURIComponent(c.id)}&i=${i}&scale=0.6`}
                  alt=""
                />
              ))}
              <div className="flex flex-wrap gap-1.5">
                {runs.map((r) => {
                  const res = r.results.find((y) => y.id === c.id);
                  const ok = res?.verdict ? res.verdict.correct === c.truth.correct : false;
                  return (
                    <StatusBadge key={r.provider} tone={res?.verdict ? (ok ? "success" : "danger") : "warning"} title={res?.verdict?.reason}>
                      {r.provider.replace("mock-", "")}: {res?.verdict ? (res.verdict.correct ? "correct" : res.verdict.defect) : "no verdict"}
                    </StatusBadge>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
