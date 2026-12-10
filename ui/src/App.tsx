import React, { useEffect, useState } from "react";
import Navbar, { RouteKey } from "./components/Navbar";
import BenchmarksPage from "./pages/BenchmarksPage";
import ChunksPage from "./pages/ChunksPage";
import DuplicatesPage from "./pages/DuplicatesPage";
import FailedPdfsPage from "./pages/FailedPdfsPage";
import GoldPage from "./pages/GoldPage";
import HomePage from "./pages/HomePage";
import JudgePage from "./pages/JudgePage";
import ResolvedChunksPage from "./pages/ResolvedChunksPage";
import ReviewPage from "./pages/ReviewPage.jsx";
import WorkflowsPage from "./pages/WorkflowsPage";
import ScoredPage from "./pages/ScoredPage";
import MarkdownPage from "./pages/MarkdownPage";
import TablePagesPage from "./pages/TablePagesPage";
import FigurePagesPage from "./pages/FigurePagesPage";

function parseRoute(hash: string): { key: RouteKey; param: string } {
  const clean = hash.replace(/^#\/?/, "");
  if (clean.startsWith("duplicates") || clean.startsWith("dups")) {
    return { key: "duplicates", param: decodeURIComponent(clean.split("/")[1] ?? "") };
  }
  if (clean.startsWith("failed")) return { key: "failed", param: "" };
  if (clean.startsWith("gold")) return { key: "gold", param: "" };
  if (clean.startsWith("judge")) return { key: "judge", param: "" };
  if (clean.startsWith("chunks")) return { key: "chunks", param: "" };
  if (clean.startsWith("resolved")) return { key: "resolved", param: "" };
  if (clean.startsWith("benchmarks")) return { key: "benchmarks", param: "" };
  if (clean.startsWith("scored")) return { key: "scored", param: "" };
  if (clean.startsWith("markdown")) return { key: "markdown", param: "" };
  if (clean.startsWith("tablepages")) return { key: "tablepages", param: "" };
  if (clean.startsWith("figurepages")) return { key: "figurepages", param: "" };
  if (clean.startsWith("review")) return { key: "review", param: "" };
  if (clean.startsWith("workflows")) return { key: "workflows", param: "" };
  return { key: "home", param: "" };
}

export default function App() {
  const [hash, setHash] = useState(window.location.hash);

  useEffect(() => {
    const sync = () => setHash(window.location.hash);
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  const route = parseRoute(hash);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Navbar active={route.key} />
      {route.key === "home" && <HomePage />}
      {route.key === "review" && (
        <div className="review-shell">
          <ReviewPage />
        </div>
      )}
      {route.key === "scored" && <ScoredPage />}
      {route.key === "markdown" && <MarkdownPage />}
      {route.key === "tablepages" && <TablePagesPage />}
      {route.key === "figurepages" && <FigurePagesPage />}
      {route.key === "failed" && <FailedPdfsPage />}
      {route.key === "gold" && <GoldPage />}
      {route.key === "duplicates" && <DuplicatesPage initialGroup={route.param} />}
      {route.key === "judge" && <JudgePage />}
      {route.key === "chunks" && <ChunksPage />}
      {route.key === "resolved" && <ResolvedChunksPage />}
      {route.key === "benchmarks" && <BenchmarksPage />}
      {route.key === "workflows" && <WorkflowsPage />}
    </div>
  );
}
