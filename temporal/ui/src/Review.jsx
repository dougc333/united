import React, {useEffect, useState, useCallback} from 'react'

const get = (u) => fetch(u).then(r => r.ok ? r.json() : Promise.reject(r))
const post = (u, body) => fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).then(r => r.json())
const api = (g, s = '') => `/api/review/${encodeURIComponent(g)}${s}`

const FLAG_TYPES = ['Missing text', 'Extra text', 'Wrong order', 'Wrong heading or list', 'Wrong formatting', 'Link or image', 'Table or columns', 'Other']
const rid = () => 'f' + Math.random().toString(36).slice(2, 12)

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
        <span className="cnt">{d.open_flags > 0 && <b className="warn">⚑{d.open_flags} </b>}{d.approved}/{d.approvable}{d.stale > 0 && <b className="warn"> stale {d.stale}</b>}</span></div>)}</div>
    </aside>
    <main>{doc ? <DocView key={group + doc} group={group} id={doc} reviewer={reviewer} onChange={loadDocs} />
      : <p className="dim">Pick a document. Left: the PDF page; right: the extracted HTML. Approvals are saved per document in <code>approvals/</code> and only count while the page's HTML is unchanged.</p>}</main>
  </div>
}

function DocView({group, id, reviewer, onChange}) {
  const [d, setD] = useState(null)
  const [page, setPage] = useState(1)
  const [flags, setFlags] = useState([])
  const [draw, setDraw] = useState(false)       // draw mode: drag a box on the page image
  const [drag, setDrag] = useState(null)        // {x0,y0,x1,y1} in % of the image while dragging
  const [sel, setSel] = useState(null)
  const load = useCallback(() => get(api(group, `/docs/${encodeURIComponent(id)}`)).then(x => { setD(x); setFlags(x.flags) }), [group, id])
  useEffect(() => { load() }, [load])
  const act = (pages, approve) => post(api(group, `/docs/${encodeURIComponent(id)}/approve`), {pages, approve, reviewer}).then(() => { load(); onChange() })
  useEffect(() => {
    const k = e => { if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return
      if (e.key === 'ArrowRight' || e.key === 'j') setPage(p => Math.min(p + 1, d ? d.pages.length : p))
      if (e.key === 'ArrowLeft' || e.key === 'k') setPage(p => Math.max(p - 1, 1))
      if (e.key === 'a' && d) { const pg = d.pages[page - 1]; if (!pg.ocr) act([page], !pg.approved) } }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) })
  if (!d) return <p>loading…</p>
  const pg = d.pages[page - 1], h = d.harness_result
  const saveFlags = (next) => { setFlags(next); return post(api(group, `/docs/${encodeURIComponent(id)}/flags`), {flags: next}).then(onChange) }
  const patch = (fid, ch, save = true) => { const next = flags.map(f => f.id === fid ? {...f, ...ch} : f); save ? saveFlags(next) : setFlags(next) }
  const here = flags.filter(f => f.page === page)
  const pos = (e) => { const r = e.currentTarget.getBoundingClientRect()
    return {x: Math.min(100, Math.max(0, (e.clientX - r.left) / r.width * 100)), y: Math.min(100, Math.max(0, (e.clientY - r.top) / r.height * 100))} }
  const down = (e) => { if (!draw) return; const p = pos(e); setDrag({x0: p.x, y0: p.y, x1: p.x, y1: p.y}) }
  const move = (e) => { if (drag) { const p = pos(e); setDrag({...drag, x1: p.x, y1: p.y}) } }
  const up = () => { if (!drag) return
    const x0 = Math.min(drag.x0, drag.x1), x1 = Math.max(drag.x0, drag.x1), y0 = Math.min(drag.y0, drag.y1), y1 = Math.max(drag.y0, drag.y1)
    setDrag(null)
    if (x1 - x0 < 0.5 || y1 - y0 < 0.5) return                      // a click, not a box
    const f = {id: rid(), page, bbox_pdf: [x0 * pg.pw / 100, y0 * pg.ph / 100, x1 * pg.pw / 100, y1 * pg.ph / 100].map(v => Math.round(v * 10) / 10),
      type: '', note: '', resolved: false, created_at: new Date().toISOString(), reviewer: reviewer || null, html_hash: pg.hash}
    setSel(f.id); setDraw(false); saveFlags([...flags, f]) }
  const box = (f) => ({left: 100 * f.bbox_pdf[0] / pg.pw + '%', top: 100 * f.bbox_pdf[1] / pg.ph + '%',
    width: 100 * (f.bbox_pdf[2] - f.bbox_pdf[0]) / pg.pw + '%', height: 100 * (f.bbox_pdf[3] - f.bbox_pdf[1]) / pg.ph + '%'})
  const n = d.pages.filter(p => p.approved).length, ap = d.pages.filter(p => !p.ocr).length
  return <div className="doc">
    <div className="bar2">
      <b>{id}</b> <span className="dim">{n}/{ap} approved · harness {h.status} · recall {h.min_word_recall} precision {h.min_word_precision}</span>
      <span className="push" />
      <span className={flags.some(f => !f.resolved) ? 'warn' : 'dim'}>⚑ {flags.filter(f => !f.resolved).length} open flags</span>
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
      {d.flags_supported && <button className={draw ? 'on' : ''} onClick={() => setDraw(!draw)} title="Drag a box on the page image where something is wrong">{draw ? 'Drag on the page image…' : 'Flag error'}</button>}
      {pg.ocr ? <span className="warn">needs OCR: no HTML to approve</span> : <>
        {pg.stale && <span className="warn">HTML changed since approval </span>}
        {pg.approved && <span className="dim">approved {pg.approved_at && pg.approved_at.slice(0, 16)} {pg.reviewer || ''}</span>}
        <button className={pg.approved ? 'on' : ''} onClick={() => act([page], !pg.approved)}>{pg.approved ? 'Unapprove (a)' : 'Approve (a)'}</button></>}
    </div>
    {here.length > 0 && <div className="flags">{here.map((f, i) => <div key={f.id} className={'flagrow' + (f.id === sel ? ' sel' : '')} onClick={() => setSel(f.id)}>
      <b>⚑{i + 1}</b>
      <select value={f.type} onChange={e => patch(f.id, {type: e.target.value})}><option value="">choose error type</option>{FLAG_TYPES.map(t => <option key={t}>{t}</option>)}</select>
      <input className="note" placeholder="describe the error" value={f.note} onChange={e => patch(f.id, {note: e.target.value}, false)} onBlur={() => saveFlags(flags)} />
      <label><input type="checkbox" checked={f.resolved} onChange={e => patch(f.id, {resolved: e.target.checked})} /> resolved</label>
      <button onClick={() => saveFlags(flags.filter(x => x.id !== f.id))}>delete</button></div>)}</div>}
    <div className="cols2">
      <div className="imgscroll"><div className={'imgwrap' + (draw ? ' drawing' : '')} onMouseDown={down} onMouseMove={move} onMouseUp={up} onMouseLeave={up}>
        <img key={'i' + page} draggable={false} src={api(group, `/docs/${encodeURIComponent(id)}/pages/${page}/image`)} alt={`page ${page}`} />
        {here.map(f => <div key={f.id} className={'fbox' + (f.resolved ? ' res' : '') + (f.id === sel ? ' sel' : '')} style={box(f)} onMouseDown={e => { e.stopPropagation(); setSel(f.id) }} />)}
        {drag && <div className="fbox sel" style={{left: Math.min(drag.x0, drag.x1) + '%', top: Math.min(drag.y0, drag.y1) + '%', width: Math.abs(drag.x1 - drag.x0) + '%', height: Math.abs(drag.y1 - drag.y0) + '%'}} />}
      </div></div>
      <iframe key={'f' + page} title="extracted html" src={api(group, `/docs/${encodeURIComponent(id)}/pages/${page}/html`)} />
    </div>
  </div>
}
