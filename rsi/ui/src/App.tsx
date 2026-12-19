// One-page layout copied from document_ingestion_workflow: header, source document cards,
// stat cards, a source-page / HTML comparison with a side column, and panels below.
import { Component } from 'react'

type Case = { id: string; doc: string; page: number; split: string; family: string; group?: string; expanded?: boolean; tables: number; rows?: number; has_notes?: boolean; method: string; review: string | null; sample: string | null; cutoff: boolean; judge: { verdict: string; errors: string[] } | null }
type Figure = { name: string; file: string; pages: number; visual_pages: number[] }
type Experiment = { cutoff_runs_left_out?: number; verdict_before_rule_change?: string; reference_passes: number[]; trial_passes: number[]; pages: number; change_per_page: number; low: number; high: number; pages_fixed: string[]; regressions: string[]; verdict: string; cost_usd: number; truncated: number; reference: string }
type Lesson = { id: string; scope: string; text: string; status: string; added_at: string; retired_at?: string; source?: string; proposed_by?: string; experiment?: Experiment }
type Harness = { model: string; dpi: number; max_corrections: number; prompt: string; max_tokens: number; temperature: number; reasoning_effort: string; text_layer?: string }
type Change = { id: string; knob: string; value: unknown; from: unknown; changes?: Record<string, unknown>; why: string; status: string; superseded?: boolean; experiment?: Experiment & { cutoffs: number; reference_cutoffs: number } }
type Final = { pages: number; original: Record<string, { passed: number; pages: number; failed: string[] }> & { cost_usd: number }; tuned: Record<string, { passed: number; pages: number; failed: string[] }> & { cost_usd: number } }
type Phase = { id: string; name: string; gate: string; result: string; ready: boolean; approved_at: string | null }
type Usage = { calls: number; input_tokens: number; output_tokens: number; cost_usd: number }
type VectorPage = { id: string; doc: string; rel_path: string; page: number; pages: number; group: number; folder: string; drawings: number; bucket: string; tables: number; has_text: boolean; img_ratio: number; widgets: number }
type VectorReview = { status: 'quarantine' | 'figure' | 'table-ok'; at: string }
type VectorData = { threshold: number; total_pages: number; unique_docs: number; unique_groups: number; pages: VectorPage[]; reviews: Record<string, VectorReview> }
type VectorFlag = 'all' | 'tables' | 'no-text' | 'mixed-img' | 'reviewed' | 'unreviewed'
type VectorSort = 'drawings-desc' | 'drawings-asc' | 'group' | 'doc'
type State = {
  group: string; frozen_at: string; cases: Case[]; figures: Figure[]; lessons: Lesson[]; harness: Harness
  prices: Record<string, [number, number]>; phases: Phase[]; usage: Record<'tables' | 'figures', Usage>
  results: Record<string, Result>
  experiments: Change[]; final: Final | null; knobs: Record<string, unknown>
  selftest: null | { ran_at: string; cases: number; consistent_cases: number; caught: Record<string, { detected: number; planted: number }> }
  vector_count?: number; vector_docs?: number
}
type Result = { run: string; model: string; passed: boolean; finish?: string; number_recall: number; number_precision: number; word_recall: number; word_precision: number; row_accuracy: number; row_order: number; input_tokens: number; output_tokens: number; cost_usd: number; seconds: number }
type Queue = 'all' | 'sample' | 'cutoff' | 'flagged' | 'unreviewed'
const queues: Record<Queue, (c: Case) => boolean> = {
  all: () => true,
  sample: (c) => !!c.sample && !c.review,
  cutoff: (c) => !!c.cutoff,
  flagged: (c) => !!c.judge && c.judge.verdict !== 'match',
  unreviewed: (c) => !c.review,
}
type CandidateOutput = {
  id: string; run?: string; label?: string; result?: Result
  runs?: { run: string; label: string; passed: boolean; finish: string }[]
  html: string; annotated_html?: string; errors?: string[]
}
type LayoutTable = { index: number; bbox: [number, number, number, number]; method: string; rows: number; cols: number; row_ys: number[]; col_xs: number[] }
type LayoutInfo = { page_width: number; page_height: number; tables: LayoutTable[]; notes_bboxes: { table: number; bbox: [number, number, number, number] }[]; uncaptured_below_words: number }
type SchemaCol = { index: number; header: string; exact_graded: boolean; role: string; non_empty: number; numeric: number }
type TableSchema = { index: number; method: string; rows: number; cols: number; header_row: string[]; header_warning: string; columns: SchemaCol[]; section_rows: string[]; section_row_count: number; notes_words: number; notes_preview: string }
type CaseDetail = { id: string; truth: { tables: { rows: string[][]; notes?: string }[] }; layout?: LayoutInfo; schema?: TableSchema[] }
type TabName = 'tables' | 'heldout' | 'figures' | 'vectors'
type View = {
  state: State | null; error: string; tab: TabName; doc: string; caseId: string; sourceMode: 'png' | 'pdf'; showLayout: boolean; showSchema: boolean; highlightErrors: boolean
  detail: CaseDetail | null; output: CandidateOutput | null; showKey: boolean; queue: Queue; figure: string; page: number; lesson: string; draft: Harness | null
  heldoutSplit: 'all' | 'test' | 'shift'; heldoutOrigin: 'all' | 'expanded' | 'original'; heldoutGroup: string; heldoutFilter: 'all' | 'unreviewed' | 'approved' | 'rejected' | 'header-band' | 'row-rules' | 'find_tables'; heldoutQuery: string
  vectors: VectorData | null; vectorLoading: boolean; vectorId: string; vectorGroup: number; vectorBucket: string; vectorFlag: VectorFlag; vectorSort: VectorSort; vectorQuery: string; vectorImgLoading: boolean
}

const card = 'rounded-2xl border border-white/10 bg-slate-900/70 shadow-2xl shadow-black/20'
const eyebrow = 'text-[10px] font-bold uppercase tracking-[.2em] text-cyan-300'
const wrap = 'mx-auto max-w-[1600px] px-6 lg:px-10'
const field = 'w-full rounded-xl border border-white/10 bg-slate-950 px-3 py-2 text-sm text-slate-200'
const primary = 'rounded-xl bg-cyan-300 px-4 py-2 text-sm font-bold text-slate-950 hover:bg-cyan-200 disabled:bg-slate-700 disabled:text-slate-400'
const quiet = 'rounded-lg border border-cyan-300/30 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-300/10'

const escape = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
const tableHtml = (detail: CaseDetail) =>
  `<style>body{font:14px system-ui;margin:12px;color:#111}table{border-collapse:collapse;width:100%;margin-bottom:16px}td{border:1px solid #999;padding:6px;vertical-align:top}</style>` +
  detail.truth.tables.map((t) => `<table>${t.rows.map((r) => `<tr>${r.map((c) => `<td>${escape(c)}</td>`).join('')}</tr>`).join('')}</table>${t.notes ? `<p><i>Notes under the table:</i> ${escape(t.notes)}</p>` : ''}`).join('')
const short = (name: string) => name.replace(/_072013|-covered-benefits-chart|_Benefit_Summary/g, '').replace(/[_-]+/g, ' ')
const groupCode = (folder?: string) => {
  const m = (folder ?? '').match(/^group-(\d+)-(.+)$/)
  return m ? `G${m[1].padStart(2, '0')}` : 'G??'
}
const groupLabel = (folder?: string) => {
  const m = (folder ?? '').match(/^group-(\d+)-(.+)$/)
  return m ? `G${m[1].padStart(2, '0')} · ${m[2].replace(/-/g, ' ')}` : (folder ?? 'unknown')
}

export class App extends Component<object, View> {
  state: View = {
    state: null, error: '', tab: 'tables', doc: '', caseId: '', sourceMode: 'png', showLayout: true, showSchema: true, highlightErrors: true, detail: null, output: null, showKey: false, queue: 'all', figure: 'ey', page: 0, lesson: '', draft: null,
    heldoutSplit: 'all', heldoutOrigin: 'all', heldoutGroup: 'all', heldoutFilter: 'all', heldoutQuery: '',
    vectors: null, vectorLoading: false, vectorId: '', vectorGroup: 0, vectorBucket: 'all', vectorFlag: 'all', vectorSort: 'drawings-desc', vectorQuery: '', vectorImgLoading: false,
  }

  componentDidMount(): void {
    void this.call('/api/state').then(() => {
      const first = this.state.state?.cases.find((c) => c.split === 'dev') ?? this.state.state?.cases[0]
      if (first) void this.openCase(first.id)
    })
  }

  componentDidUpdate(_: object, prev: View): void {
    if (this.state.tab !== 'heldout' || !this.state.state) return
    const filtersChanged =
      prev.heldoutSplit !== this.state.heldoutSplit ||
      prev.heldoutOrigin !== this.state.heldoutOrigin ||
      prev.heldoutGroup !== this.state.heldoutGroup ||
      prev.heldoutFilter !== this.state.heldoutFilter ||
      prev.heldoutQuery !== this.state.heldoutQuery ||
      prev.tab !== 'heldout'
    if (!filtersChanged) return
    const list = this.filterHeldout(this.state.state)
    if (list.length && !list.some((c) => c.id === this.state.caseId)) {
      void this.openCase(list[0].id)
    }
  }

  private filterHeldout(state: State): Case[] {
    const { heldoutSplit, heldoutOrigin, heldoutGroup, heldoutFilter, heldoutQuery } = this.state
    const q = heldoutQuery.trim().toLowerCase()
    return state.cases.filter((c) => {
      if (c.split !== 'test' && c.split !== 'shift') return false
      if (heldoutSplit !== 'all' && c.split !== heldoutSplit) return false
      if (heldoutOrigin === 'expanded' && !c.expanded) return false
      if (heldoutOrigin === 'original' && c.expanded) return false
      if (heldoutGroup !== 'all' && (c.group ?? 'unknown') !== heldoutGroup) return false
      if (heldoutFilter === 'unreviewed' && c.review) return false
      if (heldoutFilter === 'approved' && c.review !== 'approved') return false
      if (heldoutFilter === 'rejected' && c.review !== 'rejected') return false
      if ((heldoutFilter === 'header-band' || heldoutFilter === 'row-rules' || heldoutFilter === 'find_tables') && c.method !== heldoutFilter) return false
      if (q && !c.id.toLowerCase().includes(q) && !c.doc.toLowerCase().includes(q) && !c.family.toLowerCase().includes(q) && !(c.group ?? '').toLowerCase().includes(q) && !groupCode(c.group).toLowerCase().includes(q)) return false
      return true
    })
  }

  private async loadVectors(): Promise<void> {
    if (this.state.vectors || this.state.vectorLoading) return
    this.setState({ vectorLoading: true })
    try {
      const response = await fetch('/api/vectors')
      if (!response.ok) throw new Error(`/api/vectors returned ${response.status}`)
      const vectors: VectorData = await response.json()
      this.setState({
        vectors,
        vectorLoading: false,
        vectorId: vectors.pages[0]?.id ?? '',
        vectorImgLoading: !!vectors.pages[0],
        error: '',
      })
    } catch (error) {
      this.setState({ vectorLoading: false, error: String(error) })
    }
  }

  private async reviewVector(id: string, status: '' | 'quarantine' | 'figure' | 'table-ok'): Promise<void> {
    try {
      const response = await fetch('/api/vector-review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id, status }),
      })
      if (!response.ok) throw new Error(`/api/vector-review returned ${response.status}`)
      const vectors: VectorData = await response.json()
      this.setState({ vectors, error: '' })
    } catch (error) {
      this.setState({ error: String(error) })
    }
  }

  private selectTab(tab: TabName): void {
    this.setState({ tab })
    if (tab === 'vectors') void this.loadVectors()
    const st = this.state.state
    if (!st) return
    const cur = st.cases.find((c) => c.id === this.state.caseId)
    if (tab === 'heldout' && (!cur || cur.split === 'dev')) {
      const first = st.cases.find((c) => c.split !== 'dev')
      if (first) void this.openCase(first.id)
    } else if (tab === 'tables' && (!cur || cur.split !== 'dev')) {
      const first = st.cases.find((c) => c.split === 'dev')
      if (first) void this.openCase(first.id)
    }
  }

  private async call(url: string, body?: object): Promise<void> {
    try {
      const response = await fetch(url, body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      if (!response.ok) throw new Error(`${url} returned ${response.status}`)
      const state: State = await response.json()
      // Wait until React has applied it: callers read this.state next.
      await new Promise<void>((done) => this.setState({ state, error: '' }, done))
    } catch (error) {
      this.setState({ error: String(error) })
    }
  }

  private async openCase(id: string): Promise<void> {
    const item = this.state.state!.cases.find((c) => c.id === id)!
    this.setState({ caseId: id, doc: item.doc, output: null })
    const detail: CaseDetail = await (await fetch(`/api/case?id=${id}`)).json()
    if (detail.id === this.state.caseId) this.setState({ detail })
    if (this.state.state!.results[id]) {
      const output: CandidateOutput = await (await fetch(`/api/candidate?id=${encodeURIComponent(id)}`)).json()
      if (output.id === this.state.caseId) this.setState({ output })
    }
  }

  private async openRun(id: string, run: string): Promise<void> {
    const output: CandidateOutput = await (await fetch(`/api/candidate?id=${encodeURIComponent(id)}&run=${encodeURIComponent(run)}`)).json()
    if (output.id === this.state.caseId) this.setState({ output, showKey: false })
  }

  render() {
    const { state, tab, error } = this.state
    if (!state) return <div className="min-h-screen bg-slate-950 p-10 text-slate-300">{error || 'Loading…'}</div>
    const devCount = state.cases.filter((c) => c.split === 'dev').length
    const testCount = state.cases.filter((c) => c.split === 'test').length
    const shiftCount = state.cases.filter((c) => c.split === 'shift').length
    const heldoutCount = testCount + shiftCount
    const usage = tab === 'tables' || tab === 'figures' ? state.usage[tab] : null
    const tabLabels: Record<TabName, string> = {
      tables: `Table tuning (${devCount} dev)`,
      heldout: `Held-out sets (${heldoutCount})`,
      figures: 'Figure tuning',
      vectors: `Ultra-dense vectors${state.vector_count ? ` (${state.vector_count})` : ''}`,
    }
    return (
      <div className="min-h-screen bg-slate-950 pb-10 text-slate-100">
        <header className="border-b border-white/10 bg-slate-950/75">
          <div className={`${wrap} flex flex-wrap items-center justify-between gap-6 py-5`}>
            <div className="flex items-center gap-4">
              <div className="grid size-11 place-items-center rounded-2xl bg-cyan-300 text-xl font-black text-slate-950">R</div>
              <div>
                <h1 className="font-display text-lg font-semibold text-white">RSI Document Pipeline</h1>
                <p className="text-sm text-slate-400">{state.group}</p>
              </div>
            </div>
            <div role="tablist" className="flex flex-wrap rounded-xl bg-slate-900 p-1">
              {(['tables', 'heldout', 'figures', 'vectors'] as const).map((name) => (
                <button key={name} role="tab" aria-selected={tab === name} onClick={() => this.selectTab(name)}
                  className={`rounded-lg px-4 py-2 text-sm font-bold ${tab === name ? 'bg-cyan-300 text-slate-950' : 'text-slate-400 hover:text-slate-200'}`}>
                  {tabLabels[name]}
                </button>
              ))}
            </div>
            {usage ? (
              <div className="text-right font-mono text-xs text-slate-400">
                <div className={eyebrow}>{tab} tokens</div>
                {usage.input_tokens.toLocaleString()} in · {usage.output_tokens.toLocaleString()} out · {usage.calls} calls · ${usage.cost_usd.toFixed(4)}
              </div>
            ) : tab === 'heldout' ? (
              <div className="text-right font-mono text-xs text-slate-400">
                <div className={eyebrow}>expanded held-out sets</div>
                {testCount} test · {shiftCount} shift · {devCount} dev untouched
              </div>
            ) : (
              <div className="text-right font-mono text-xs text-slate-400">
                <div className={eyebrow}>vector quarantine</div>
                {(state.vector_count ?? 0).toLocaleString()} pages · {(state.vector_docs ?? 0).toLocaleString()} PDFs · drawings &gt; 1,500
              </div>
            )}
          </div>
        </header>
        {error && <div className={`${wrap} pt-4`}><div className="rounded-xl border border-rose-300/30 bg-rose-300/10 px-4 py-3 text-sm text-rose-100">{error}</div></div>}
        {tab === 'tables' ? this.tables(state) : tab === 'heldout' ? this.heldout(state) : tab === 'figures' ? this.figures(state) : this.vectors()}
      </div>
    )
  }

  private documentCards(items: { key: string; title: string; note: string; badges: string[] }[], selected: string, pick: (key: string) => void, heading: string) {
    return (
      <section className={`${wrap} pt-6`}>
        <div className={`${card} p-5`}>
          <div className={eyebrow}>Source document</div>
          <h2 className="mt-1 text-lg font-semibold text-white">{heading}</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5">
            {items.map((item) => (
              <button key={item.key} onClick={() => pick(item.key)} aria-pressed={selected === item.key}
                className={`rounded-xl border p-3 text-left ${selected === item.key ? 'border-cyan-300 bg-cyan-300/10' : 'border-white/10 bg-slate-950/60'}`}>
                <div className="text-sm font-semibold text-white">{item.title}</div>
                <div className="truncate font-mono text-[10px] text-slate-500">{item.note}</div>
                <div className="mt-2 flex flex-wrap gap-1">{item.badges.map((b) => <span key={b} className="rounded-md bg-white/5 px-2 py-0.5 text-[10px] text-slate-300">{b}</span>)}</div>
              </button>
            ))}
          </div>
        </div>
      </section>
    )
  }

  private sourceControls(pdfUrl: string, page: number, withLayout = false) {
    const { sourceMode, showLayout } = this.state
    const href = `${pdfUrl}#page=${page}`
    return (
      <div className="flex flex-wrap items-center gap-2">
        {withLayout && sourceMode === 'png' && (
          <button
            aria-pressed={showLayout}
            onClick={() => this.setState({ showLayout: !showLayout })}
            className={`rounded-lg border px-2.5 py-1 text-[11px] font-bold transition ${showLayout ? 'border-rose-400 bg-rose-500/20 text-rose-200' : 'border-white/15 text-slate-400 hover:text-slate-200'}`}>
            Layout box: {showLayout ? 'ON' : 'OFF'}
          </button>
        )}
        <div className="flex rounded-lg bg-slate-950 p-0.5 text-[11px]">
          <button
            onClick={() => this.setState({ sourceMode: 'png' })}
            className={`rounded-md px-2 py-0.5 font-bold ${sourceMode === 'png' ? 'bg-cyan-300 text-slate-950' : 'text-slate-400 hover:text-slate-200'}`}>
            PNG
          </button>
          <button
            onClick={() => this.setState({ sourceMode: 'pdf' })}
            className={`rounded-md px-2 py-0.5 font-bold ${sourceMode === 'pdf' ? 'bg-cyan-300 text-slate-950' : 'text-slate-400 hover:text-slate-200'}`}>
            PDF
          </button>
        </div>
        <a href={href} target="_blank" rel="noreferrer" className={quiet}>Open PDF ↗</a>
      </div>
    )
  }

  private annotatedSourceImage(id: string, detail: CaseDetail | null) {
    const layout = detail?.id === id ? detail.layout : undefined
    const show = this.state.showLayout && !!layout
    return (
      <>
        {show && (
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-900/90 px-3 py-1.5 font-mono text-[10px] text-slate-200">
            <div className="flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-sm border-2 border-rose-500 bg-rose-500/15" />Table bbox ({layout.tables.length})</span>
              <span className="inline-flex items-center gap-1"><span className="inline-block h-0.5 w-3 border-t-2 border-dashed border-cyan-400" />Row / col grid</span>
              {layout.notes_bboxes.length > 0 && (
                <span className="inline-flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-sm border-2 border-dashed border-amber-400" />Captured notes</span>
              )}
            </div>
            {layout.uncaptured_below_words > 0 && (
              <span className="rounded bg-amber-400/20 px-1.5 py-0.5 font-bold text-amber-200">
                ⚠ {layout.uncaptured_below_words} words below table (not in notes)
              </span>
            )}
          </div>
        )}
        <div className="relative inline-block w-full">
          <img src={`/api/page.png?id=${id}`} alt={`Source page for ${id}`} className="block w-full rounded bg-white" />
          {show && (
            <svg
              viewBox={`0 0 ${layout.page_width} ${layout.page_height}`}
              preserveAspectRatio="none"
              className="pointer-events-none absolute inset-0 h-full w-full">
              {layout.tables.map((t) => {
                const [x0, y0, x1, y1] = t.bbox
                const w = x1 - x0
                const h = y1 - y0
                const tag = `T${t.index} · ${t.rows}×${t.cols} · ${t.method}`
                const tagW = Math.min(w, tag.length * 6.4 + 12)
                const tagY = Math.max(2, y0 - 16)
                return (
                  <g key={t.index}>
                    {t.row_ys.map((ry, ri) => (
                      <line key={`r-${ri}`} x1={x0} y1={ry} x2={x1} y2={ry} stroke="#06b6d4" strokeWidth={1.1} strokeDasharray="4 3" strokeOpacity={0.75} />
                    ))}
                    {t.col_xs.map((cx, ci) => (
                      <line key={`c-${ci}`} x1={cx} y1={y0} x2={cx} y2={y1} stroke="#06b6d4" strokeWidth={1.3} strokeDasharray="4 3" strokeOpacity={0.85} />
                    ))}
                    <rect x={x0} y={y0} width={w} height={h} fill="rgba(239, 68, 68, 0.04)" stroke="#ef4444" strokeWidth={2.4} />
                    <rect x={x0} y={tagY} width={tagW} height={15} rx={3} fill="#ef4444" />
                    <text x={x0 + 5} y={tagY + 11} fill="#ffffff" fontSize={10} fontFamily="ui-monospace, monospace" fontWeight="700">{tag}</text>
                  </g>
                )
              })}
              {layout.notes_bboxes.map((nb, i) => {
                const [x0, y0, x1, y1] = nb.bbox
                return (
                  <g key={`n-${i}`}>
                    <rect x={x0 - 2} y={y0 - 2} width={x1 - x0 + 4} height={y1 - y0 + 4} fill="rgba(245, 158, 11, 0.08)" stroke="#f59e0b" strokeWidth={2} strokeDasharray="5 3" />
                    <rect x={x0 - 2} y={Math.max(2, y0 - 16)} width={56} height={14} rx={3} fill="#f59e0b" />
                    <text x={x0 + 3} y={Math.max(12, y0 - 6)} fill="#111827" fontSize={9.5} fontFamily="ui-monospace, monospace" fontWeight="700">Notes</text>
                  </g>
                )
              })}
            </svg>
          )}
        </div>
      </>
    )
  }

  private schemaPanel(detail: CaseDetail | null) {
    if (!this.state.showSchema || !detail?.schema?.length) return null
    return (
      <div className="space-y-3 border-b border-white/10 bg-slate-950/70 px-4 py-3 text-xs">
        {detail.schema.map((t) => (
          <div key={t.index} className="rounded-xl border border-white/10 bg-slate-900/90 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded bg-rose-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-rose-200">T{t.index} SCHEMA</span>
                <span className="font-mono text-[11px] font-bold text-white">{t.rows} rows × {t.cols} cols</span>
                <span className="font-mono text-[10px] text-slate-400">{t.method}</span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                <span className="rounded bg-white/5 px-1.5 py-0.5 text-slate-300">section rows: {t.section_row_count}</span>
                <span className={`rounded px-1.5 py-0.5 ${t.notes_words > 0 ? 'bg-amber-300/15 text-amber-200' : 'bg-white/5 text-slate-400'}`}>
                  notes: {t.notes_words > 0 ? `${t.notes_words} words` : 'none'}
                </span>
              </div>
            </div>
            {t.header_warning && (
              <div className="mt-2 rounded-lg border border-amber-300/40 bg-amber-300/15 px-2.5 py-1.5 text-[11px] text-amber-100">
                <b>⚠ Schema warning:</b> {t.header_warning}
              </div>
            )}
            <div className="mt-2 overflow-x-auto">
              <table className="w-full border-collapse text-left font-mono text-[11px]">
                <thead>
                  <tr className="border-b border-white/10 text-[10px] uppercase text-slate-500">
                    <th className="py-1 pr-2">Col</th>
                    <th className="py-1 pr-2">Row 0 (inferred header)</th>
                    <th className="py-1 pr-2">Role</th>
                    <th className="py-1 text-right">Data cells</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {t.columns.map((col) => (
                    <tr key={col.index}>
                      <td className="py-1 pr-2 text-cyan-300">C{col.index}</td>
                      <td className="max-w-[220px] truncate py-1 pr-2 text-slate-200" title={col.header}>{col.header || <span className="italic text-slate-500">(empty)</span>}</td>
                      <td className="py-1 pr-2">
                        <span className={`rounded px-1.5 py-0.5 text-[10px] ${col.exact_graded ? 'bg-cyan-300/15 font-bold text-cyan-200' : 'bg-white/5 text-slate-300'}`}>
                          {col.role}
                        </span>
                      </td>
                      <td className="py-1 text-right text-slate-400">{col.non_empty} ({col.numeric} num)</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {t.section_rows.length > 0 && (
              <div className="mt-2 truncate font-mono text-[10px] text-slate-400">
                Sections: {t.section_rows.join(' · ')}
              </div>
            )}
          </div>
        ))}
      </div>
    )
  }

  private reviewControls(c: Case) {
    const approved = c.review === 'approved'
    const rejected = c.review === 'rejected'
    return (
      <div className="flex flex-wrap items-center gap-2">
        <button
          aria-pressed={approved}
          className={`rounded-lg border px-3 py-1.5 text-xs transition ${approved ? 'border-emerald-300 bg-emerald-400 font-bold text-slate-950 shadow-sm shadow-emerald-400/30' : 'border-emerald-300/35 font-semibold text-emerald-200 hover:bg-emerald-300/15'}`}
          onClick={() => void this.call('/api/review', { id: c.id, status: 'approved' })}>
          {approved ? '✓ Answer is right' : 'Answer is right'}
        </button>
        <button
          aria-pressed={rejected}
          className={`rounded-lg border px-3 py-1.5 text-xs transition ${rejected ? 'border-rose-300 bg-rose-400 font-bold text-slate-950 shadow-sm shadow-rose-400/30' : 'border-rose-300/35 font-semibold text-rose-200 hover:bg-rose-300/15'}`}
          onClick={() => void this.call('/api/review', { id: c.id, status: 'rejected' })}>
          {rejected ? '✗ Answer is wrong' : 'Answer is wrong'}
        </button>
        {c.review && (
          <button
            className="rounded-lg border border-white/15 px-2 py-1 text-[11px] text-slate-400 hover:bg-white/5 hover:text-slate-200"
            onClick={() => void this.call('/api/review', { id: c.id, status: '' })}>
            Clear
          </button>
        )}
      </div>
    )
  }

  private candidate(state: State) {
    const { caseId, detail, output, showKey, highlightErrors } = this.state
    const activeOutput = output?.id === caseId ? output : null
    const result = activeOutput?.result ?? state.results[caseId]
    const cut = !showKey && result?.finish === 'length'
    const has = !showKey && !!result && !!activeOutput && !cut
    const errors = has ? (activeOutput.errors ?? []) : []
    const csp = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">`
    const style = `<style>body{font:14px system-ui;margin:12px;color:#111}table{border-collapse:collapse;width:100%;margin-bottom:16px}td,th{border:1px solid #999;padding:6px;vertical-align:top;text-align:left}.rsi-err-row td,.rsi-err-row th{background:#fef9c3}.rsi-err-row td:first-child,.rsi-err-row th:first-child{border-left:4px solid #eab308}.rsi-err-cell{background:#fef08a !important;box-shadow:inset 0 0 0 2px #ca8a04}.rsi-mark{background:#fde047;color:#111;padding:0 2px;border-radius:3px;font-weight:700}.rsi-tip{margin-top:4px;padding:2px 6px;border-radius:4px;background:#fef08a;border:1px solid #ca8a04;color:#713f12;font:600 11px/1.3 ui-monospace,monospace}.rsi-missing{margin-top:14px;padding:10px 12px;border-radius:8px;background:#fef08a;border:2px solid #ca8a04;color:#713f12;font:12px/1.45 system-ui}.rsi-missing ul{margin:4px 0 0 18px;padding:0}</style>`
    const percent = (n: number) => `${(n * 100).toFixed(n === 1 ? 0 : 1)}%`
    const bodyHtml = has ? (highlightErrors && activeOutput.annotated_html ? activeOutput.annotated_html : activeOutput.html) : ''
    const runs = activeOutput?.runs ?? []
    return (
      <article>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-4 py-2 text-xs font-semibold">
          <span>{has ? `DeepSeek output · ${result.passed ? 'passed' : 'failed'}` : 'Answer key from the PDF’s own text · no model'}</span>
          <div className="flex flex-wrap items-center gap-2">
            {runs.length > 1 && !showKey && (
              <select aria-label="Model run" value={activeOutput?.run ?? ''} onChange={(e) => void this.openRun(caseId, e.target.value)}
                className="rounded-lg border border-white/10 bg-slate-950 px-2 py-1 font-mono text-[11px] text-slate-200">
                {runs.map((r) => (
                  <option key={r.run} value={r.run}>
                    {r.label || r.run} · {r.finish === 'length' ? 'cutoff' : r.passed ? 'pass' : 'FAIL'}
                  </option>
                ))}
              </select>
            )}
            {has && !result.passed && (
              <button
                className={`rounded-lg border px-2.5 py-1 text-xs font-semibold ${highlightErrors ? 'border-yellow-300 bg-yellow-300/20 text-yellow-200' : 'border-white/15 text-slate-400 hover:text-slate-200'}`}
                onClick={() => this.setState({ highlightErrors: !highlightErrors })}>
                Highlight errors: {highlightErrors ? 'ON' : 'OFF'}
              </button>
            )}
            {detail?.schema?.length && (
              <button
                aria-pressed={this.state.showSchema}
                className={`rounded-lg border px-2.5 py-1 text-xs font-semibold ${this.state.showSchema ? 'border-cyan-300 bg-cyan-300/20 text-cyan-200' : 'border-white/15 text-slate-400 hover:text-slate-200'}`}
                onClick={() => this.setState({ showSchema: !this.state.showSchema })}>
                Schema: {this.state.showSchema ? 'ON' : 'OFF'}
              </button>
            )}
            {result && <button className={quiet} onClick={() => this.setState({ showKey: !showKey })}>{showKey ? 'Show model output' : 'Show answer key'}</button>}
          </div>
        </div>
        {has && <div className={`border-b border-white/10 px-4 py-2 font-mono text-[10px] ${result.passed ? 'text-emerald-200' : 'text-rose-200'}`}>
          numbers {percent(result.number_recall)}/{percent(result.number_precision)} · words {percent(result.word_recall)}/{percent(result.word_precision)} · rows {percent(result.row_accuracy)} · order {percent(result.row_order)} · {result.input_tokens}+{result.output_tokens} tokens · ${result.cost_usd.toFixed(5)} · {result.seconds}s
        </div>}
        {has && errors.length > 0 && highlightErrors && (
          <div className="border-b border-yellow-300/40 bg-yellow-300/15 px-4 py-2.5 text-xs text-yellow-100">
            <div className="font-bold uppercase tracking-wider text-[10px] text-yellow-300">Errors highlighted in yellow ({errors.length})</div>
            <ul className="mt-1 list-disc space-y-0.5 pl-4 font-mono text-[11px]">
              {errors.map((err, i) => <li key={i}>{err}</li>)}
            </ul>
          </div>
        )}
        {cut && <div className="border-b border-amber-300/30 bg-amber-300/10 px-4 py-3 text-xs text-amber-100">Cut off: DeepSeek used all {result!.output_tokens.toLocaleString()} output tokens before writing any answer. This is a harness limit, not a wrong answer, and these runs are left out when judging a lesson.</div>}
        {this.schemaPanel(detail)}
        <div className="h-[720px] bg-[#e8eaec] p-2">{detail && <iframe title={has ? 'Model output' : 'Answer key'} sandbox="allow-same-origin" srcDoc={has ? csp + style + bodyHtml : tableHtml(detail)} className="h-full w-full rounded bg-white" />}</div>
      </article>
    )
  }

  // Previous / Next through every case in the chosen queue, across documents.
  private stepper(state: State, pool: Case[]) {
    const { queue, caseId } = this.state
    const list = pool.filter(queues[queue])
    const order = pool.map((c) => c.id)
    const here = order.indexOf(caseId)
    const previous = [...list].reverse().find((c) => order.indexOf(c.id) < here)
    const next = list.find((c) => order.indexOf(c.id) > here)
    const count = (name: Queue) => pool.filter(queues[name]).length
    return (
      <div className="flex w-full flex-wrap items-center gap-2 border-b border-white/10 px-5 py-3">
        <button className={primary} disabled={!previous} onClick={() => void this.openCase(previous!.id)}>← Previous</button>
        <button className={primary} disabled={!next} onClick={() => void this.openCase(next!.id)}>Next →</button>
        <select aria-label="Review queue" value={queue} className="rounded-xl border border-white/10 bg-slate-950 px-3 py-2 text-xs font-bold"
          onChange={(e) => {
            const chosen = e.target.value as Queue
            this.setState({ queue: chosen })
            const first = pool.find(queues[chosen])
            if (first && !pool.some((c) => c.id === caseId && queues[chosen](c))) void this.openCase(first.id)
          }}>
          <option value="all">All dev pages ({count('all')})</option>
          <option value="sample">Review sample ({count('sample')} left of {pool.filter((c) => c.sample).length})</option>
          <option value="cutoff">Cut off in the latest run ({count('cutoff')})</option>
          <option value="flagged">Flagged by Gemini ({count('flagged')})</option>
          <option value="unreviewed">Not marked by you ({count('unreviewed')})</option>
        </select>
        {this.verdict(state)}
      </div>
    )
  }

  private verdict(state: State) {
    const current = state.cases.find((c) => c.id === this.state.caseId)
    const judge = current?.judge
    const sample = current?.sample && <span className="rounded-md bg-cyan-300/15 px-2 py-1 text-xs font-bold text-cyan-200">In review sample: {current.sample}</span>
    if (!judge) return <>{sample}<span className="text-xs text-slate-500">Gemini has not checked this answer.</span></>
    if (judge.verdict === 'match') return <>{sample}<span className="rounded-md bg-emerald-300/10 px-2 py-1 text-xs font-bold text-emerald-200">Gemini: matches the page</span></>
    return <>{sample}<span className="rounded-md bg-amber-300/15 px-2 py-1 text-xs font-bold text-amber-200">Gemini flag: {judge.errors.join(' · ') || judge.verdict}</span></>
  }

  private tables(state: State) {
    const { doc, caseId, lesson } = this.state
    const draft = this.state.draft ?? state.harness
    const devCases = state.cases.filter((c) => c.split === 'dev')
    const docs = [...new Set(devCases.map((c) => c.doc))].map((name) => {
      const cases = devCases.filter((c) => c.doc === name)
      return { key: name, title: short(name), note: cases[0].family, badges: ['dev · frozen', `${cases.length} pages`, `${cases.filter((c) => c.review === 'approved').length} approved`] }
    })
    const pages = devCases.filter((c) => c.doc === doc)
    const current = devCases.find((c) => c.id === caseId)
    const caught = state.selftest ? Object.entries(state.selftest.caught) : []
    const price = state.prices[draft.model]
    return (
      <>
        {this.documentCards(docs, doc, (name) => void this.openCase(devCases.find((c) => c.doc === name)!.id), `${devCases.length} frozen dev table pages (untouched · held-out test & shift live in the Held-out sets tab)`)}

        <section className={`${wrap} pt-6`}>
          <div className={`${card} grid gap-px overflow-hidden bg-white/10 sm:grid-cols-3 lg:grid-cols-6`}>
            {caught.map(([name, value]) => (
              <div key={name} className="bg-slate-900 p-4">
                <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500">{name.replace(/_/g, ' ')}</div>
                <div className={`mt-1 text-xl font-semibold ${value.detected === value.planted ? 'text-emerald-300' : 'text-amber-300'}`}>{value.detected}/{value.planted}</div>
                <div className="text-[10px] text-slate-500">planted errors caught</div>
              </div>
            ))}
          </div>
        </section>

        <main className={`${wrap} grid gap-6 pt-6 xl:grid-cols-[minmax(0,1fr)_380px]`}>
          <section className={`${card} min-w-0`}>
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
              <div>
                <div className={eyebrow}>Visual diff</div>
                <h2 className="text-lg font-semibold text-white">Source page ↔ answer key</h2>
              </div>
              <select aria-label="Case page" value={caseId} onChange={(e) => void this.openCase(e.target.value)} className="rounded-xl border border-white/10 bg-slate-950 px-3 py-2 text-xs font-bold">
                {pages.map((c) => <option key={c.id} value={c.id}>{c.id} · page {c.page} · {c.review ?? 'not reviewed'}{queues.flagged(c) ? ' · ⚑' : ''}</option>)}
              </select>
              {current && <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-[10px] text-slate-500">{current.method}</span>
                {this.reviewControls(current)}
              </div>}
            </div>
            {this.stepper(state, devCases)}
            <div className="grid lg:grid-cols-2">
              <article className="border-white/10 lg:border-r">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-4 py-2 text-xs font-semibold">
                  <span>Authoritative source{current ? ` · p.${current.page}` : ''}</span>
                  {current && this.sourceControls(`/api/case.pdf?id=${encodeURIComponent(current.id)}`, current.page, true)}
                </div>
                <div className="h-[720px] overflow-auto bg-[#e8eaec] p-2">
                  {current && (this.state.sourceMode === 'pdf'
                    ? <iframe key={`${current.id}-pdf`} title={`Source PDF for ${current.id}`} src={`/api/case.pdf?id=${encodeURIComponent(current.id)}#page=${current.page}`} className="h-full w-full rounded bg-white" />
                    : this.annotatedSourceImage(current.id, this.state.detail))}
                </div>
              </article>
              {this.candidate(state)}
            </div>
          </section>
          {this.phases(state)}
        </main>

        <section className={`${wrap} grid gap-6 pt-6 lg:grid-cols-2`}>
          <div className={`${card} p-5`}>
            <div className={eyebrow}>Lessons</div>
            <h2 className="text-lg font-semibold text-white">What the loop remembers</h2>
            <p className="mt-1 text-xs text-slate-400">A lesson is tested on all dev pages, three runs, against the baseline. “kept” needs a clear gain and no regressions; “inconclusive” is yours to settle.</p>
            <ul className="mt-3 space-y-2">
              {state.lessons.filter((l) => !l.retired_at).map((l) => {
                const e = l.experiment
                const tone = l.status === 'kept' ? 'bg-emerald-300/15 text-emerald-200' : l.status === 'rejected' ? 'bg-rose-300/15 text-rose-200' : 'bg-amber-300/15 text-amber-200'
                return (
                  <li key={l.id} className="rounded-xl border border-white/10 bg-slate-950/60 p-3 text-sm">
                    <div className="flex items-start justify-between gap-3">
                      <span>{l.text}</span>
                      <button className={quiet} onClick={() => void this.call('/api/lessons', { retire: l.id })}>Retire</button>
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                      <span className={`rounded-md px-2 py-0.5 font-bold ${tone}`}>{l.status}</span>
                      {l.source && <span className="text-slate-500">{l.source}</span>}
                    </div>
                    {e ? (
                      <div className="mt-2 rounded-lg bg-slate-900 p-2 font-mono text-[11px] text-slate-300">
                        <div>dev passes per run: {e.reference_passes.join(', ')} → {e.trial_passes.join(', ')} of {e.pages}</div>
                        <div>change per page {e.change_per_page >= 0 ? '+' : ''}{(e.change_per_page * 100).toFixed(1)}% (95% interval {(e.low * 100).toFixed(1)}% to {(e.high * 100).toFixed(1)}%)</div>
                        <div>fixed: {e.pages_fixed.join(', ') || 'none'} · regressions: {e.regressions.join(', ') || 'none'} · cut-off runs left out: {e.cutoff_runs_left_out ?? e.truncated} · ${e.cost_usd.toFixed(2)}</div>
                        {l.status === 'inconclusive' && <div className="mt-2 flex gap-2 font-sans">
                          <button className={quiet} onClick={() => void this.call('/api/lessons', { decide: l.id, verdict: 'kept' })}>Keep it</button>
                          <button className={quiet} onClick={() => void this.call('/api/lessons', { decide: l.id, verdict: 'rejected' })}>Reject it</button>
                        </div>}
                      </div>
                    ) : l.status === 'untested' && <div className="mt-2 font-mono text-[11px] text-slate-500">.venv/bin/python pipeline.py estimate {l.id}</div>}
                  </li>
                )
              })}
              {!state.lessons.some((l) => !l.retired_at) && <li className="text-sm text-slate-500">None yet. They come from scored failures.</li>}
            </ul>
            <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (lesson.trim()) { void this.call('/api/lessons', { text: lesson }); this.setState({ lesson: '' }) } }}>
              <input className={field} value={lesson} onChange={(e) => this.setState({ lesson: e.target.value })} placeholder="e.g. Keep the header row of every table" aria-label="New lesson" />
              <button className={primary}>Add</button>
            </form>
          </div>

          <div className={`${card} p-5`}>
            <div className={eyebrow}>Harness</div>
            <h2 className="text-lg font-semibold text-white">What the autotuner may change</h2>
            <div className="mt-3 grid grid-cols-3 gap-3 text-xs text-slate-400">
              <label className="col-span-3">DeepSeek model
                <select className={field} value={draft.model} onChange={(e) => this.setState({ draft: { ...draft, model: e.target.value } })}>
                  {Object.keys(state.prices).map((m) => <option key={m}>{m}</option>)}
                </select>
                {price && <span className="font-mono">${price[0]} in · ${price[1]} out per million tokens</span>}
              </label>
              <label>DPI<input type="number" min={72} max={300} className={field} value={draft.dpi} onChange={(e) => this.setState({ draft: { ...draft, dpi: Number(e.target.value) } })} /></label>
              <label>Output limit (tokens)<input type="number" min={1000} max={64000} step={1000} className={field} value={draft.max_tokens} onChange={(e) => this.setState({ draft: { ...draft, max_tokens: Number(e.target.value) } })} /></label>
              <label>Reasoning<select className={field} value={draft.reasoning_effort} onChange={(e) => this.setState({ draft: { ...draft, reasoning_effort: e.target.value } })}>{['default', 'low', 'medium', 'high'].map((v) => <option key={v}>{v}</option>)}</select></label>
              <label>Text layer<select className={field} value={draft.text_layer ?? 'off'} onChange={(e) => this.setState({ draft: { ...draft, text_layer: e.target.value } })}>{['off', 'words'].map((v) => <option key={v}>{v}</option>)}</select></label>
              <label>Temperature<input type="number" min={0} max={1} step={0.1} className={field} value={draft.temperature} onChange={(e) => this.setState({ draft: { ...draft, temperature: Number(e.target.value) } })} /></label>
              <label>Max corrections<input type="number" min={0} max={3} className={field} value={draft.max_corrections} onChange={(e) => this.setState({ draft: { ...draft, max_corrections: Number(e.target.value) } })} /></label>
              <label className="col-span-3">Prompt<textarea rows={4} className={field} value={draft.prompt} onChange={(e) => this.setState({ draft: { ...draft, prompt: e.target.value } })} /></label>
            </div>
            <div className="mt-3 flex gap-2">
              <button className={primary} disabled={!this.state.draft} onClick={() => void this.call('/api/harness', draft).then(() => this.setState({ draft: null }))}>Save harness</button>
              <span className="self-center font-mono text-[11px] text-slate-500">.venv/bin/python pipeline.py propose</span>
            </div>
          </div>
        </section>

        <section className={`${wrap} pt-6`}>
          <div className={`${card} p-5`}>
            <div className={eyebrow}>Autotune</div>
            <h2 className="text-lg font-semibold text-white">Harness changes proposed and tested</h2>
            <p className="mt-1 text-xs text-slate-400">DeepSeek may propose one change from a fixed list (output limit, reasoning, resolution, temperature, prompt wording). It cannot touch the scorer, the cases or the budget. Cut-off runs count against a change here, because the harness is what causes them.</p>
            <ul className="mt-3 space-y-2">
              {state.experiments.map((x) => {
                const e = x.experiment
                const tone = x.status === 'kept' ? 'bg-emerald-300/15 text-emerald-200' : x.status === 'rejected' || x.status === 'refused' ? 'bg-rose-300/15 text-rose-200' : 'bg-amber-300/15 text-amber-200'
                const show = (v: unknown) => (typeof v === 'string' && v.length > 60 ? `“${v.slice(0, 60)}…”` : String(v))
                const entries = x.changes ? Object.entries(x.changes) : [[x.knob, x.value] as const]
                const fromMap = (x.from && typeof x.from === 'object') ? x.from as Record<string, unknown> : null
                return (
                  <li key={x.id} className="rounded-xl border border-white/10 bg-slate-950/60 p-3 text-sm">
                    <div>
                      {entries.map(([k, v], i) => (
                        <span key={k}>{i > 0 && ' · '}<span className="font-mono text-cyan-200">{k}</span>: {show(fromMap ? fromMap[k] : x.from)} → <b>{show(v)}</b></span>
                      ))}
                      <span className={`ml-2 rounded-md px-2 py-0.5 text-xs font-bold ${tone}`}>{x.status}</span>
                      {x.superseded && <span className="ml-1 rounded-md bg-slate-700/60 px-2 py-0.5 text-[10px] text-slate-300">superseded</span>}
                    </div>
                    <div className="mt-1 text-xs text-slate-400">{x.why}</div>
                    {e ? (
                      <div className="mt-2 rounded-lg bg-slate-900 p-2 font-mono text-[11px] text-slate-300">
                        <div>dev passes per run: {e.reference_passes.join(', ')} → {e.trial_passes.join(', ')} of {e.pages}</div>
                        <div>change per page {e.change_per_page >= 0 ? '+' : ''}{(e.change_per_page * 100).toFixed(1)}% (95% interval {(e.low * 100).toFixed(1)}% to {(e.high * 100).toFixed(1)}%)</div>
                        <div>fixed: {e.pages_fixed.join(', ') || 'none'} · regressions: {e.regressions.join(', ') || 'none'} · cut-off runs {e.reference_cutoffs} → {e.cutoffs} · ${e.cost_usd.toFixed(2)}</div>
                        {x.status === 'inconclusive' && <div className="mt-2 flex gap-2 font-sans">
                          <button className={quiet} onClick={() => void this.call('/api/lessons', { decide_experiment: x.id, verdict: 'kept' })}>Keep it</button>
                          <button className={quiet} onClick={() => void this.call('/api/lessons', { decide_experiment: x.id, verdict: 'rejected' })}>Reject it</button>
                        </div>}
                      </div>
                    ) : x.status === 'proposed' && <div className="mt-2 font-mono text-[11px] text-slate-500">.venv/bin/python pipeline.py experiment {x.id} --estimate</div>}
                  </li>
                )
              })}
              {!state.experiments.length && <li className="text-sm text-slate-500">None yet.</li>}
            </ul>
            {state.final && <div className="mt-3 rounded-xl border border-cyan-300/30 bg-cyan-300/5 p-3 text-sm text-slate-200">
              <div className="font-semibold text-white">Final test, scored once</div>
              <div className="mt-1 font-mono text-xs">original harness: test {state.final.original.test.passed}/{state.final.original.test.pages}, shift {state.final.original.shift.passed}/{state.final.original.shift.pages}</div>
              <div className="font-mono text-xs">tuned harness: test {state.final.tuned.test.passed}/{state.final.tuned.test.pages}, shift {state.final.tuned.shift.passed}/{state.final.tuned.shift.pages}</div>
            </div>}
          </div>
        </section>
      </>
    )
  }

  private phases(state: State) {
    return (
      <aside className={`${card} min-w-0 self-start p-5`}>
        <div className={eyebrow}>Phase gates</div>
        <h2 className="text-lg font-semibold text-white">Stop, measure, approve</h2>
        <ol className="mt-3 space-y-3">
          {state.phases.map((phase, index) => {
            const open = state.phases.slice(0, index).every((p) => p.approved_at)
            return (
              <li key={phase.id} className={`rounded-xl border p-3 ${phase.approved_at ? 'border-emerald-300/40 bg-emerald-300/5' : 'border-white/10 bg-slate-950/60'}`}>
                <div className="text-sm font-semibold text-white">{phase.id}. {phase.name}</div>
                <div className="mt-1 text-xs text-slate-400">Pass: {phase.gate}</div>
                <div className="mt-1 text-xs text-cyan-100">{phase.result}</div>
                {phase.approved_at
                  ? <div className="mt-2 text-xs font-bold text-emerald-300">Approved {phase.approved_at.slice(0, 10)}</div>
                  : phase.ready && open && <button className={`${primary} mt-2`} onClick={() => void this.call('/api/approve', { phase: phase.id })}>Approve phase {phase.id}</button>}
              </li>
            )
          })}
        </ol>
      </aside>
    )
  }

  private heldout(state: State) {
    const { caseId, heldoutSplit, heldoutOrigin, heldoutGroup, heldoutFilter, heldoutQuery } = this.state
    const heldoutCases = state.cases.filter((c) => c.split === 'test' || c.split === 'shift')
    const testCases = heldoutCases.filter((c) => c.split === 'test')
    const shiftCases = heldoutCases.filter((c) => c.split === 'shift')
    const devCount = state.cases.filter((c) => c.split === 'dev').length
    const expandedTest = testCases.filter((c) => c.expanded).length
    const expandedShift = shiftCases.filter((c) => c.expanded).length
    const uniqueDocs = new Set(heldoutCases.map((c) => c.doc)).size
    const shiftGroups = new Set(shiftCases.map((c) => c.group ?? 'unknown'))
    const approvedCount = heldoutCases.filter((c) => c.review === 'approved').length
    const rejectedCount = heldoutCases.filter((c) => c.review === 'rejected').length

    const groupCounts = (list: Case[]) => {
      const m = new Map<string, number>()
      for (const c of list) {
        const g = c.group ?? 'unknown'
        m.set(g, (m.get(g) ?? 0) + 1)
      }
      return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0]))
    }
    const testGroups = groupCounts(testCases)
    const shiftGroupList = groupCounts(shiftCases)
    const allGroups = groupCounts(heldoutCases)

    const filtered = this.filterHeldout(state)

    const selected = filtered.find((c) => c.id === caseId) ?? filtered[0] ?? null
    const selectedIndex = selected ? filtered.findIndex((c) => c.id === selected.id) : -1
    const prev = selectedIndex > 0 ? filtered[selectedIndex - 1] : null
    const next = selectedIndex >= 0 && selectedIndex < filtered.length - 1 ? filtered[selectedIndex + 1] : null
    const selftestPlanted = state.selftest ? Object.values(state.selftest.caught).reduce((a, v) => a + v.planted, 0) : 0
    const selftestCaught = state.selftest ? Object.values(state.selftest.caught).reduce((a, v) => a + v.detected, 0) : 0

    const stats = [
      {
        label: 'Held-out total',
        value: String(heldoutCases.length),
        sub: `${uniqueDocs} unseen PDFs · ${devCount} dev untouched`,
        tone: 'text-white',
        active: heldoutSplit === 'all' && heldoutOrigin === 'all' && heldoutGroup === 'all',
        onClick: () => this.setState({ heldoutSplit: 'all', heldoutOrigin: 'all', heldoutGroup: 'all' }),
      },
      {
        label: 'test · in-group',
        value: String(testCases.length),
        sub: `16 → ${testCases.length} (+${expandedTest} unseen G11/G18) · 1p = ${(100 / Math.max(testCases.length, 1)).toFixed(1)}%`,
        tone: 'text-cyan-300',
        active: heldoutSplit === 'test' && heldoutGroup === 'all',
        onClick: () => this.setState({ heldoutSplit: heldoutSplit === 'test' ? 'all' : 'test', heldoutGroup: 'all' }),
      },
      {
        label: 'shift · cross-group',
        value: String(shiftCases.length),
        sub: `3 → ${shiftCases.length} (+${expandedShift} across ${shiftGroups.size} groups) · 1p = ${(100 / Math.max(shiftCases.length, 1)).toFixed(1)}%`,
        tone: 'text-amber-300',
        active: heldoutSplit === 'shift' && heldoutGroup === 'all',
        onClick: () => this.setState({ heldoutSplit: heldoutSplit === 'shift' ? 'all' : 'shift', heldoutGroup: 'all' }),
      },
      {
        label: 'New unseen added',
        value: `+${expandedTest + expandedShift}`,
        sub: `+${expandedTest} test · +${expandedShift} shift quarantined`,
        tone: 'text-emerald-300',
        active: heldoutOrigin === 'expanded',
        onClick: () => this.setState({ heldoutOrigin: heldoutOrigin === 'expanded' ? 'all' : 'expanded' }),
      },
      {
        label: 'Scorer selftest',
        value: state.selftest ? `${state.selftest.consistent_cases}/${state.selftest.cases}` : '—',
        sub: state.selftest ? `${selftestCaught.toLocaleString()}/${selftestPlanted.toLocaleString()} planted errors caught` : 'not run',
        tone: 'text-emerald-200',
        active: false,
        onClick: () => {},
      },
      {
        label: 'Human review',
        value: `${approvedCount}/${heldoutCases.length}`,
        sub: `${rejectedCount} rejected · ${heldoutCases.length - approvedCount - rejectedCount} unreviewed`,
        tone: 'text-slate-200',
        active: heldoutFilter === 'unreviewed',
        onClick: () => this.setState({ heldoutFilter: heldoutFilter === 'unreviewed' ? 'all' : 'unreviewed' }),
      },
    ]

    return (
      <>
        <section className={`${wrap} pt-6`}>
          <div className={`${card} grid gap-px overflow-hidden bg-white/10 sm:grid-cols-3 lg:grid-cols-6`}>
            {stats.map((s) => (
              <button key={s.label} onClick={s.onClick}
                className={`p-4 text-left transition ${s.active ? 'bg-cyan-300/10 ring-1 ring-inset ring-cyan-300/40' : 'bg-slate-900 hover:bg-slate-800/80'}`}>
                <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400">{s.label}</div>
                <div className={`mt-1 text-xl font-semibold ${s.tone}`}>{s.value}</div>
                <div className="text-[10px] text-slate-500">{s.sub}</div>
              </button>
            ))}
          </div>
        </section>

        <section className={`${wrap} pt-6`}>
          <div className={`${card} p-5`}>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className={eyebrow}>Expanded held-out evaluation sets · one-shot final</div>
                <h2 className="mt-1 text-lg font-semibold text-white">
                  test ({testCases.length} pages · in-group G11/G18) &amp; shift ({shiftCases.length} pages · {shiftGroups.size} corpus groups)
                </h2>
                <p className="mt-1 text-xs text-slate-400">
                  All {devCount} frozen <span className="font-mono text-slate-200">dev</span> pages remain untouched in Table tuning. Every newly added held-out page passed the 4-rule quarantine filter (native text, 0 widgets, img ≤ 15%, drawings ≤ 1,500) and <span className="font-mono text-slate-200">core.py selftest</span>.
                </p>
              </div>
              {state.final ? (
                <div className="rounded-xl border border-emerald-300/30 bg-emerald-300/10 px-4 py-2 font-mono text-xs text-emerald-100">
                  <div>Final scored · test: {state.final.original.test.passed}/{state.final.original.test.pages} → <b>{state.final.tuned.test.passed}/{state.final.tuned.test.pages}</b></div>
                  <div>shift: {state.final.original.shift.passed}/{state.final.original.shift.pages} → <b>{state.final.tuned.shift.passed}/{state.final.tuned.shift.pages}</b></div>
                </div>
              ) : (
                <div className="rounded-xl border border-cyan-300/25 bg-cyan-300/5 px-4 py-2 text-right">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-cyan-300">One-shot evaluation ready</div>
                  <div className="font-mono text-xs text-slate-300">.venv/bin/python pipeline.py final</div>
                  <div className="font-mono text-[10px] text-slate-500">{heldoutCases.length} pages × 2 harnesses (~$0.95–$1.10)</div>
                </div>
              )}
            </div>

            <div className="mt-4 space-y-2.5 border-t border-white/10 pt-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="w-28 shrink-0 rounded-md bg-cyan-300/15 px-2 py-1 text-center font-mono text-[10px] font-bold uppercase text-cyan-200">
                  TEST ({testCases.length})
                </span>
                {testGroups.map(([g, n]) => {
                  const active = heldoutSplit === 'test' && heldoutGroup === g
                  return (
                    <button key={`test-${g}`}
                      onClick={() => this.setState({ heldoutSplit: active ? 'all' : 'test', heldoutGroup: active ? 'all' : g })}
                      className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${active ? 'border-cyan-300 bg-cyan-300/20 text-white' : 'border-white/10 bg-slate-950/60 text-slate-300 hover:border-cyan-300/40'}`}>
                      <span className="font-mono font-bold text-cyan-300">{groupCode(g)}</span> {g.replace(/^group-\d+-/, '').replace(/-/g, ' ')} <span className="font-mono text-slate-400">({n})</span>
                    </button>
                  )
                })}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="w-28 shrink-0 rounded-md bg-amber-300/15 px-2 py-1 text-center font-mono text-[10px] font-bold uppercase text-amber-200">
                  SHIFT ({shiftCases.length})
                </span>
                {shiftGroupList.map(([g, n]) => {
                  const active = heldoutSplit === 'shift' && heldoutGroup === g
                  return (
                    <button key={`shift-${g}`}
                      onClick={() => this.setState({ heldoutSplit: active ? 'all' : 'shift', heldoutGroup: active ? 'all' : g })}
                      className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${active ? 'border-amber-300 bg-amber-300/20 text-white' : 'border-white/10 bg-slate-950/60 text-slate-300 hover:border-amber-300/40'}`}>
                      <span className="font-mono font-bold text-amber-300">{groupCode(g)}</span> {g.replace(/^group-\d+-/, '').replace(/-/g, ' ')} <span className="font-mono text-slate-400">({n})</span>
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <select aria-label="Filter held-out split" value={heldoutSplit} onChange={(e) => this.setState({ heldoutSplit: e.target.value as 'all' | 'test' | 'shift' })} className={field}>
                <option value="all">All held-out splits ({heldoutCases.length})</option>
                <option value="test">test · in-group G11/G18 ({testCases.length})</option>
                <option value="shift">shift · cross-group 10 groups ({shiftCases.length})</option>
              </select>
              <select aria-label="Filter held-out origin" value={heldoutOrigin} onChange={(e) => this.setState({ heldoutOrigin: e.target.value as 'all' | 'expanded' | 'original' })} className={field}>
                <option value="all">All origins ({heldoutCases.length})</option>
                <option value="expanded">New expanded unseen (+{expandedTest + expandedShift})</option>
                <option value="original">Original held-out ({heldoutCases.length - expandedTest - expandedShift})</option>
              </select>
              <select aria-label="Filter held-out group" value={heldoutGroup} onChange={(e) => this.setState({ heldoutGroup: e.target.value })} className={field}>
                <option value="all">All corpus groups ({allGroups.length})</option>
                {allGroups.map(([g, n]) => (
                  <option key={g} value={g}>{groupLabel(g)} ({n})</option>
                ))}
              </select>
              <select aria-label="Filter held-out method or review" value={heldoutFilter} onChange={(e) => this.setState({ heldoutFilter: e.target.value as View['heldoutFilter'] })} className={field}>
                <option value="all">All methods &amp; reviews</option>
                <option value="unreviewed">Unreviewed ({heldoutCases.length - approvedCount - rejectedCount})</option>
                <option value="approved">Approved ({approvedCount})</option>
                <option value="rejected">Rejected ({rejectedCount})</option>
                <option value="row-rules">Method: row-rules</option>
                <option value="find_tables">Method: find_tables</option>
                <option value="header-band">Method: header-band</option>
              </select>
              <div className="flex gap-2">
                <input aria-label="Search held-out pages" className={field} value={heldoutQuery} placeholder="Search ID, PDF, or group…" onChange={(e) => this.setState({ heldoutQuery: e.target.value })} />
                {(heldoutSplit !== 'all' || heldoutOrigin !== 'all' || heldoutGroup !== 'all' || heldoutFilter !== 'all' || heldoutQuery) && (
                  <button className={quiet} onClick={() => this.setState({ heldoutSplit: 'all', heldoutOrigin: 'all', heldoutGroup: 'all', heldoutFilter: 'all', heldoutQuery: '' })}>Reset</button>
                )}
              </div>
            </div>
          </div>
        </section>

        <main className={`${wrap} grid gap-6 pt-6 lg:grid-cols-[310px_minmax(0,1fr)]`}>
          <section className={`${card} flex max-h-[240px] flex-col overflow-hidden lg:h-[820px] lg:max-h-none`}>
            <div className="flex items-center justify-between border-b border-white/10 px-4 py-3 text-xs font-semibold text-slate-300">
              <span>Held-out pages ({filtered.length} of {heldoutCases.length})</span>
              <button
                onClick={() => document.getElementById('heldout-inspector')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                className="font-mono text-[10px] text-cyan-300 hover:underline lg:hidden">
                Jump to viewer ↓
              </button>
            </div>
            <div className="flex-1 divide-y divide-white/5 overflow-auto">
              {filtered.map((c) => {
                const active = selected?.id === c.id
                const res = state.results[c.id]
                return (
                  <button key={c.id} onClick={() => {
                    void this.openCase(c.id)
                    if (window.innerWidth < 1024) {
                      document.getElementById('heldout-inspector')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                    }
                  }}
                    className={`w-full px-4 py-3 text-left transition ${active ? 'bg-cyan-300/15' : 'hover:bg-white/5'}`}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase ${c.split === 'test' ? 'bg-cyan-300/20 text-cyan-200' : 'bg-amber-300/20 text-amber-200'}`}>
                          {c.split}
                        </span>
                        <span className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-bold ${c.expanded ? 'bg-emerald-300/15 text-emerald-200' : 'bg-slate-700/70 text-slate-300'}`}>
                          {c.expanded ? 'NEW UNSEEN' : 'ORIG'}
                        </span>
                        <span className="rounded bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-slate-200">{groupCode(c.group)}</span>
                      </div>
                      <span className="font-mono text-[10px] text-slate-500">p.{c.page}</span>
                    </div>
                    <div className="mt-1.5 truncate text-sm font-semibold text-white">{short(c.doc)}</div>
                    <div className="mt-0.5 truncate font-mono text-[10px] text-slate-500">{c.id} · {c.method}{c.rows ? ` · ${c.rows} rows` : ''}</div>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {c.has_notes && <span className="rounded bg-sky-300/15 px-1.5 py-0.5 font-mono text-[10px] text-sky-200">footnotes</span>}
                      {c.review === 'approved' && <span className="rounded bg-emerald-300/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-200">approved</span>}
                      {c.review === 'rejected' && <span className="rounded bg-rose-300/15 px-1.5 py-0.5 text-[10px] font-bold text-rose-200">rejected</span>}
                      {res && <span className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-bold ${res.passed ? 'bg-emerald-300/15 text-emerald-200' : 'bg-rose-300/15 text-rose-200'}`}>{res.passed ? 'passed' : 'failed'}</span>}
                    </div>
                  </button>
                )
              })}
              {!filtered.length && <div className="p-6 text-sm text-slate-500">No held-out pages match the current filters.</div>}
            </div>
          </section>

          <section id="heldout-inspector" className={`${card} min-w-0`}>
            {selected ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${selected.split === 'test' ? 'bg-cyan-300/20 text-cyan-200' : 'bg-amber-300/20 text-amber-200'}`}>
                        {selected.split === 'test' ? 'TEST · IN-GROUP HELD-OUT' : 'SHIFT · CROSS-GROUP HELD-OUT'}
                      </span>
                      <span className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold ${selected.expanded ? 'bg-emerald-300/15 text-emerald-200' : 'bg-slate-700/70 text-slate-300'}`}>
                        {selected.expanded ? 'NEW UNSEEN PAGE' : 'ORIGINAL HELD-OUT'}
                      </span>
                      <span className="font-mono text-[11px] text-slate-400">{groupLabel(selected.group)}</span>
                    </div>
                    <h2 className="mt-1 truncate text-lg font-semibold text-white">{short(selected.doc)} — page {selected.page}</h2>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button className={primary} disabled={!prev} onClick={() => prev && void this.openCase(prev.id)}>← Previous</button>
                    <button className={primary} disabled={!next} onClick={() => next && void this.openCase(next.id)}>Next →</button>
                  </div>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-slate-950/50 px-5 py-2.5 text-xs">
                  <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-slate-300">
                    <span>{selected.id}</span>
                    <span className="text-slate-600">·</span>
                    <span>family: {selected.family}</span>
                    <span className="text-slate-600">·</span>
                    <span>method: {selected.method}</span>
                    <span className="text-slate-600">·</span>
                    <span>{selected.tables} table{selected.tables === 1 ? '' : 's'}{selected.rows ? `, ${selected.rows} rows` : ''}</span>
                  </div>
                  {this.reviewControls(selected)}
                </div>
                <div className="grid lg:grid-cols-2">
                  <article className="border-white/10 lg:border-r">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-4 py-2 text-xs font-semibold">
                      <span className="truncate">Authoritative source · {selected.doc}.pdf (p.{selected.page})</span>
                      {this.sourceControls(`/api/case.pdf?id=${encodeURIComponent(selected.id)}`, selected.page, true)}
                    </div>
                    <div className="h-[720px] overflow-auto bg-[#e8eaec] p-2">
                      {this.state.sourceMode === 'pdf'
                        ? <iframe key={`${selected.id}-pdf`} title={`Source PDF for ${selected.id}`} src={`/api/case.pdf?id=${encodeURIComponent(selected.id)}#page=${selected.page}`} className="h-full w-full rounded bg-white" />
                        : this.annotatedSourceImage(selected.id, this.state.detail)}
                    </div>
                  </article>
                  {selected.id === caseId ? this.candidate(state) : (
                    <div className="flex h-[760px] items-center justify-center text-sm text-slate-400">
                      <button className={primary} onClick={() => void this.openCase(selected.id)}>Load answer key for {selected.id}</button>
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="p-10 text-sm text-slate-500">No held-out pages match the current filters.</div>
            )}
          </section>
        </main>
      </>
    )
  }

  private figures(state: State) {
    const figure = state.figures.find((f) => f.name === this.state.figure) ?? state.figures[0]
    if (!figure) return <p className={`${wrap} pt-6 text-slate-400`}>No figure documents yet.</p>
    const page = this.state.page || figure.visual_pages[0] || 1
    return (
      <>
        {this.documentCards(
          state.figures.map((f) => ({ key: f.name, title: f.name.replace(/[_-]+/g, ' '), note: f.file, badges: [`${f.pages} pages`, `${f.visual_pages.length} with images or drawings`] })),
          figure.name, (name) => this.setState({ figure: name, page: 0 }), `${state.figures.length} figure documents`)}
        <main className={`${wrap} grid gap-6 pt-6 xl:grid-cols-[minmax(0,1fr)_380px]`}>
          <section className={`${card} min-w-0`}>
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
              <div>
                <div className={eyebrow}>Figure pages</div>
                <h2 className="text-lg font-semibold text-white">Not scored yet: starts after the table loop is approved (phase 5)</h2>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <select aria-label="Figure page" value={page} onChange={(e) => this.setState({ page: Number(e.target.value) })} className="rounded-xl border border-white/10 bg-slate-950 px-3 py-2 text-xs font-bold">
                  {figure.visual_pages.map((n) => <option key={n} value={n}>Page {n} of {figure.pages}</option>)}
                </select>
                {this.sourceControls(`/api/figure.pdf?doc=${encodeURIComponent(figure.name)}`, page)}
              </div>
            </div>
            <div className="h-[720px] overflow-auto bg-[#e8eaec] p-2">
              {this.state.sourceMode === 'pdf'
                ? <iframe key={`${figure.name}-${page}-pdf`} title={`${figure.name} PDF`} src={`/api/figure.pdf?doc=${encodeURIComponent(figure.name)}#page=${page}`} className="h-full w-full rounded bg-white" />
                : <img src={`/api/figure.png?doc=${encodeURIComponent(figure.name)}&page=${page}`} alt={`${figure.name} page ${page}`} className="mx-auto max-w-full rounded bg-white" />}
            </div>
          </section>
          {this.phases(state)}
        </main>
      </>
    )
  }

  private vectors() {
    const { vectors, vectorLoading, vectorId, vectorGroup, vectorBucket, vectorFlag, vectorSort, vectorQuery, vectorImgLoading } = this.state
    if (vectorLoading || !vectors) {
      return <div className={`${wrap} pt-6 text-slate-400`}>{vectorLoading ? 'Loading ultra-dense vector pages…' : 'No ultra-dense vector index found.'}</div>
    }
    const reviews = vectors.reviews
    const q = vectorQuery.trim().toLowerCase()
    const bucketCounts: Record<string, number> = { '>100k': 0, '20k-100k': 0, '5k-20k': 0, '1.5k-5k': 0 }
    const groupMap = new Map<number, { group: number; folder: string; count: number }>()
    let withTables = 0
    let noTextCount = 0
    let mixedImgCount = 0
    for (const p of vectors.pages) {
      bucketCounts[p.bucket] = (bucketCounts[p.bucket] ?? 0) + 1
      if (p.tables > 0) withTables += 1
      if (!p.has_text) noTextCount += 1
      if (p.img_ratio > 0.15) mixedImgCount += 1
      const entry = groupMap.get(p.group)
      if (entry) entry.count += 1
      else groupMap.set(p.group, { group: p.group, folder: p.folder, count: 1 })
    }
    const groups = [...groupMap.values()].sort((a, b) => b.count - a.count || a.group - b.group)
    const filtered = vectors.pages
      .filter((p) => {
        if (vectorGroup && p.group !== vectorGroup) return false
        if (vectorBucket !== 'all' && p.bucket !== vectorBucket) return false
        if (vectorFlag === 'tables' && p.tables === 0) return false
        if (vectorFlag === 'no-text' && p.has_text) return false
        if (vectorFlag === 'mixed-img' && p.img_ratio <= 0.15) return false
        if (vectorFlag === 'reviewed' && !reviews[p.id]) return false
        if (vectorFlag === 'unreviewed' && !!reviews[p.id]) return false
        if (q && !p.doc.toLowerCase().includes(q) && !p.rel_path.toLowerCase().includes(q) && !p.folder.toLowerCase().includes(q) && !`g${String(p.group).padStart(2, '0')}`.includes(q)) return false
        return true
      })
      .sort((a, b) => {
        if (vectorSort === 'drawings-asc') return a.drawings - b.drawings
        if (vectorSort === 'group') return a.group - b.group || b.drawings - a.drawings
        if (vectorSort === 'doc') return a.doc.localeCompare(b.doc) || a.page - b.page
        return b.drawings - a.drawings
      })

    const selected = filtered.find((p) => p.id === vectorId) ?? filtered[0] ?? null
    const selectedIndex = selected ? filtered.findIndex((p) => p.id === selected.id) : -1
    const prev = selectedIndex > 0 ? filtered[selectedIndex - 1] : null
    const next = selectedIndex >= 0 && selectedIndex < filtered.length - 1 ? filtered[selectedIndex + 1] : null
    const pickVector = (id: string) => {
      if (id !== this.state.vectorId) this.setState({ vectorId: id, vectorImgLoading: true })
    }
    const bucketTone = (b: string) =>
      b === '>100k' ? 'bg-rose-400/20 text-rose-200 border-rose-400/30'
        : b === '20k-100k' ? 'bg-amber-400/20 text-amber-200 border-amber-400/30'
          : b === '5k-20k' ? 'bg-cyan-400/20 text-cyan-200 border-cyan-400/30'
            : 'bg-slate-700/60 text-slate-200 border-white/10'
    const reviewTone = (s?: string) =>
      s === 'quarantine' ? 'bg-rose-300/15 text-rose-200'
        : s === 'figure' ? 'bg-amber-300/15 text-amber-200'
          : s === 'table-ok' ? 'bg-emerald-300/15 text-emerald-200'
            : ''
    const reviewLabel = (s?: string) =>
      s === 'quarantine' ? 'quarantined' : s === 'figure' ? 'route: figures' : s === 'table-ok' ? 'table-ok' : ''
    const reviewedCount = Object.keys(reviews).length
    const selectedReview = selected ? reviews[selected.id]?.status : undefined

    const stats: { label: string; value: string; sub: string; tone: string; active: boolean; onClick: () => void }[] = [
      { label: 'Total quarantined', value: vectors.total_pages.toLocaleString(), sub: `${vectors.unique_docs} PDFs · ${vectors.unique_groups} groups`, tone: 'text-white', active: vectorBucket === 'all' && vectorFlag === 'all', onClick: () => this.setState({ vectorBucket: 'all', vectorFlag: 'all' }) },
      { label: '>100k drawings', value: String(bucketCounts['>100k']), sub: 'extreme vector load', tone: 'text-rose-300', active: vectorBucket === '>100k', onClick: () => this.setState({ vectorBucket: vectorBucket === '>100k' ? 'all' : '>100k' }) },
      { label: '20k–100k drawings', value: String(bucketCounts['20k-100k']), sub: 'heavy illustration / maps', tone: 'text-amber-300', active: vectorBucket === '20k-100k', onClick: () => this.setState({ vectorBucket: vectorBucket === '20k-100k' ? 'all' : '20k-100k' }) },
      { label: '5k–20k drawings', value: String(bucketCounts['5k-20k']), sub: 'dense vector graphics', tone: 'text-cyan-300', active: vectorBucket === '5k-20k', onClick: () => this.setState({ vectorBucket: vectorBucket === '5k-20k' ? 'all' : '5k-20k' }) },
      { label: '1.5k–5k drawings', value: String(bucketCounts['1.5k-5k']), sub: 'borderline vector density', tone: 'text-slate-200', active: vectorBucket === '1.5k-5k', onClick: () => this.setState({ vectorBucket: vectorBucket === '1.5k-5k' ? 'all' : '1.5k-5k' }) },
      { label: 'Also tables > 0', value: String(withTables), sub: 'highest table-RSI risk', tone: 'text-amber-200', active: vectorFlag === 'tables', onClick: () => this.setState({ vectorFlag: vectorFlag === 'tables' ? 'all' : 'tables' }) },
    ]

    return (
      <>
        <section className={`${wrap} pt-6`}>
          <div className={`${card} grid gap-px overflow-hidden bg-white/10 sm:grid-cols-3 lg:grid-cols-6`}>
            {stats.map((s) => (
              <button key={s.label} onClick={s.onClick}
                className={`p-4 text-left transition ${s.active ? 'bg-cyan-300/10 ring-1 ring-inset ring-cyan-300/40' : 'bg-slate-900 hover:bg-slate-800/80'}`}>
                <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400">{s.label}</div>
                <div className={`mt-1 text-xl font-semibold ${s.tone}`}>{s.value}</div>
                <div className="text-[10px] text-slate-500">{s.sub}</div>
              </button>
            ))}
          </div>
        </section>

        <section className={`${wrap} pt-6`}>
          <div className={`${card} p-4`}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className={eyebrow}>Pre-RSI quarantine inspector</div>
                <h2 className="text-lg font-semibold text-white">Ultra-dense vector pages (drawings &gt; {vectors.threshold.toLocaleString()})</h2>
              </div>
              <div className="font-mono text-xs text-slate-400">
                Showing <span className="font-bold text-white">{filtered.length}</span> of {vectors.total_pages} pages · {reviewedCount} triaged
              </div>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <select aria-label="Filter by group" value={vectorGroup} onChange={(e) => this.setState({ vectorGroup: Number(e.target.value) })} className={field}>
                <option value={0}>All {groups.length} groups ({vectors.total_pages})</option>
                {groups.map((g) => (
                  <option key={g.group} value={g.group}>G{String(g.group).padStart(2, '0')} · {g.folder.replace(/^group-\d+-/, '')} ({g.count})</option>
                ))}
              </select>
              <select aria-label="Filter by drawing density" value={vectorBucket} onChange={(e) => this.setState({ vectorBucket: e.target.value })} className={field}>
                <option value="all">All drawing densities</option>
                <option value=">100k">&gt;100k drawings ({bucketCounts['>100k']})</option>
                <option value="20k-100k">20k–100k drawings ({bucketCounts['20k-100k']})</option>
                <option value="5k-20k">5k–20k drawings ({bucketCounts['5k-20k']})</option>
                <option value="1.5k-5k">1.5k–5k drawings ({bucketCounts['1.5k-5k']})</option>
              </select>
              <select aria-label="Filter by flag" value={vectorFlag} onChange={(e) => this.setState({ vectorFlag: e.target.value as VectorFlag })} className={field}>
                <option value="all">All flags</option>
                <option value="tables">Has tables &gt; 0 ({withTables})</option>
                <option value="no-text">No text / outlined glyphs ({noTextCount})</option>
                <option value="mixed-img">Mixed raster &gt; 15% ({mixedImgCount})</option>
                <option value="reviewed">Triaged ({reviewedCount})</option>
                <option value="unreviewed">Untriaged ({vectors.total_pages - reviewedCount})</option>
              </select>
              <select aria-label="Sort pages" value={vectorSort} onChange={(e) => this.setState({ vectorSort: e.target.value as VectorSort })} className={field}>
                <option value="drawings-desc">Sort: Drawings ↓ (densest first)</option>
                <option value="drawings-asc">Sort: Drawings ↑</option>
                <option value="group">Sort: Group number</option>
                <option value="doc">Sort: Document name</option>
              </select>
              <div className="flex gap-2">
                <input aria-label="Search vector pages" className={field} value={vectorQuery} placeholder="Search PDF or group…" onChange={(e) => this.setState({ vectorQuery: e.target.value })} />
                {(vectorGroup !== 0 || vectorBucket !== 'all' || vectorFlag !== 'all' || vectorQuery) && (
                  <button className={quiet} onClick={() => this.setState({ vectorGroup: 0, vectorBucket: 'all', vectorFlag: 'all', vectorQuery: '' })}>Reset</button>
                )}
              </div>
            </div>
          </div>
        </section>

        <main className={`${wrap} grid gap-6 pt-6 lg:grid-cols-[340px_minmax(0,1fr)]`}>
          <section className={`${card} flex max-h-[240px] flex-col overflow-hidden lg:h-[820px] lg:max-h-none`}>
            <div className="flex items-center justify-between border-b border-white/10 px-4 py-3 text-xs font-semibold text-slate-300">
              <span>Matching pages ({filtered.length})</span>
              <button
                onClick={() => document.getElementById('vector-inspector')?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                className="font-mono text-[10px] text-cyan-300 hover:underline lg:hidden">
                Jump to viewer ↓
              </button>
            </div>
            <div className="flex-1 divide-y divide-white/5 overflow-auto">
              {filtered.map((p) => {
                const active = selected?.id === p.id
                const rev = reviews[p.id]?.status
                return (
                  <button key={p.id} onClick={() => {
                    pickVector(p.id)
                    if (window.innerWidth < 1024) {
                      document.getElementById('vector-inspector')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                    }
                  }}
                    className={`w-full px-4 py-3 text-left transition ${active ? 'bg-cyan-300/15' : 'hover:bg-white/5'}`}>
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-white">{short(p.doc)}</div>
                        <div className="truncate font-mono text-[10px] text-slate-500">p.{p.page}/{p.pages} · G{String(p.group).padStart(2, '0')} {p.folder.replace(/^group-\d+-/, '')}</div>
                      </div>
                      <span className={`shrink-0 rounded-md border px-2 py-0.5 font-mono text-[11px] font-bold ${bucketTone(p.bucket)}`}>
                        {p.drawings.toLocaleString()}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {p.tables > 0 && <span className="rounded bg-amber-300/15 px-1.5 py-0.5 font-mono text-[10px] text-amber-200">{p.tables} tbl</span>}
                      {!p.has_text && <span className="rounded bg-rose-300/15 px-1.5 py-0.5 font-mono text-[10px] text-rose-200">no-text</span>}
                      {p.img_ratio > 0.15 && <span className="rounded bg-violet-300/15 px-1.5 py-0.5 font-mono text-[10px] text-violet-200">img {Math.round(p.img_ratio * 100)}%</span>}
                      {p.widgets > 0 && <span className="rounded bg-sky-300/15 px-1.5 py-0.5 font-mono text-[10px] text-sky-200">{p.widgets} widgets</span>}
                      {rev && <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${reviewTone(rev)}`}>{reviewLabel(rev)}</span>}
                    </div>
                  </button>
                )
              })}
              {!filtered.length && <div className="p-6 text-sm text-slate-500">No ultra-dense vector pages match the current filters.</div>}
            </div>
          </section>

          <section id="vector-inspector" className={`${card} flex min-w-0 flex-col overflow-hidden`}>
            {selected ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
                  <div className="min-w-0">
                    <div className={eyebrow}>{selected.id} · G{String(selected.group).padStart(2, '0')} · {selected.folder.replace(/^group-\d+-/, '')}</div>
                    <h2 className="truncate text-lg font-semibold text-white">{short(selected.doc)} — page {selected.page} of {selected.pages}</h2>
                  </div>
                  <div className="flex items-center gap-2">
                    <button className={primary} disabled={!prev} onClick={() => prev && pickVector(prev.id)}>← Previous</button>
                    <button className={primary} disabled={!next} onClick={() => next && pickVector(next.id)}>Next →</button>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-slate-950/50 px-5 py-3 text-xs">
                  <div className="flex flex-wrap items-center gap-2 font-mono">
                    <span className={`rounded-md border px-2 py-0.5 font-bold ${bucketTone(selected.bucket)}`}>{selected.drawings.toLocaleString()} drawings</span>
                    <span className="rounded-md bg-white/5 px-2 py-0.5 text-slate-300">tables: {selected.tables}</span>
                    <span className="rounded-md bg-white/5 px-2 py-0.5 text-slate-300">text: {selected.has_text ? 'native' : 'none / outlined'}</span>
                    <span className="rounded-md bg-white/5 px-2 py-0.5 text-slate-300">img: {(selected.img_ratio * 100).toFixed(1)}%</span>
                    {selected.widgets > 0 && <span className="rounded-md bg-white/5 px-2 py-0.5 text-slate-300">widgets: {selected.widgets}</span>}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      className={`rounded-lg border px-2.5 py-1 text-xs font-semibold ${selectedReview === 'quarantine' ? 'border-rose-300 bg-rose-300/20 text-rose-100' : 'border-rose-300/30 text-rose-200 hover:bg-rose-300/10'}`}
                      onClick={() => void this.reviewVector(selected.id, 'quarantine')}>
                      Confirm quarantine
                    </button>
                    <button
                      className={`rounded-lg border px-2.5 py-1 text-xs font-semibold ${selectedReview === 'figure' ? 'border-amber-300 bg-amber-300/20 text-amber-100' : 'border-amber-300/30 text-amber-200 hover:bg-amber-300/10'}`}
                      onClick={() => void this.reviewVector(selected.id, 'figure')}>
                      Route to Figures
                    </button>
                    <button
                      className={`rounded-lg border px-2.5 py-1 text-xs font-semibold ${selectedReview === 'table-ok' ? 'border-emerald-300 bg-emerald-300/20 text-emerald-100' : 'border-emerald-300/30 text-emerald-200 hover:bg-emerald-300/10'}`}
                      onClick={() => void this.reviewVector(selected.id, 'table-ok')}>
                      Safe for Tables
                    </button>
                    {selectedReview && (
                      <button className={quiet} onClick={() => void this.reviewVector(selected.id, '')}>Clear</button>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-5 py-2 font-mono text-[11px] text-slate-400">
                  <span className="truncate">{selected.rel_path}</span>
                  {this.sourceControls(`/api/vector.pdf?id=${encodeURIComponent(selected.id)}`, selected.page)}
                </div>

                <div className="relative h-[680px] overflow-auto bg-[#e8eaec] p-3">
                  {this.state.sourceMode === 'pdf' ? (
                    <iframe
                      key={`${selected.id}-pdf`}
                      title={`${selected.doc} PDF`}
                      src={`/api/vector.pdf?id=${encodeURIComponent(selected.id)}#page=${selected.page}`}
                      className="h-full w-full rounded bg-white shadow"
                    />
                  ) : (
                    <>
                      {vectorImgLoading && (
                        <div className="mb-2 rounded-lg bg-slate-900/90 px-3 py-2 text-center font-mono text-xs text-cyan-200">
                          Rendering {selected.drawings.toLocaleString()} vector drawings at 120 DPI…
                        </div>
                      )}
                      <img
                        key={selected.id}
                        src={`/api/vector.png?id=${encodeURIComponent(selected.id)}`}
                        alt={`${selected.doc} page ${selected.page}`}
                        onLoad={() => this.setState({ vectorImgLoading: false })}
                        onError={() => this.setState({ vectorImgLoading: false })}
                        className="mx-auto max-w-full rounded bg-white shadow"
                      />
                    </>
                  )}
                </div>
              </>
            ) : (
              <div className="p-10 text-sm text-slate-500">Select a page on the left to inspect it.</div>
            )}
          </section>
        </main>
      </>
    )
  }
}
