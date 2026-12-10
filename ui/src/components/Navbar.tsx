import React from "react";

export type RouteKey = "home" | "review" | "scored" | "markdown" | "tablepages" | "figurepages" | "gold" | "duplicates" | "judge" | "chunks" | "resolved" | "benchmarks" | "workflows" | "failed";

const LINKS: { key: RouteKey; href: string; label: string }[] = [
  { key: "home", href: "#/", label: "Groups" },
  { key: "review", href: "#/review", label: "Table Review" },
  { key: "scored", href: "#/scored", label: "Scored on Both" },
  { key: "markdown", href: "#/markdown", label: "Markdown Review" },
  { key: "tablepages", href: "#/tablepages", label: "Table Pages" },
  { key: "figurepages", href: "#/figurepages", label: "Figure Pages" },
  { key: "gold", href: "#/gold", label: "Gold Boxes" },
  { key: "duplicates", href: "#/duplicates", label: "Duplicates" },
  { key: "judge", href: "#/judge", label: "Box Judge" },
  { key: "chunks", href: "#/chunks", label: "Chunks" },
  { key: "resolved", href: "#/resolved", label: "Resolved" },
  { key: "benchmarks", href: "#/benchmarks", label: "Benchmarks" },
  { key: "workflows", href: "#/workflows", label: "Workflows" },
  { key: "failed", href: "#/failed", label: "Failed PDFs" },
];

export default function Navbar({ active }: { active: RouteKey }) {
  return (
    <nav className="sticky top-0 z-30 flex h-[52px] items-center gap-6 border-b border-slate-200 bg-white px-5 shadow-sm">
      <a href="#/" className="text-sm font-bold tracking-tight text-slate-900">
        United PDF Workbench
      </a>
      <div className="flex items-center gap-1">
        {LINKS.map((link) => {
          const isActive = link.key === active;
          return (
            <a
              key={link.key}
              href={link.href}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
                isActive
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              {link.label}
            </a>
          );
        })}
      </div>
    </nav>
  );
}
