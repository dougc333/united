export type Mark = { entry: string; field: string; name: string; npi: string; value: string };
export type Review = { verdict: "correct" | "wrong" | null; note: string; marks: Mark[]; missing: number; at?: string };
export type Doc = {
  id: number; title: string; file: string; state: string; layout: string; source: string; status: "all" | "sample" | "waiting" | "none";
  total: number; pages: number; rows: number; bad: number; npi: number; miss_npi: number; miss_zip: number; miss_phone: number; risky: number; reviewed: number; wrong: number;
};
export type RandomCheck = {
  layout: string; documents: number; all_pages: number; ready: number; waiting: number; reviewed: number; wrong: number; range: [number, number]; entries: number; wrong_entries: number;
};
export type TestState = { all: number; done: number; wrong: number; layouts: Record<string, { all: number; done: number }> };
export type Summary = {
  test: TestState;
  pages: number; rows: number; bad: number; npi: number; miss_npi: number; risky: number; documents: number; total_pages: number; status: Record<string, number>;
  updated: number; reviewed: number; wrong: number; changed: number; random: RandomCheck[];
};
export type Box = { col: number; box: [number, number, number, number] };
export type Entry = {
  id: number; n: number; key: string; page: number; name: string; group: string; npi: string; provider_id: string; license: string; specialty: string; section: string; county: string;
  address: string; city: string; state: string; zip: string; phone: string; codes: string; notes: string; accepting: string; more: boolean;
  fields: Record<string, string>; meanings: [string, string, "page" | "facing" | "none"][]; problems: string[]; odd: string[]; boxes: Box[];
};
export type Missed = { kind: "npi" | "zip" | "phone" | "pid" | "name"; value: string; times: number; boxes: [number, number, number, number][] };
export type PageData = {
  doc: { id: number; title: string; state: string; layout: string; total: number; pages: number; file: string; status: Doc["status"] };
  page: number; blind: boolean; test: boolean; read: boolean; kind: string | null; info: Record<string, number> | null; w: number; h: number; lost: string[]; rows: Entry[]; missed: Missed[];
  before: { boxes: Box[]; entry: Entry | null } | null; flows_on: boolean; near: { previous: number | null; next: number | null }; review: Review | null; old: Review | null; seen: string;
  version: { run: string; at: number; final: boolean; why: "" | "test" | "answered" };
};
export type Card = { doc: number; page: number; title: string; layout: string; review: Review | null; changed: boolean; test: boolean };
export type Hit = {
  id: number; doc: number; page: number; name: string; group: string; npi: string; specialty: string; section: string; address: string; city: string; state: string; zip: string; phone: string;
  problems: string; title: string; key: string;
};

async function read<T>(r: Response): Promise<T> {
  const x = await r.json();
  if (!r.ok) throw new Error(x.error ?? r.statusText);
  return x;
}
export const get = async <T,>(path: string) => read<T>(await fetch("/api/" + path));
export const post = async <T,>(path: string, body: unknown) =>
  read<T>(await fetch("/api/" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), keepalive: true }));

export type Cause = { cause: string; pages: number };
const CAUSE: Record<string, string> = {
  nothing: "nothing was read", "missed npi": "missed NPI", "missed name": "missed name", "missed zip": "missed ZIP", "missed phone": "missed phone", "missed pid": "missed provider ID",
  extra: "number read but not printed", odd: "strange looking entry",
  "row: npi fails its check digit": "NPI can't be right", "row: name differs from other rows with this npi": "NPI has another name elsewhere", "row: text in no field": "text left over",
  "row: two providers in one row": "two providers in one entry", "row: odd web address": "broken web address", "row: odd email address": "broken email address",
  "row: no npi": "entry without its NPI", "row: no zip": "entry without a ZIP", "row: no phone": "entry without its phone", "row: no address": "entry without an address", "row: no name": "entry without a name",
};
export const causeName = (c: string) => CAUSE[c] ?? c.replace("row: ", "");

export const n = (x: number) => x.toLocaleString("en-US");
export const pct = (x: number) => (x > 0 && x < 0.001 ? "under 0.1%" : (x * 100).toFixed(x < 0.1 ? 1 : 0) + "%");
export const plural = (x: number, one: string, many = one + "s") => `${n(x)} ${x === 1 ? one : many}`;
export const picture = (doc: number, page: number) => `/api/picture?doc=${doc}&page=${page}`;

// ---- pages are kept for a moment, so that going to the next one is instant
const pages = new Map<string, Promise<PageData>>();
export function loadPage(doc: number, page: number): Promise<PageData> {
  const key = `${doc}/${page}`;
  let p = pages.get(key);
  if (!p) {
    p = get<PageData>(`page?doc=${doc}&page=${page}`);
    p.catch(() => pages.delete(key));
    pages.set(key, p);
    setTimeout(() => { if (pages.get(key) === p) pages.delete(key); }, 60000);      // the code may read the page again meanwhile
    if (pages.size > 12) pages.delete(pages.keys().next().value!);
  }
  return p;
}
export function prepare(doc: number, page: number) {
  loadPage(doc, page).catch(() => {});
  new Image().src = picture(doc, page);
}

// ---- saving: the newest answer for a page is sent in order and tried again until the server has it
type Saving = "" | "saving" | "saved" | "failed";
type Sent = { review: Review; seen: string };
const mine = new Map<string, Sent>();
const waiting = new Map<string, Sent>();
let busy = false;
let tell: (s: Saving) => void = () => {};
export const onSaving = (f: (s: Saving) => void) => { tell = f; };
/** The answer given in this tab wins, but only for the same reading of the page. */
export const latest = (doc: number, d: PageData) => { const m = mine.get(`${doc}/${d.page}`); return m && m.seen === d.seen ? m.review : d.review; };
export const unsaved = () => waiting.size > 0;

export function save(doc: number, page: number, review: Review, seen: string) {
  const r = { review, seen };
  const key = `${doc}/${page}`;
  mine.set(key, r);
  waiting.set(key, r);
  void send();
}
async function send() {
  if (busy) return;
  busy = true;
  while (waiting.size) {
    const [key, r] = waiting.entries().next().value!;
    const [doc, page] = key.split("/").map(Number);
    tell("saving");
    try {
      await post("review", { doc, page, seen: r.seen, ...r.review });
      if (waiting.get(key) === r) waiting.delete(key);
      if (!waiting.size) tell("saved");
    } catch {
      tell("failed");
      await new Promise((ok) => setTimeout(ok, 2000));
    }
  }
  busy = false;
}
