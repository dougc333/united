import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { unsaved } from "./api";
import { Answers } from "./Answers";
import { Overview } from "./Overview";
import { PageView } from "./PageView";
import { Search } from "./Search";
import "./styles.css";

/** Addresses look like #/page/12/340?list=risk, so Back, reload and bookmarks work. */
function useAddress() {
  const [at, set] = useState(window.location.hash);
  useEffect(() => {
    const f = () => set(window.location.hash);
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  const [path, query = ""] = at.replace(/^#\/?/, "").split("?");
  return { parts: path.split("/").filter(Boolean), q: new URLSearchParams(query) };
}

function App() {
  const { parts, q } = useAddress();
  useEffect(() => {
    const f = (e: BeforeUnloadEvent) => { if (unsaved()) e.preventDefault(); };
    window.addEventListener("beforeunload", f);
    return () => window.removeEventListener("beforeunload", f);
  }, []);
  const [view = "overview", a, b] = parts;
  if (view === "page") return <PageView doc={Number(a)} page={Number(b)} q={q} />;
  const link = (to: string, name: string) => <a href={"#/" + to} className={view === (to || "overview") ? "on" : ""}>{name}</a>;
  return (
    <>
      <header className="top">
        <h1>Provider directories</h1>
        <nav>{link("", "Overview")}{link("search", "Search")}{link("answers", "My answers")}</nav>
      </header>
      <main>{view === "search" ? <Search q={q} /> : view === "answers" ? <Answers q={q} /> : <Overview />}</main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
