import React, {useEffect, useState} from 'react'
import {createRoot} from 'react-dom/client'
import './style.css'
import Review from './Review.jsx'

const get = (u) => fetch(u).then(r => r.json())
const post = (u) => fetch(u, {method: 'POST'}).then(async r => { if (!r.ok) alert((await r.json()).detail); return r })
const UI = 'http://127.0.0.1:8243/namespaces/default/workflows/'

async function startAndOpenReview(c) {
  const r = await fetch(`/api/categories/${c.id}/review`, {method: 'POST'})
  if (!r.ok) {
    alert((await r.json()).detail || `Could not start review server for ${c.name}`)
    return
  }
  const {url} = await r.json()
  // Use the current tab so this also works in browsers that suppress popups,
  // including the in-app browser. The browser Back button returns to the dashboard.
  window.location.assign(url)
}

function usePoll(url, ms = 2000) {
  const [d, setD] = useState(null)
  useEffect(() => { const f = () => get(url).then(setD).catch(() => {}); f(); const t = setInterval(f, ms); return () => clearInterval(t) }, [url])
  return d
}

function Bar({done, total, failed}) {
  const p = total ? (done / total) * 100 : 0, f = total ? (failed / total) * 100 : 0
  return <div className="bar"><div className="ok" style={{width: p - f + '%'}} /><div className="bad" style={{width: f + '%'}} /></div>
}

function Categories() {
  const cats = usePoll('/api/categories')
  if (!cats) return <p>loading…</p>
  return <table><thead><tr><th>#</th><th>category</th><th>PDFs</th><th>workflow</th><th>progress</th><th>pass / fail</th><th>qc approved</th><th></th></tr></thead><tbody>
    {cats.map(c => { const s = c.state || {}; const live = c.workflow_status === 'RUNNING'
      return <tr key={c.id}><td>{c.rank}</td><td>{c.name}</td><td>{c.pdfs}</td>
        <td><span className={'pill ' + (c.workflow_status || 'none')}>{c.workflow_status || 'not run'}</span> {s.phase}{c.qc_workflow && c.qc_workflow.state && c.qc_workflow.status === 'RUNNING' && ` ${c.qc_workflow.state.phase} ${c.qc_workflow.state.done}/${c.qc_workflow.state.total}`}</td>
        <td style={{minWidth: 160}}>{s.total ? <><Bar done={s.done} total={s.total} failed={s.failed} /> {s.done}/{s.total}</> : '—'}</td>
        <td>{s.total ? `${s.passed} / ${s.failed}` : (c.qc.harness_pass != null ? `${c.qc.harness_pass} pass (last build)` : '—')}</td>
        <td>{c.qc.approved_pages != null ? `${c.qc.approved_pages}/${c.qc.approvable_pages} pages` : '—'}
          <div>{c.review_url ? <a href={c.review_url}>open review</a>
            : <button onClick={() => startAndOpenReview(c)}>start review</button>}</div></td>
        <td>{live ? <><button onClick={() => post(`/api/categories/${c.id}/pause`)}>pause</button> <button onClick={() => post(`/api/categories/${c.id}/resume`)}>resume</button></>
            : <button onClick={() => post(`/api/categories/${c.id}/start`)}>run</button>}
          {' '}<a href={UI + 'united-' + c.id} target="_blank">temporal</a>
          {s.failures && s.failures.length > 0 && <details><summary>{s.failures.length} failing</summary>{s.failures.map(f => <div key={f.stem} className="mono">{f.stem}: {f.error}</div>)}</details>}</td></tr> })}
  </tbody></table>
}

function ApprovalPages() {
  const cats = usePoll('/api/categories')
  if (!cats) return <p>loading…</p>

  return <section>
    <h2>Approval pages</h2>
    <p className="dim">Open the approval page for any document group from one place.</p>
    <table><thead><tr><th>#</th><th>group</th><th>PDFs</th><th>approvals</th><th></th></tr></thead><tbody>
      {cats.map(c => {
        return <tr key={c.id}>
          <td>{c.rank}</td><td>{c.name}</td><td>{c.pdfs}</td>
          <td>{c.qc.approved_pages != null ? `${c.qc.approved_pages}/${c.qc.approvable_pages} pages` : '—'}</td>
          <td>{c.review_port ? <button onClick={() => startAndOpenReview(c)}>Open approval page</button> : 'not available'}</td>
        </tr>
      })}
    </tbody></table>
  </section>
}

function Queues() {
  const q = usePoll('/api/queues', 3000)
  if (!q) return <p>loading…</p>
  return <table><thead><tr><th>task queue</th><th>workers (workflow / activity pollers)</th><th>backlog</th></tr></thead><tbody>
    {q.map(r => <tr key={r.queue}><td className="mono">{r.queue}</td>
      <td>{r.workflow_pollers.length} / {r.activity_pollers.length} {r.workflow_pollers.length + r.activity_pollers.length === 0 && <b className="warn">no worker</b>}
        <div className="mono dim">{[...new Set(r.workflow_pollers)].join(', ')}</div></td><td>{r.backlog}</td></tr>)}</tbody></table>
}

function Workflows() {
  const w = usePoll('/api/workflows', 3000)
  if (!w) return <p>loading…</p>
  return <table><thead><tr><th>workflow id</th><th>type</th><th>status</th><th>queue</th><th>started</th></tr></thead><tbody>
    {w.map(r => <tr key={r.id + r.start}><td><a href={UI + r.id} target="_blank" className="mono">{r.id}</a></td><td>{r.type}</td>
      <td><span className={'pill ' + r.status}>{r.status}</span></td><td className="mono">{r.queue}</td><td>{new Date(r.start).toLocaleString()}</td></tr>)}</tbody></table>
}

function Schema() {
  const s = usePoll('/api/schema', 60000)
  return s ? <pre>{JSON.stringify(s, null, 2)}</pre> : <p>loading…</p>
}

function App() {
  const tabs = {categories: Categories, approvals: ApprovalPages, review: Review, queues: Queues, workflows: Workflows, schema: Schema}
  const [tab, setTab] = useState(() => {
    const requested = window.location.hash.slice(1)
    return requested in tabs ? requested : 'categories'
  })
  useEffect(() => {
    const sync = () => { const requested = window.location.hash.slice(1); if (requested in tabs) setTab(requested) }
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  const selectTab = (name) => { window.location.hash = name; setTab(name) }
  const T = tabs[tab]
  return <div><header><h1>United document workflows</h1>
    <nav>{Object.keys(tabs).map(k => <button key={k} className={k === tab ? 'on' : ''} onClick={() => selectTab(k)}>{k === 'review' ? '30-group review' : k}</button>)}
      <button onClick={() => confirm('Start every category?') && post('/api/start-all')}>run all</button></nav></header><T /></div>
}
createRoot(document.getElementById('root')).render(<App />)
