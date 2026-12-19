import React from "react";

export type NavTab = "duplicates" | "exact-pages" | "page-dedup" | "workflows";

interface NavbarProps {
  active: NavTab;
  onSelect: (tab: NavTab) => void;
}

export default function Navbar({ active, onSelect }: NavbarProps) {
  return (
    <nav className="sticky top-0 z-30 flex h-[52px] items-center justify-between gap-6 border-b border-slate-200 bg-white px-5 shadow-sm">
      <div className="flex items-center gap-4">
        <a
          href="#/duplicates"
          onClick={(e) => {
            e.preventDefault();
            onSelect("duplicates");
          }}
          className="text-sm font-bold tracking-tight text-slate-900"
        >
          United
        </a>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onSelect("duplicates")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              active === "duplicates"
                ? "bg-slate-900 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            Duplicate Validator
          </button>
          <button
            type="button"
            onClick={() => onSelect("exact-pages")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              active === "exact-pages"
                ? "bg-slate-900 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            Exact Page Duplicates
          </button>
          <button
            type="button"
            onClick={() => onSelect("page-dedup")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              active === "page-dedup"
                ? "bg-slate-900 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            Page-Dedup Groups
          </button>
          <button
            type="button"
            onClick={() => onSelect("workflows")}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              active === "workflows"
                ? "bg-slate-900 text-white"
                : "text-slate-700 hover:bg-slate-100"
            }`}
          >
            Temporal Monitor
          </button>
        </div>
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
