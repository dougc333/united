import React, { useEffect, useState } from "react";
import Navbar, { RouteKey } from "./components/Navbar";
import DuplicatesPage from "./pages/DuplicatesPage";
import GoldPage from "./pages/GoldPage";
import HomePage from "./pages/HomePage";
import JudgePage from "./pages/JudgePage";
import ReviewPage from "./pages/ReviewPage.jsx";
import WorkflowsPage from "./pages/WorkflowsPage";

function parseRoute(hash: string): { key: RouteKey; param: string } {
  if (hash.startsWith("#/duplicates")) {
    return { key: "duplicates", param: decodeURIComponent(hash.split("/")[2] ?? "") };
  }
  if (hash === "#/gold") return { key: "gold", param: "" };
  if (hash === "#/judge") return { key: "judge", param: "" };
  if (hash === "#/review") return { key: "review", param: "" };
  if (hash.startsWith("#/workflows")) return { key: "workflows", param: "" };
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
      {route.key === "gold" && <GoldPage />}
      {route.key === "duplicates" && <DuplicatesPage initialGroup={route.param} />}
      {route.key === "judge" && <JudgePage />}
      {route.key === "workflows" && <WorkflowsPage />}
    </div>
  );
}
