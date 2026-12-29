export type Page = { path: string; page: number; plan?: string };
export type Office = { address: string; zip: string; phone: string; accepting: string; page: Page | null };
export type Card = { npi: string; name: string; specialty: string; offices: Office[] };
export type Answer = { status: "found" | "not_found" | "unclear"; text: string; count?: number; sources?: Page[] };
export type Memory = {
  tokens: number; instructions: number; budget: number; compactions: number; words: string[];
  providers: { npi: string; name: string }[]; providers_total: number; notes: string[]; archived: number;
};
export type Compaction = {
  tokens_before: number; tokens_after: number; messages_out: number; results_out: number; steps_out: number;
  npis_before: number; npis_after: number; phones_before: number; phones_after: number; sample: string[]; version: string;
};
export type Event = { type: string; n?: number; time?: number; content?: string; [k: string]: any };
export type Turn = { id: number; question: string; events: Event[]; answer?: Answer; cards?: Card[]; text?: string; error?: string; done: boolean };
export type Settings = { model: string; version: string; budget: number };
export type Setup = {
  models: { id: string; name: string; about: string; real: boolean; on: boolean }[];
  compaction: { id: string; name: string; about: string; on: boolean }[];
  budgets: number[];
  large: boolean;
  data: { index: string; current: boolean; entries: number; providers: number; directories: number };
};

export async function get<T>(url: string): Promise<T> {
  const r = await fetch(url);
  const x = await r.json();
  if (!r.ok) throw new Error(x.error ?? r.statusText);
  return x;
}

export async function post<T>(url: string, body: unknown): Promise<T> {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const x = await r.json();
  if (!r.ok) throw new Error(x.error ?? r.statusText);
  return x;
}

/** One question; `on` gets every step while it happens. */
export async function ask(body: Settings & { message: string; session: string }, on: (e: Event) => void) {
  const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.json()).error ?? r.statusText);
  const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    const lines = (rest + value).split("\n");
    rest = lines.pop()!;
    for (const line of lines) if (line) on(JSON.parse(line));
  }
}

export const number = (n: number) => n.toLocaleString("en-US");
export const phone = (p: string) => (/^\d{10}$/.test(p) ? `(${p.slice(0, 3)}) ${p.slice(3, 6)}-${p.slice(6)}` : p);
export const percent = (v: number | null | undefined) => (v == null ? "–" : `${(100 * v).toFixed(v > 0 && v < 1 && Math.abs(v * 100 - Math.round(v * 100)) > 0.05 ? 1 : 0)}%`);
export const KINDS: Record<string, string> = {
  exact: "NPI or phone number", name: "Name and place", misspelled: "Misspelled name", "everyday word": "Everyday word (“heart doctor”)",
  filter: "Short list", list_count: "Long list or count", same_name: "Same name", offices: "All offices", no_answer: "Not in the directories",
};
export const kindName = (k: string) => KINDS[k] ?? k.charAt(0).toUpperCase() + k.slice(1);
export const SETTINGS: Record<string, string> = { drop_filler: "Drop filler words", drop_phrases: "Drop whole phrases", near_spellings: "Near spellings tried", every_word_first: "Every word must match first", numbers_decide: "Numbers decide", weights: "Weights of the fields", everyday_list: "Fixed list of everyday words", index_text: "Words in the index", distance: "Distance search", language: "Language search" };
/** The record names settings as the code does. */
export const plainly = (s: string) => s.replace(/\b([a-z]+(?:_[a-z]+)*)(?=: | from )/g, (k) => SETTINGS[k] ?? k).replace(/\b(false|False)\b(?= to |$|,)/g, "off").replace(/\b(true|True)\b(?= to |$|,)/g, "on").replace(/\[1\.0(, 1\.0)+\]/g, "all equal").replace(/\[([\d., ]+)\]/g, (_, w) => w.replace(/\.0\b/g, "").replace(/, /g, " / "));
export const points = (v: number) => { const s = Math.abs(100 * v).toFixed(1); return s === "0.0" ? "0.0" : (v > 0 ? "+" : "−") + s; };
