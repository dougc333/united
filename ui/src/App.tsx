import React, { useEffect, useState } from "react";
import Navbar, { type NavTab } from "./components/Navbar";
import DuplicatesPage from "./pages/DuplicatesPage";
import ExactPagesPage from "./pages/ExactPagesPage";
import PageDedupPage from "./pages/PageDedupPage";
import WorkflowsPage from "./pages/WorkflowsPage";

function tabFromHash(): NavTab {
  if (window.location.hash.startsWith("#/workflows")) return "workflows";
  if (window.location.hash.startsWith("#/page-dedup")) return "page-dedup";
  if (window.location.hash.startsWith("#/exact-pages")) return "exact-pages";
  return "duplicates";
}

export default function App() {
  const [tab, setTab] = useState<NavTab>(tabFromHash);

  useEffect(() => {
    const onHash = () => setTab(tabFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const select = (next: NavTab) => {
    setTab(next);
    window.location.hash = `#/${next}`;
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Navbar active={tab} onSelect={select} />
      {tab === "duplicates" && <DuplicatesPage />}
      {tab === "exact-pages" && <ExactPagesPage />}
      {tab === "page-dedup" && <PageDedupPage />}
      {tab === "workflows" && <WorkflowsPage />}
    </div>
  );
}
