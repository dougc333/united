import React, {useEffect, useState, useCallback, useRef} from 'react'

const get = (u) => fetch(u).then(r => r.ok ? r.json() : Promise.reject(r))
const post = (u, body) => fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).then(r => r.json())
const api = (g, s = '') => `/api/review/${encodeURIComponent(g)}${s}`

async function downloadJson(url, filename) {
  const r = await fetch(url)
  if (!r.ok) throw new Error((await r.json()).detail || `Export failed (${r.status})`)
  const href = URL.createObjectURL(new Blob([JSON.stringify(await r.json(), null, 2)], {type: 'application/json'}))
  Object.assign(document.createElement('a'), {href, download: filename}).click()
  setTimeout(() => URL.revokeObjectURL(href), 0)
}

const FLAG_TYPES = ['Missing text', 'Extra text', 'Wrong order', 'Wrong heading or list', 'Wrong formatting', 'Link or image', 'Table or columns', 'Other']
const rid = () => 'f' + Math.random().toString(36).slice(2, 12)

export default function Review() {
  const [cats, setCats] = useState([])
  const [group, setGroup] = useState(localStorage.getItem('rv-group') || '')
  const [docs, setDocs] = useState([])
  const [filter, setFilter] = useState({q: '', status: 'all', harness: 'all'})
  const [doc, setDoc] = useState(null)       // selected document id
  const [reviewer, setReviewer] = useState(localStorage.getItem('rv-reviewer') || '')
  const [mode, setMode] = useState('single')
  const [revision, setRevision] = useState(0)
  const importRef = useRef(null)
  useEffect(() => { get('/api/categories').then(c => { setCats(c); if (!group && c[0]) setGroup(c[0].id) }) }, [])
  const loadDocs = useCallback(() => group && get(api(group, '/docs')).then(setDocs).catch(() => setDocs([])), [group])
  useEffect(() => { localStorage.setItem('rv-group', group); setDoc(null); loadDocs() }, [group])
  useEffect(() => localStorage.setItem('rv-reviewer', reviewer), [reviewer])

  const refreshAll = useCallback(() => { setRevision(r => r + 1); return loadDocs() }, [loadDocs])
  const approveGroup = async (approve) => {
    if (!confirm(`${approve ? 'Approve' : 'Unapprove'} every approvable page in this group?`)) return
    await post(api(group, '/approve'), {approve, reviewer})
    await refreshAll()
  }
  const importApprovals = async (event) => {
    const file = event.target.files && event.target.files[0]
    event.target.value = ''
    if (!file) return
    try {
      const payload = JSON.parse(await file.text())
      if (!Array.isArray(payload.approvals)) throw new Error('The file has no approvals array.')
      if (!confirm(`Import ${payload.approvals.length} approval records into this group?`)) return
      const result = await post(api(group, '/approvals/import'), payload)
      await refreshAll()
      alert(`Imported approvals for ${result.documents_imported} document(s).`)
    } catch (error) {
      alert(`Approval import failed: ${error.message}`)
    }
  }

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
      <div className="legacy-tools">
        <div className="row"><button onClick={() => approveGroup(true)}>Approve group</button><button onClick={() => approveGroup(false)}>Unapprove group</button></div>
        <div className="row"><button onClick={() => downloadJson(api(group, '/approvals/export'), `${group}-approvals.json`).catch(e => alert(e.message))}>Export approvals</button>
          <button onClick={() => importRef.current.click()}>Import approvals</button></div>
        <button onClick={() => downloadJson(api(group, '/flags/export'), `${group}-flags.json`).catch(e => alert(e.message))}>Export flags</button>
        <input ref={importRef} type="file" accept="application/json" hidden onChange={importApprovals} />
      </div>
      <div className="row viewmode"><button className={mode === 'single' ? 'on' : ''} onClick={() => setMode('single')}>Single document</button>
        <button className={mode === 'expanded' ? 'on' : ''} onClick={() => setMode('expanded')}>Expandable all</button></div>
      <div className="list">{shown.map(d => <div key={d.id} className={'item' + (d.id === doc && mode === 'single' ? ' sel' : '')} onClick={() => { setDoc(d.id); setMode('single') }}>
        <span className={'dot ' + d.harness} title={`harness ${d.harness}`} />
        <span className="name">{d.id}</span>
        <span className="cnt">{d.open_flags > 0 && <b className="warn">⚑{d.open_flags} </b>}{d.approved}/{d.approvable}{d.stale > 0 && <b className="warn"> stale {d.stale}</b>}</span></div>)}</div>
    </aside>
    <main>{mode === 'expanded'
      ? <ExpandedReview key={group} group={group} docs={shown} reviewer={reviewer} revision={revision} onChange={loadDocs} />
      : doc ? <DocView key={group + doc + revision} group={group} id={doc} reviewer={reviewer} onChange={loadDocs} />
        : <p className="dim">Pick a document. Left: the PDF page; right: the extracted HTML. Approvals are saved per document in <code>approvals/</code> and only count while the page's HTML is unchanged.</p>}</main>
  </div>
}

function ExpandedReview({group, docs, reviewer, revision, onChange}) {
  const [open, setOpen] = useState(new Set())
  const toggle = (id) => setOpen(current => {
    const next = new Set(current)
    next.has(id) ? next.delete(id) : next.add(id)
    return next
  })
  return <div className="expanded-review">
    <div className="bar2 sticky-tools"><b>{docs.length} matching documents</b><span className="push" />
      <button onClick={() => setOpen(new Set(docs.map(d => d.id)))}>Expand all</button>
      <button onClick={() => setOpen(new Set())}>Collapse all</button></div>
    {docs.map(d => <section className="expanded-doc" key={d.id}>
      <button className="expanded-head" onClick={() => toggle(d.id)}><span>{open.has(d.id) ? '▼' : '▶'} {d.id}</span>
        <span>{d.open_flags > 0 && `⚑${d.open_flags} · `}{d.approved}/{d.approvable} approved · harness {d.harness}</span></button>
      {open.has(d.id) && <DocView key={group + d.id + revision} group={group} id={d.id} reviewer={reviewer} onChange={onChange} hotkeys={false} />}
    </section>)}
  </div>
}

const HW = 820                                   // width of the extracted-HTML page in CSS px at 100% zoom
const INLINE = new Set(['A', 'STRONG', 'EM'])    // tags that never split a word (same rule as the harness's html_words)

// word tokens of the iframe document with their text-node ranges, in the harness's tokenisation
function tokens(doc) {
  const out = []; let cur = null, sep = false
  const end = () => { if (cur) { out.push(cur); cur = null } }
  const walk = (n) => {
    for (const c of n.childNodes) {
      if (c.nodeType === 3) {
        if (sep) { end(); sep = false }
        const t = c.nodeValue
        for (let i = 0; i < t.length; i++) {
          if (/\s/.test(t[i])) { end(); continue }
          if (!cur) cur = {text: '', segs: []}
          cur.text += t[i]
          const last = cur.segs[cur.segs.length - 1]
          if (last && last.node === c && last.end === i) last.end = i + 1; else cur.segs.push({node: c, start: i, end: i + 1})
        }
      } else if (c.nodeType === 1) {
        if (c.tagName === 'FOOTER') { sep = true; continue }
        const inl = INLINE.has(c.tagName)
        if (!inl) { end(); sep = true }
        walk(c)
        if (!inl) { end(); sep = true }
      }
    }
  }
  walk(doc.body); end()
  return out
}

// wrap the tokens flagged by the harness diff (indices into its html_words list) in <mark> elements
function markErrors(doc, diag) {
  doc.querySelectorAll('mark.herr').forEach(m => { const p = m.parentNode; while (m.firstChild) p.insertBefore(m.firstChild, m); p.removeChild(m); p.normalize() })
  const mine = tokens(doc), ref = diag.html_words
  const idx = []                                       // ref index -> token in the iframe
  let j = 0
  for (let i = 0; i < ref.length; i++) {
    while (j < mine.length && mine[j].text.toLowerCase() !== ref[i]) j++
    if (j >= mine.length) break
    idx[i] = mine[j++]
  }
  const todo = []
  for (const m of diag.html_marks) if (idx[m.i]) for (const sg of idx[m.i].segs) todo.push({...sg, kind: m.kind})
  // later text positions first, so earlier offsets stay valid
  const order = new Map(); let k = 0
  const w = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT)
  while (w.nextNode()) order.set(w.currentNode, k++)
  todo.sort((a, b) => order.get(b.node) - order.get(a.node) || b.start - a.start)
  for (const t of todo) {
    if (!t.node.parentNode) continue
    const r = doc.createRange(); r.setStart(t.node, t.start); r.setEnd(t.node, t.end)
    const m = doc.createElement('mark'); m.className = 'herr ' + t.kind; m.title = t.kind === 'extra' ? 'not in the PDF text layer' : 'in a different order than the PDF'
    try { r.surroundContents(m) } catch (e) { /* range crosses an element boundary: skip */ }
  }
}

// the text of the words a box covers in the iframe
function textUnder(doc, b) {
  const words = []
  for (const t of tokens(doc)) for (const sg of t.segs) {
    const r = doc.createRange(); r.setStart(sg.node, sg.start); r.setEnd(sg.node, sg.end)
    const q = r.getBoundingClientRect(), x = q.left + doc.defaultView.scrollX, y = q.top + doc.defaultView.scrollY
    if (x < b[2] && x + q.width > b[0] && y < b[3] && y + q.height > b[1]) { words.push(t.text); break }
  }
  return words.join(' ').slice(0, 400)
}

function Zoom({z, setZ, fit}) {
  return <span className="zoom"><button onClick={() => setZ(Math.max(.25, +(z - .25).toFixed(2)))} title="zoom out">−</button>
    <span className="mono">{Math.round(z * 100)}%</span>
    <button onClick={() => setZ(Math.min(4, +(z + .25).toFixed(2)))} title="zoom in">+</button>
    <button onClick={() => setZ(fit)} title="fit to width">fit</button></span>
}

function DocView({group, id, reviewer, onChange, hotkeys = true}) {
  const [d, setD] = useState(null)
  const [page, setPage] = useState(1)
  const [flags, setFlags] = useState([])
  const [draw, setDraw] = useState(null)        // null | 'pdf' | 'html': which pane takes a dragged box
  const [drag, setDrag] = useState(null)        // box being dragged: pdf side in % of the image, html side in CSS px
  const [sel, setSel] = useState(null)
  const [zl, setZl] = useState(1), [zr, setZr] = useState(.8)
  const [diag, setDiag] = useState(null)
  const [showErr, setShowErr] = useState(true)
  const [ifr, setIfr] = useState(null)          // {h} once the iframe document is loaded
  const frame = useRef(null)
  const load = useCallback(() => get(api(group, `/docs/${encodeURIComponent(id)}`)).then(x => { setD(x); setFlags(x.flags) }), [group, id])
  useEffect(() => { load() }, [load])
  useEffect(() => { setDiag(null); setIfr(null); if (d) get(api(group, `/docs/${encodeURIComponent(id)}/pages/${page}/diagnose`)).then(setDiag).catch(() => setDiag({available: false})) }, [page, d && d.id])
  const act = (pages, approve) => post(api(group, `/docs/${encodeURIComponent(id)}/approve`), {pages, approve, reviewer}).then(() => { load(); onChange() })
  useEffect(() => {
    if (!hotkeys) return undefined
    const k = e => { if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return
      if (e.key === 'ArrowRight' || e.key === 'j') setPage(p => Math.min(p + 1, d ? d.pages.length : p))
      if (e.key === 'ArrowLeft' || e.key === 'k') setPage(p => Math.max(p - 1, 1))
      if (e.key === 'Escape') setDraw(null)
      if (e.key === 'a' && d) { const pg = d.pages[page - 1]; if (!pg.ocr) act([page], !pg.approved) } }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) })
  // iframe: size to its content, then paint the precomputed errors
  const onLoad = () => {
    const doc = frame.current && frame.current.contentDocument; if (!doc) return
    doc.body.style.margin = '0'
    if (!doc.getElementById('herr-css')) { const st = doc.createElement('style'); st.id = 'herr-css'
      st.textContent = 'mark.herr{color:inherit;border-radius:2px;background:rgba(207,34,46,.15);outline:2px solid #cf222e}mark.herr.moved{outline-style:dashed}'; doc.head.appendChild(st) }
    const size = () => setIfr({h: Math.max(doc.documentElement.scrollHeight, 200)})
    size(); if (window.ResizeObserver) new ResizeObserver(size).observe(doc.body)
  }
  useEffect(() => {
    const doc = frame.current && frame.current.contentDocument
    if (!doc || !doc.body || !ifr || !diag) return
    if (diag.available && showErr) markErrors(doc, diag)
    else doc.querySelectorAll('mark.herr').forEach(m => { const p = m.parentNode; while (m.firstChild) p.insertBefore(m.firstChild, m); p.removeChild(m); p.normalize() })
  }, [ifr && 1, diag, showErr])
  if (!d) return <p>loading…</p>
  const pg = d.pages[page - 1], h = d.harness_result
  const saveFlags = (next) => { setFlags(next); return post(api(group, `/docs/${encodeURIComponent(id)}/flags`), {flags: next}).then(onChange) }
  const patch = (fid, ch, save = true) => { const next = flags.map(f => f.id === fid ? {...f, ...ch} : f); save ? saveFlags(next) : setFlags(next) }
  const here = flags.filter(f => f.page === page)
  const clamp = (v, hi) => Math.min(hi, Math.max(0, v))
  const pos = (e, side) => { const r = e.currentTarget.getBoundingClientRect()
    return side === 'pdf' ? {x: clamp((e.clientX - r.left) / r.width * 100, 100), y: clamp((e.clientY - r.top) / r.height * 100, 100)}
      : {x: clamp((e.clientX - r.left) / zr, HW), y: clamp((e.clientY - r.top) / zr, ifr ? ifr.h : 1e5)} }
  const down = (side) => (e) => { if (draw !== side) return; e.preventDefault(); const p = pos(e, side); setDrag({side, x0: p.x, y0: p.y, x1: p.x, y1: p.y}) }
  const move = (side) => (e) => { if (drag && drag.side === side) { const p = pos(e, side); setDrag({...drag, x1: p.x, y1: p.y}) } }
  const up = (side) => () => { if (!drag || drag.side !== side) return
    const x0 = Math.min(drag.x0, drag.x1), x1 = Math.max(drag.x0, drag.x1), y0 = Math.min(drag.y0, drag.y1), y1 = Math.max(drag.y0, drag.y1)
    setDrag(null)
    if (x1 - x0 < (side === 'pdf' ? .5 : 4) || y1 - y0 < (side === 'pdf' ? .5 : 4)) return          // a click, not a box
    const base = {id: rid(), page, type: '', note: '', resolved: false, created_at: new Date().toISOString(), reviewer: reviewer || null, html_hash: pg.hash}
    const f = side === 'pdf'
      ? {...base, bbox_pdf: [x0 * pg.pw / 100, y0 * pg.ph / 100, x1 * pg.pw / 100, y1 * pg.ph / 100].map(v => Math.round(v * 10) / 10)}
      : {...base, side: 'html', bbox_pdf: [0, 0, 0, 0], bbox_html: [x0, y0, x1, y1].map(v => Math.round(v * 10) / 10),
         html_text: frame.current && frame.current.contentDocument ? textUnder(frame.current.contentDocument, [x0, y0, x1, y1]) : ''}
    setSel(f.id); setDraw(null); saveFlags([...flags, f]) }
  const pbox = (f) => ({left: 100 * f.bbox_pdf[0] / pg.pw + '%', top: 100 * f.bbox_pdf[1] / pg.ph + '%',
    width: 100 * (f.bbox_pdf[2] - f.bbox_pdf[0]) / pg.pw + '%', height: 100 * (f.bbox_pdf[3] - f.bbox_pdf[1]) / pg.ph + '%'})
  const hbox = (b) => ({left: b[0], top: b[1], width: b[2] - b[0], height: b[3] - b[1]})
  const dragStyle = drag && (drag.side === 'pdf'
    ? {left: Math.min(drag.x0, drag.x1) + '%', top: Math.min(drag.y0, drag.y1) + '%', width: Math.abs(drag.x1 - drag.x0) + '%', height: Math.abs(drag.y1 - drag.y0) + '%'}
    : hbox([Math.min(drag.x0, drag.x1), Math.min(drag.y0, drag.y1), Math.max(drag.x0, drag.x1), Math.max(drag.y0, drag.y1)]))
  const fitL = 1, fitR = Math.round(Math.min(1.5, 560 / HW) * 100) / 100
  const n = d.pages.filter(p => p.approved).length, ap = d.pages.filter(p => !p.ocr).length
  const bad = pg.errors && pg.errors.length > 0
  const fl = (f, i) => <b key={f.id}>⚑{i + 1}</b>
  return <div className="doc">
    <div className="bar2">
      <b>{id}</b> <span className="dim">{n}/{ap} approved · harness {h.status} · recall {h.min_word_recall} precision {h.min_word_precision}</span>
      <span className="push" />
      <span className={flags.some(f => !f.resolved) ? 'warn' : 'dim'}>⚑ {flags.filter(f => !f.resolved).length} open flags</span>
      <button onClick={() => act('all', true)}>Approve all pages</button>
      <button onClick={() => act('all', false)}>Unapprove all</button>
    </div>
    <div className="strip">{d.pages.map(p => <button key={p.page} className={'pgb' + (p.page === page ? ' cur' : '') + (p.approved ? ' ok' : '') + (p.stale ? ' stale' : '') + (p.ocr ? ' ocr' : '') + (p.errors && p.errors.length ? ' bad' : '')}
      onClick={() => setPage(p.page)} title={p.ocr ? 'needs OCR' : (p.errors && p.errors.length) ? p.errors.join('\n') : p.approved ? 'approved' : p.stale ? 'HTML changed since approval' : 'pending'}>{p.page}</button>)}</div>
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
    {bad && <div className="errbar"><b>Harness: this page did not pass.</b> {pg.errors.map((e, i) => <span key={i} className="mono"> {e.replace(/^p\d+: /, '')};</span>)}
      {diag && diag.available && diag.missing.length > 0 && <span> Missing from HTML: <span className="mono">{diag.missing.slice(0, 25).join(' ')}{diag.missing.length > 25 ? ' …' : ''}</span> (red boxes on the PDF).</span>}
      {diag && diag.available && diag.html_marks.length > 0 && <span> Highlighted in the HTML: <mark className="herr extra">extra</mark> not in the PDF, <mark className="herr moved">moved</mark> out of order.</span>}</div>}
    {here.length > 0 && <div className="flags">{here.map((f, i) => <div key={f.id} className={'flagrow' + (f.id === sel ? ' sel' : '')} onClick={() => setSel(f.id)}>
      <b>⚑{i + 1}</b><span className="pill">{f.side === 'html' ? 'HTML' : 'PDF'}</span>
      <select value={f.type} onChange={e => patch(f.id, {type: e.target.value})}><option value="">choose error type</option>{FLAG_TYPES.map(t => <option key={t}>{t}</option>)}</select>
      <input className="note" placeholder="describe the error" value={f.note} onChange={e => patch(f.id, {note: e.target.value}, false)} onBlur={() => saveFlags(flags)} />
      <label><input type="checkbox" checked={f.resolved} onChange={e => patch(f.id, {resolved: e.target.checked})} /> resolved</label>
      <button onClick={() => saveFlags(flags.filter(x => x.id !== f.id))}>delete</button></div>)}</div>}
    <div className="cols2">
      <div className="pane">
        <div className="bar2 ptool"><b>PDF</b><Zoom z={zl} setZ={setZl} fit={fitL} />
          {d.flags_supported && <button className={draw === 'pdf' ? 'on' : ''} onClick={() => setDraw(draw === 'pdf' ? null : 'pdf')} title="Drag a box on the PDF page where something is wrong">{draw === 'pdf' ? 'Drag on the PDF…' : 'Box'}</button>}</div>
        <div className="imgscroll"><div className={'imgwrap' + (draw === 'pdf' ? ' drawing' : '')} style={{width: zl * 100 + '%'}} onMouseDown={down('pdf')} onMouseMove={move('pdf')} onMouseUp={up('pdf')} onMouseLeave={up('pdf')}>
          <img key={'i' + page} draggable={false} src={api(group, `/docs/${encodeURIComponent(id)}/pages/${page}/image`)} alt={`page ${page}`} />
          {showErr && diag && diag.available && diag.pdf_marks.map((m, i) => <div key={'m' + i} className={'fbox miss ' + (m.kind || 'missing')} title={`${m.kind === 'moved' ? 'out of order' : 'missing from HTML'}: ${m.text}`}
            style={{left: 100 * m.bbox[0] / pg.pw + '%', top: 100 * m.bbox[1] / pg.ph + '%', width: 100 * (m.bbox[2] - m.bbox[0]) / pg.pw + '%', height: 100 * (m.bbox[3] - m.bbox[1]) / pg.ph + '%'}} />)}
          {here.filter(f => f.side !== 'html').map(f => <div key={f.id} className={'fbox' + (f.resolved ? ' res' : '') + (f.id === sel ? ' sel' : '')} style={pbox(f)} onMouseDown={e => { e.stopPropagation(); setSel(f.id) }} />)}
          {drag && drag.side === 'pdf' && <div className="fbox sel" style={dragStyle} />}
        </div></div>
      </div>
      <div className="pane">
        <div className="bar2 ptool"><b>HTML</b><Zoom z={zr} setZ={setZr} fit={fitR} />
          {d.flags_supported && <button className={draw === 'html' ? 'on' : ''} onClick={() => setDraw(draw === 'html' ? null : 'html')} title="Drag a box on the extracted HTML where something is wrong">{draw === 'html' ? 'Drag on the HTML…' : 'Box'}</button>}
          <label title="Paint the words the harness found wrong"><input type="checkbox" checked={showErr} onChange={e => setShowErr(e.target.checked)} /> show errors</label></div>
        <div className="imgscroll"><div style={{width: HW * zr, height: (ifr ? ifr.h : 600) * zr, position: 'relative'}}>
          <div className={'hwrap' + (draw === 'html' ? ' drawing' : '')} style={{width: HW, height: ifr ? ifr.h : 600, transform: `scale(${zr})`, transformOrigin: '0 0'}}>
            <iframe ref={frame} key={'f' + page} title="extracted html" scrolling="no" style={{width: HW, height: ifr ? ifr.h : 600}} onLoad={onLoad} src={api(group, `/docs/${encodeURIComponent(id)}/pages/${page}/html`)} />
            <div className="hover" onMouseDown={down('html')} onMouseMove={move('html')} onMouseUp={up('html')} onMouseLeave={up('html')} style={{pointerEvents: draw === 'html' || drag ? 'auto' : 'none'}}>
              {here.filter(f => f.side === 'html').map(f => <div key={f.id} className={'fbox' + (f.resolved ? ' res' : '') + (f.id === sel ? ' sel' : '')} style={{...hbox(f.bbox_html), pointerEvents: 'auto'}} onMouseDown={e => { e.stopPropagation(); setSel(f.id) }} />)}
              {drag && drag.side === 'html' && <div className="fbox sel" style={dragStyle} />}
            </div>
          </div></div></div>
      </div>
    </div>
  </div>
}
