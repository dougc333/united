"""Build src/review.html: every PDF page (left) next to its extracted HTML (right), for all PDFs in files.txt.

    python src/build_review.py

Page images go to out/pages/<stem>/page-N.jpg, image crops to out/html/<stem>_assets/. The review page is a single
static file and needs those folders next to it (../out/...). Open it with:  open src/review.html
"""
import html
import json
import multiprocessing as mp
import re
import statistics
from pathlib import Path

import pymupdf

import harness_text as ht

BASE, OUT = ht.BASE, ht.OUT
ZOOM = 1.1

CSS = """body{font:14px -apple-system,"Segoe UI",sans-serif;margin:0;color:#071f36;background:#f4f7f9}
nav{position:sticky;top:0;background:#fff;border-bottom:1px solid #d6dee6;padding:10px 20px;z-index:5}
nav a{display:inline-block;margin:2px 6px 2px 0;text-decoration:none;color:#071f36;font-size:12px}
nav .tools{margin-bottom:6px}nav label{margin-right:12px}main{padding:20px;max-width:1900px;margin:auto}
details.doc{background:#fff;border:1px solid #d6dee6;border-radius:10px;margin-bottom:12px}
details.doc>summary{cursor:pointer;padding:10px 16px;font-size:15px;font-weight:600;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.b{font-size:11px;padding:2px 8px;border-radius:10px;font-weight:normal}.pass{background:#d9f2e3}.fail{background:#ffd9d9}.ocr{background:#fff1c9}
.m{color:#5f6f7f;font-size:12px;font-weight:normal}.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start;padding:0 16px 16px}
.cols>.l img{width:100%;border:1px solid #d6dee6;display:block}.pgno{font-size:11px;color:#5f6f7f;margin:2px 0 3px}
.errs{color:#a00;font-size:12px;margin:0 16px 8px;padding-left:34px}button{font:inherit;font-size:12px;padding:3px 10px;border:1px solid #9aa9b8;border-radius:6px;background:#fff;cursor:pointer;margin-right:6px}
.cols.approved{background:#f1faf4}button.ap.on,button.apdoc{background:#fff}button.ap.on{background:#d9f2e3;border-color:#2f9e5b;color:#145a32}
.stale{color:#a00;font-size:11px;margin-left:6px}.phead{display:flex;align-items:center;gap:8px;margin:2px 0 4px}.phead .pgno{margin:0}.push{margin-left:auto}
.fp{font:14px/1.5 Calibri,-apple-system,"Segoe UI",sans-serif;color:#071f36;padding:8px 22px;background:#fff;border:1px solid #d6dee6;border-radius:8px}
.fp article.page{padding:0;background:none;box-shadow:none;margin:0;max-width:none}
.fp h1{font:700 1.5rem/1.15 Georgia,serif;margin:.2em 0 .5em}.fp h2{font-size:1.15rem;margin:1em 0 .3em}.fp h3{font-size:1rem;margin:.9em 0 .3em}
.fp h4{font-size:.92rem;margin:.8em 0 .25em}.fp p{margin:.45em 0}.fp .center{text-align:center}.fp p.item{margin:.25em 0}
.fp p.l1{padding-left:1.4em;text-indent:-1.4em}.fp p.l2{padding-left:3em;text-indent:-1.4em}.fp p.l3{padding-left:4.6em;text-indent:-1.4em}
.fp img{max-width:100%}.fp .wm,.fp footer{color:#5f6f7f;font-size:.8em}.fp footer{margin-top:1.2em;padding-top:.4em;border-top:1px solid #d6dee6}"""

JS = """
function openDoc(id){const d=document.getElementById(id);if(d)d.open=true;}
document.querySelectorAll('nav a[href^="#"]').forEach(a=>a.addEventListener('click',()=>openDoc(a.getAttribute('href').slice(1))));
if(location.hash)openDoc(location.hash.slice(1));
document.getElementById('openall').onclick=()=>document.querySelectorAll('details.doc').forEach(d=>d.open=true);
document.getElementById('closeall').onclick=()=>document.querySelectorAll('details.doc').forEach(d=>d.open=false);
document.querySelectorAll('nav input[type=checkbox]').forEach(i=>i.addEventListener('change',()=>{
  const on=[...document.querySelectorAll('nav input:checked')].map(x=>x.value);
  document.querySelectorAll('details.doc').forEach(d=>d.hidden=!on.includes(d.dataset.status));}));

const STORE_KEY='group01-review-approvals:'+location.pathname;     // {"<pdf>/<page>": {h: html hash, at: iso time, by: reviewer}}
const SERVER=location.protocol.startsWith('http');                   // served by serve_review.py -> approvals saved as JSON files
let store={};
const notice=document.createElement('span');notice.className='m';notice.setAttribute('role','status');
document.querySelector('nav .tools').append(notice);
try{store=JSON.parse(localStorage.getItem(STORE_KEY)||'{}');}catch{notice.textContent='Approval storage is unavailable in this browser.';}
for(const k of Object.keys(store))if(typeof store[k]==='string')store[k]={h:store[k]};      // older format
const reviewerBox=document.getElementById('reviewer');
try{reviewerBox.value=localStorage.getItem('group01-reviewer')||'';}catch{}
reviewerBox.addEventListener('change',()=>{try{localStorage.setItem('group01-reviewer',reviewerBox.value.trim());}catch{}});
const saveLocal=()=>{try{localStorage.setItem(STORE_KEY,JSON.stringify(store));}catch{notice.textContent='Approvals could not be saved in this browser.';}};
const rows=()=>[...document.querySelectorAll('.cols[data-key]')];
const isOn=r=>store[r.dataset.key]&&store[r.dataset.key].h===r.dataset.hash;
const stamp=r=>({h:r.dataset.hash,at:new Date().toISOString(),by:reviewerBox.value.trim()||null});
const stemOf=k=>k.split('/')[0];
// an approval made by the earlier per-PDF button counts for every page of that PDF
document.querySelectorAll('details.doc').forEach(d=>{
  const old='group01-review-approval:'+location.pathname+':'+d.id;
  try{if(localStorage.getItem(old)==='approved'){d.querySelectorAll('.cols[data-key]').forEach(r=>store[r.dataset.key]=stamp(r));localStorage.removeItem(old);saveLocal();}}catch{}
});
let queued=new Set(),timer=null;
// stems whose approvals are not yet on the server; kept in localStorage so a refresh or crash cannot lose them
const DIRTY_KEY=STORE_KEY+':dirty';
let dirty=new Set();try{dirty=new Set(JSON.parse(localStorage.getItem(DIRTY_KEY)||'[]'));}catch{}
const saveDirty=()=>{try{localStorage.setItem(DIRTY_KEY,JSON.stringify([...dirty]));}catch{}};
const pagesOf=s=>{const pages={};for(const [k,v] of Object.entries(store))if(stemOf(k)===s)pages[k.split('/')[1]]={hash:v.h,approved_at:v.at,reviewer:v.by};return pages;};
function sync(stems){
  saveLocal();
  if(!SERVER){notice.textContent='Saved in this browser only. Run python src/serve_review.py and open the address it prints to write JSON files.';return;}
  stems.forEach(s=>{queued.add(s);dirty.add(s);});saveDirty();clearTimeout(timer);timer=setTimeout(flush,150);
}
async function flush(keepalive=false){
  const stems=[...queued];queued=new Set();
  const res=await Promise.all(stems.map(async s=>{
    try{const r=await fetch('/api/approvals/'+encodeURIComponent(s),{method:'POST',keepalive,headers:{'Content-Type':'application/json'},body:JSON.stringify({pages:pagesOf(s)})});
        if(!r.ok)throw new Error(r.status);dirty.delete(s);return 1;}catch(e){return 0;}
  }));
  saveDirty();const n=res.filter(Boolean).length,fail=res.length-n;
  notice.textContent=fail?'SAVE FAILED for '+fail+' document(s); they stay marked unsaved and are retried when the page reloads.':
    'Saved '+n+' approval file'+(n===1?'':'s')+' and qc-result.json.';
}
// a refresh right after a click must not drop the click: send what is queued before the page goes away
addEventListener('pagehide',()=>{if(queued.size)flush(true);});
function paint(){
  let ok=0;
  rows().forEach(r=>{
    const on=isOn(r),b=r.querySelector('button.ap');
    r.classList.toggle('approved',on);b.textContent=on?'Unapprove':'Approve';b.classList.toggle('on',on);b.setAttribute('aria-pressed',String(on));
    r.querySelector('.stale').textContent=store[r.dataset.key]&&!on?'approval void: output changed':'';
    if(on)ok++;
  });
  document.querySelectorAll('details.doc').forEach(d=>{
    const rs=[...d.querySelectorAll('.cols[data-key]')],n=rs.filter(isOn).length;
    d.querySelector('.cnt').textContent=n+'/'+rs.length+' approved';
    const b=d.querySelector('button.apdoc');b.textContent=rs.length&&n===rs.length?'Unapprove all pages':'Approve all pages';b.disabled=!rs.length;
  });
  document.getElementById('total').textContent=ok+'/'+rows().length+' pages approved';
}
document.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;let stems=[];
  if(b.classList.contains('ap')){
    const r=b.closest('.cols');isOn(r)?delete store[r.dataset.key]:store[r.dataset.key]=stamp(r);stems=[stemOf(r.dataset.key)];
  }else if(b.classList.contains('apdoc')){
    e.preventDefault();e.stopPropagation();                 // the button sits inside <summary>
    const d=b.closest('details'),rs=[...d.querySelectorAll('.cols[data-key]')],all=rs.every(isOn);
    rs.forEach(r=>all?delete store[r.dataset.key]:store[r.dataset.key]=stamp(r));stems=[d.id];
  }else if(b.id==='approveall'){
    rows().forEach(r=>store[r.dataset.key]=stamp(r));stems=[...new Set(rows().map(r=>stemOf(r.dataset.key)))];
  }else if(b.id==='clearall'){
    if(!confirm('Remove every page approval for this review page'+(SERVER?' (this also rewrites the approval files)':'')+'?'))return;
    stems=[...new Set(Object.keys(store).map(stemOf))];store={};
  }else if(b.id==='export'){
    const out=Object.entries(store).map(([k,v])=>({pdf:stemOf(k),page:+k.split('/')[1],hash:v.h,approved_at:v.at,reviewer:v.by}));
    const url=URL.createObjectURL(new Blob([JSON.stringify({exported_at:new Date().toISOString(),approvals:out},null,2)],{type:'application/json'}));
    Object.assign(document.createElement('a'),{href:url,download:'group01-approvals.json'}).click();return;
  }else return;
  sync(stems);paint();
});
document.getElementById('import').addEventListener('change',async e=>{
  const f=e.target.files[0];if(!f)return;const stems=new Set();
  for(const r of JSON.parse(await f.text()).approvals||[]){store[r.pdf+'/'+r.page]={h:r.hash,at:r.approved_at,by:r.reviewer};stems.add(r.pdf);}
  sync([...stems]);paint();
});
document.querySelector('label.imp').addEventListener('click',()=>document.getElementById('import').click());
(async function init(){
  if(SERVER){
    try{
      const j=await (await fetch('/api/approvals',{cache:'no-store'})).json();
      // the server's copy wins for every document that has no unsaved changes here; unsaved ones are kept and re-sent
      for(const k of Object.keys(store))if(!dirty.has(stemOf(k)))delete store[k];
      for(const [s,pages] of Object.entries(j))if(!dirty.has(s))for(const [p,a] of Object.entries(pages))store[s+'/'+p]={h:a.hash,at:a.approved_at,by:a.reviewer};
      saveLocal();notice.textContent='Approvals load from and save to approvals/*.approval.json.';
      if(dirty.size){dirty.forEach(x=>queued.add(x));notice.textContent='Re-sending '+dirty.size+' document(s) with unsaved approvals…';flush();}
    }catch{notice.textContent='Could not read approvals from the server; showing the copy kept in this browser.';}
  }else notice.textContent='Opened as a file: approvals stay in this browser. Use serve_review.py to save JSON files.';
  paint();
})();
"""


def build_doc(rel: str) -> dict:
    pdf = ht.ROOT / rel
    stem = pdf.stem
    pdir = OUT / "pages" / stem
    pdir.mkdir(parents=True, exist_ok=True)
    rec = ht.run_pdf(pdf)                       # renders html, writes the draft spec if missing, checks it
    doc, pages = ht.process(pdf)
    rows = []
    for pno, page, data in pages:
        page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False).save(pdir / f"page-{pno}.jpg", jpg_quality=70)
        body = ht.review_body(page, pno, data, stem)
        rows.append((pno, body, data["needs_ocr"]))
    doc.close()
    return {"rec": rec, "rows": rows}


def main() -> None:
    with mp.Pool(8) as pool:
        docs = pool.map(build_doc, ht.files())
    assemble(docs)


def assemble(docs: list[dict]) -> None:
    """Write src/review.html from the per-document results of build_doc (also used by the Temporal QC workflow)."""
    sections, nav = [], []
    for d in docs:
        r, stem = d["rec"], d["rec"]["stem"]
        status = "fail" if r["errors"] else "pass"
        ocr = len(r["ocr_pages"])
        badges = (f'<span class="b {status}">spec {status}</span>'
                  + (f'<span class="b ocr">{ocr} page{"s" if ocr != 1 else ""} need OCR</span>' if ocr else ""))
        nav.append(f'<a href="#{stem}"><span class="b {status}">{status[0].upper()}</span> {stem}</a>')
        errs = ("<ul class='errs'>" + "".join(f"<li>{html.escape(e[:240])}</li>" for e in r["errors"][:8]) + "</ul>"
                if r["errors"] else "")
        body = []
        for pno, html_body, is_ocr in d["rows"]:
            img = (f'<div class="l"><div class="pgno">PDF page {pno}</div>'
                   f'<img loading="lazy" src="../out/pages/{stem}/page-{pno}.jpg" alt="{stem} page {pno}"></div>')
            if is_ocr:        # no HTML was generated, so there is nothing to approve
                body.append(f'<div class="cols">{img}<div><div class="pgno">extracted HTML (needs OCR)</div>'
                            f'<div class="fp">{html_body}</div></div></div>')
                continue
            h = ht.page_hash(html_body)
            body.append(
                f'<div class="cols" data-key="{stem}/{pno}" data-hash="{h}">{img}'
                f'<div><div class="phead"><span class="pgno">extracted HTML, page {pno}</span>'
                f'<span class="push"><button class="ap" type="button">Approve</button><span class="stale"></span></span></div>'
                f'<div class="fp">{html_body}</div></div></div>')
        sections.append(
            f'<details class="doc" id="{stem}" data-status="{status}"><summary>{stem} {badges}'
            f'<span class="m cnt"></span><button class="apdoc" type="button">Approve all pages</button>'
            f'<span class="m">{r["pages"]} pages &middot; {r["blocks"]} blocks &middot; min recall {r["min_recall"]:.3f} '
            f'precision {r["min_precision"]:.3f} order {r["min_order"]:.3f} &middot; {html.escape(r["pdf"])}</span></summary>'
            f'{errs}{"".join(body)}</details>')
    n_pages = sum(d["rec"]["pages"] for d in docs)
    n_ocr = sum(len(d["rec"]["ocr_pages"]) for d in docs)
    tools = ('<div class="tools"><a href="http://localhost:5173/#review" '
             'style="float:right;display:inline-block;padding:5px 12px;border:1px solid #5b7897;border-radius:6px;background:#eef6ff;color:#071f36;text-decoration:none;margin:0 0 6px 12px">← Back to 30 groups</a>'
             '<button id="openall">Expand all</button><button id="closeall">Collapse all</button>'
             '<button id="approveall">Approve all</button><button id="clearall">Unapprove all</button>'
             '<button id="export">Export approvals</button><label class="imp"><button type="button">Import</button>'
             '<input id="import" type="file" accept="application/json" hidden></label><input id="reviewer" placeholder="reviewer (optional)" size="18"><span id="total" class="m"></span>'
             + "".join(f'<label><input type="checkbox" value="{v}" checked> {v}</label>' for v in ("pass", "fail"))
             + f'<span class="m">{len(docs)} PDFs, {n_pages} pages, {n_ocr} need OCR</span></div>')
    (BASE / "src" / "review.html").write_text(
        f'<!doctype html><html><head><meta charset="utf-8"><title>Group 1 review: pre-sale material</title>'
        f'<style>{CSS}</style></head><body><nav>{tools}<div>{"".join(nav)}</div></nav>'
        f'<main>{"".join(sections)}</main><script>{JS}</script></body></html>')
    print(f"src/review.html: {len(docs)} PDFs, {n_pages} pages, {n_ocr} OCR pages; "
          f"{sum(not d['rec']['errors'] for d in docs)}/{len(docs)} pass")


if __name__ == "__main__":
    main()
