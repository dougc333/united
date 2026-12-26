import { useEffect, useState } from "react";
import { Card, get, n, plural, post } from "./api";

export function Answers({ q }: { q: URLSearchParams }) {
  const show = q.get("show") ?? "all", from = Number(q.get("from") ?? 0);
  const [cards, setCards] = useState<Card[]>();
  const [count, setCount] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    get<{ items: [number, number][]; count: number }>(`list?list=mine&show=${show}`)
      .then(async (l) => { const c = await post<Card[]>("cards", l.items.slice(from, from + 100)); if (live) { setCards(c); setCount(l.count); } })
      .catch((e) => live && setError(String(e.message ?? e)));
    return () => { live = false; };
  }, [show, from]);
  return (
    <section>
      <div className="filters">
        <h2>My answers</h2>
        <label>Show: <select value={show} onChange={(e) => { window.location.hash = `#/answers?show=${e.target.value}`; }}>
          <option value="all">all</option><option value="wrong">pages marked wrong</option><option value="correct">pages marked correct</option><option value="changed">pages read again since my answer</option>
        </select></label>
        <span className="quiet">{plural(count, "page")}, newest first</span>
      </div>
      {error && <p className="alert">{error}</p>}
      {cards && !cards.length && <p className="quiet">Nothing here yet. Start with the riskiest pages on the Overview.</p>}
      {!!cards?.length && (
        <table className="docs">
          <thead><tr><th>Page</th><th>Answer</th><th>What is wrong</th><th>Note</th></tr></thead>
          <tbody>{cards.map((c) => (
            <tr key={`${c.doc}/${c.page}`}>
              <td><a href={`#/page/${c.doc}/${c.page}?list=mine&show=${show}`}>{c.title}, page {n(c.page)}</a><small>{c.test ? "Test page, " : ""}{c.layout}</small></td>
              <td>{c.review?.verdict === "wrong" ? <b className="bad">Wrong</b> : c.review?.verdict === "correct" ? <b className="good">Correct</b> : <span className="quiet">no answer</span>}{c.changed && <small>the page was read again since, so this is not counted</small>}</td>
              <td>{c.review?.marks.map((m, i) => <div key={i}><b>{m.field.replace(/_/g, " ")}</b> {m.entry === "page" ? "on this page" : <>of {m.name || "an entry without a name"}: {m.value || "empty"}</>}</div>)}
                {!!c.review?.missing && <div><b>{plural(c.review.missing, "entry", "entries")}</b> missing</div>}</td>
              <td>{c.review?.note}</td>
            </tr>))}
          </tbody>
        </table>
      )}
      <div className="links">
        {from > 0 && <a href={`#/answers?show=${show}&from=${Math.max(0, from - 100)}`}>Previous 100</a>}
        {from + 100 < count && <a href={`#/answers?show=${show}&from=${from + 100}`}>Next 100</a>}
      </div>
    </section>
  );
}
