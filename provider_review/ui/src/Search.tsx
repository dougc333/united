import { FormEvent, useEffect, useState } from "react";
import { Hit, get, n } from "./api";

const STATES = "AZ CA CO FL GA HI ID IN KS KY LA MI MN MO MS NC NE NJ NM NV NY OH TN TX VA WA WI".split(" ");
type Result = { items: Hit[]; count: number; more: boolean; slow?: boolean };

export function Search({ q }: { q: URLSearchParams }) {
  const text = q.get("q") ?? "", from = Number(q.get("from") ?? 0), key = q.toString();
  const [typed, setTyped] = useState(text);
  const [got, setGot] = useState<Result>();
  const [error, setError] = useState("");
  useEffect(() => setTyped(text), [text]);
  useEffect(() => {
    if (!text.trim()) return setGot(undefined);
    let live = true;
    setError("");
    get<Result>("search?" + key).then((r) => live && setGot(r)).catch((e) => live && setError(String(e.message ?? e)));
    return () => { live = false; };
  }, [key]);
  const go = (change: Record<string, string>) => {
    const next = new URLSearchParams(q);
    next.delete("from");
    for (const [k, v] of Object.entries(change)) v ? next.set(k, v) : next.delete(k);
    window.location.hash = "#/search?" + next;
  };
  const submit = (e: FormEvent) => { e.preventDefault(); go({ q: typed.trim() }); };
  return (
    <section>
      <form className="search" onSubmit={submit}>
        <input type="search" autoFocus value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Name, NPI, city or specialty" aria-label="Name, NPI, city or specialty" />
        <button className="go">Search</button>
        <label>Look in: <select value={q.get("in") ?? ""} onChange={(e) => go({ in: e.target.value, q: typed.trim() })}>
          <option value="">everything</option><option value="name">name or group</option><option value="npi">NPI</option><option value="city">city, state or ZIP</option><option value="specialty">specialty</option>
        </select></label>
        <label>State of the directory: <select value={q.get("state") ?? ""} onChange={(e) => go({ state: e.target.value, q: typed.trim() })}><option value="">all</option>{STATES.map((s) => <option key={s}>{s}</option>)}</select></label>
        <label>Show: <select value={q.get("show") ?? ""} onChange={(e) => go({ show: e.target.value, q: typed.trim() })}><option value="">all entries</option><option value="problems">entries failing a check</option></select></label>
      </form>
      {error && <p className="alert">{error}</p>}
      {!text && <p className="quiet">Searches every entry read so far, across all documents. Several words must all match, for example: garcia charlotte.</p>}
      {got?.slow && <p className="alert">That search took too long. Add a word, or remove a filter.</p>}
      {got && !got.slow && (
        <>
          <p>{got.count > 100000 ? "More than 100,000" : n(got.count)} {got.count === 1 ? "entry" : "entries"}{got.items.length > 0 && <span className="quiet">, showing {n(from + 1)} to {n(from + got.items.length)}</span>}</p>
          {got.items.length > 0 && (
            <table className="docs">
              <thead><tr><th>Name</th><th>NPI</th><th>Specialty</th><th>Address</th><th>Phone</th><th>Where</th></tr></thead>
              <tbody>{got.items.map((h) => (
                <tr key={h.id}>
                  <td>{h.name || <i>no name</i>}{h.group && <small>{h.group}</small>}{h.problems && <small className="bad">{h.problems}</small>}</td>
                  <td>{h.npi}</td>
                  <td>{h.specialty || <span className="quiet">{h.section}</span>}</td>
                  <td>{h.address}<small>{[h.city, h.state].filter(Boolean).join(", ")} {h.zip}</small></td>
                  <td className="nowrap">{h.phone}</td>
                  <td><a href={`#/page/${h.doc}/${h.page}?list=doc&doc=${h.doc}&show=all&entry=${encodeURIComponent(h.key)}`}>page {n(h.page)}</a><small>{h.title}</small></td>
                </tr>))}
              </tbody>
            </table>
          )}
          <div className="links">
            {from > 0 && <button onClick={() => go({ from: String(Math.max(0, from - 50)) })}>Previous 50</button>}
            {got.more && <button onClick={() => go({ from: String(from + 50) })}>Next 50</button>}
          </div>
        </>
      )}
    </section>
  );
}
