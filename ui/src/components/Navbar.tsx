import React from "react";

export default function Navbar() {
  return (
    <nav className="sticky top-0 z-30 flex h-[52px] items-center justify-between gap-6 border-b border-slate-200 bg-white px-5 shadow-sm">
      <div className="flex items-center gap-6">
        <a href="#/" className="text-sm font-bold tracking-tight text-slate-900">
          United Workflows
        </a>
        <span className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white">
          Temporal Monitor
        </span>
      </div>
      <a
        href="http://127.0.0.1:8620"
        target="_blank"
        rel="noreferrer"
        className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
      >
        RSI Pipeline (8620) ↗
      </a>
    </nav>
  );
}
