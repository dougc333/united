import React from "react";
import Navbar from "./components/Navbar";
import WorkflowsPage from "./pages/WorkflowsPage";

export default function App() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Navbar />
      <WorkflowsPage />
    </div>
  );
}
