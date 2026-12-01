import React, {useEffect, useState, useCallback} from 'react'

const get = (u) => fetch(u).then(r => r.ok ? r.json() : Promise.reject(r))
const post = (u, body) => fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).then(r => r.json())
const api = (g, s = '') => `/api/review/${encodeURIComponent(g)}${s}`

export default function Review() {
  const [cats, setCats] = useState([])
  const [group, setGroup] = useState(localStorage.getItem('rv-group') || '')
  const [docs, setDocs] = useState([])
  const [filter, setFilter] = useState({q: '', status: 'all', harness: 'all'})
  const [doc, setDoc] = useState(null)       // selected document id
  const [reviewer, setReviewer] = useState(localStorage.getItem('rv-reviewer') || '')
  useEffect(() => { get('/api/categories').then(c => { setCats(c); if (!group && c[0]) setGroup(c[0].id) }) }, [])
  const loadDocs = useCallback(() => group && get(api(group, '/docs')).then(setDocs).catch(() => setDocs([])), [group])
  useEffect(() => { localStorage.setItem('rv-group', group); setDoc(null); loadDocs() }, [group])
  useEffect(() => localStorage.setItem('rv-reviewer', reviewer), [reviewer])

  const shown = docs.filter(d => (filter.status === 'all' || d.status === filter.status) &&
    (filter.harness === 'all' || d.harness === filter.harness) && d.id.toLowerCase().includes(filter.q.toLowerCase()))
  const tot = docs.reduce((a, d) => ({p: a.p + d.approvable, a: a.a + d.approved}), {p: 0, a: 0})

  return <div className="rv">
    <aside>
      <select value={group} onChange={e => setGroup(e.target.value)}>{cats.map(c => <option key={c.id} value={c.id}>{c.rank}. {c.name}</option>)}</select>
      <div className="dim">{tot.a}/{tot.p} pages approved · {docs.length} documents</div>
      <input placeholder="search document" value={filter.q} onChange={e => setFilter({...filter, q: e.target.value})} />
      <div className="row">
        <select value={filter.status} onChange={e => setFilter({...filter, status: e.target.value})}>
          {['all', 'pending', 'partially-approved', 'approved'].map(s => <option key={s}>{s}</option>)}</select>
        <select value={filter.harness} onChange={e => setFilter({...filter, harness: e.target.value})}>
          {['all', 'pass', 'fail'].map(s => <option key={s}>{s}</option>)}</select>
      </div>
      <input placeholder="reviewer (optional)" value={reviewer} onChange={e => setReviewer(e.target.value)} />
      <div className="list">{shown.map(d => <div key={d.id} className={'item' + (d.id === doc ? ' sel' : '')} onClick={() => setDoc(d.id)}>
        <span className={'dot ' + d.harness} title={`harness ${d.harness}`} />
        <span className="name">{d.id}</span>
        <span className="cnt">{d.approved}/{d.approvable}{d.stale > 0 && <b className="warn"> stale {d.stale}</b>}</span></div>)}</div>
    </aside>
    <main>{doc ? <DocView key={group + doc} group={group} id={doc} reviewer={reviewer} onChange={loadDocs} />
      : <p className="dim">Pick a document. Left: the PDF page; right: the extracted HTML. Approvals are saved per document in <code>approvals/</code> and only count while the page's HTML is unchanged.</p>}</main>
  </div>
}

function DocView({group, id, reviewer, onChange}) {
  const [d, setD] = useState(null)
  const [page, setPage] = useState(1)
  const load = useCallback(() => get(api(group, `/docs/${encodeURIComponent(id)}`)).then(setD), [group, id])
  useEffect(() => { load() }, [load])
  const act = (pages, approve) => post(api(group, `/docs/${encodeURIComponent(id)}/approve`), {pages, approve, reviewer}).then(() => { load(); onChange() })
  useEffect(() => {
    const k = e => { if (e.target.tagName === 'INPUT') return
      if (e.key === 'ArrowRight' || e.key === 'j') setPage(p => Math.min(p + 1, d ? d.pages.length : p))
      if (e.key === 'ArrowLeft' || e.key === 'k') setPage(p => Math.max(p - 1, 1))
      if (e.key === 'a' && d) { const pg = d.pages[page - 1]; if (!pg.ocr) act([page], !pg.approved) } }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) })
  if (!d) return <p>loading…</p>
  const pg = d.pages[page - 1], h = d.harness_result
  const n = d.pages.filter(p => p.approved).length, ap = d.pages.filter(p => !p.ocr).length
  return <div className="doc">
    <div className="bar2">
      <b>{id}</b> <span className="dim">{n}/{ap} approved · harness {h.status} · recall {h.min_word_recall} precision {h.min_word_precision}</span>
      <span className="push" />
      <button onClick={() => act('all', true)}>Approve all pages</button>
      <button onClick={() => act('all', false)}>Unapprove all</button>
    </div>
    {h.errors.length > 0 && <details><summary>{h.errors.length} harness errors</summary>{h.errors.slice(0, 10).map((e, i) => <div key={i} className="mono">{e}</div>)}</details>}
    <div className="strip">{d.pages.map(p => <button key={p.page} className={'pgb' + (p.page === page ? ' cur' : '') + (p.approved ? ' ok' : '') + (p.stale ? ' stale' : '') + (p.ocr ? ' ocr' : '')}
      onClick={() => setPage(p.page)} title={p.ocr ? 'needs OCR' : p.approved ? 'approved' : p.stale ? 'HTML changed since approval' : 'pending'}>{p.page}</button>)}</div>
    <div className="bar2">
      <button onClick={() => setPage(Math.max(1, page - 1))}>◀ prev</button>
      <span>page {page} / {d.pages.length}</span>
      <button onClick={() => setPage(Math.min(d.pages.length, page + 1))}>next ▶</button>
      <span className="push" />
      {pg.ocr ? <span className="warn">needs OCR: no HTML to approve</span> : <>
        {pg.stale && <span className="warn">HTML changed since approval </span>}
        {pg.approved && <span className="dim">approved {pg.approved_at && pg.approved_at.slice(0, 16)} {pg.reviewer || ''}</span>}
        <button className={pg.approved ? 'on' : ''} onClick={() => act([page], !pg.approved)}>{pg.approved ? 'Unapprove (a)' : 'Approve (a)'}</button></>}
    </div>
    <div className="cols2">
      <img key={'i' + page} src={api(group, `/docs/${encodeURIComponent(id)}/pages/${page}/image`)} alt={`page ${page}`} />
      <iframe key={'f' + page} title="extracted html" src={api(group, `/docs/${encodeURIComponent(id)}/pages/${page}/html`)} />
    </div>
  </div>
}
