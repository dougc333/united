"""16 answers from new kinds of documents beside their PDF pages, for the person to check. Made from twenty.py.   sixteen_pick.py first, then this -> check16/"""
import html, json, random, sys
from pathlib import Path
import pymupdf
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / "colab"))
import task
OUT = HERE / "check16"; OUT.mkdir(exist_ok=True); LEFT, UP = "<<", "^^"


def table(rows):
    out = []
    for i, r in enumerate(rows):
        line = ""
        for j, c in enumerate(r):
            if c == LEFT and j or c == UP and i: continue
            w = next((k for k in range(1, len(r) - j) if r[j + k] != LEFT), len(r) - j); h = next((k for k in range(1, len(rows) - i) if rows[i + k][j] != UP), len(rows) - i)
            line += f"<td{f' colspan={w}' if w > 1 else ''}{f' rowspan={h}' if h > 1 else ''}>{html.escape(c).replace(chr(10), '<br>')}</td>"
        out.append(f"<tr>{line}</tr>")
    return f"<div class=scroll><table>{''.join(out)}</table></div>"


picks, cards = json.loads((HERE / "curve/check16.json").read_text()), []
for n, x in enumerate(picks, 1):
    page, rel, kind = x["page"], x["rel"], x["kind"]
    with pymupdf.open(HERE.parent / rel) as d:
        p = d[page - 1]
        if p.rotation: p.remove_rotation()
        p.get_pixmap(dpi=int(1500 * 72 / max(p.rect.width, p.rect.height)), alpha=False).pil_save(OUT / f"{n:02d}.jpg", quality=80)
    b = x["blocks"]
    body = "".join(table(x["rows"]) if x["type"] == "table" else f"<p class={x['type']}>{html.escape(x['text'])}</p>" for x in b)
    cards.append(f'<section id="p{n}"><h2>{n}. {kind.capitalize()}: {html.escape(Path(rel).stem)}, page {page}</h2><div class=two><a href="{n:02d}.jpg"><img src="{n:02d}.jpg" alt="PDF page {n}" loading=lazy></a><div class=answer>{body}</div></div>'
        f'<div class=pick role=group aria-label="Page {n}"><button data-n={n} data-v=right>Tables right</button><button data-n={n} data-v=wrong>A table is wrong</button></div></section>')
(OUT / "index.html").write_text("""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Drug lists and other new pages to check</title>
<meta name="claude:search" content="Sixteen PDF pages beside the table answers that code read from them. A person marks each page's tables as right or wrong and copies the result. A plain side-by-side review page.">
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#15161a);--ink:light-dark(#16181d,#eceef2);--line:light-dark(#c9ced8,#454a56);--soft:light-dark(#f1f3f7,#20232a);--go:light-dark(#1747b5,#9dbcff);--bad:light-dark(#b3261e,#ffb1a8)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
header,section{padding:20px max(3vw,16px)}header p{max-width:70ch;margin:.4em 0}h1{font-size:32px;line-height:1.1;margin:0}h2{font-size:18px;margin:0 0 12px;overflow-wrap:anywhere}
section{border-top:1px solid var(--line)}.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px;align-items:start}@media(max-width:760px){.two{grid-template-columns:minmax(0,1fr)}}
img{width:100%;display:block;border:1px solid var(--line)}.scroll{overflow-x:auto;margin:10px 0}table{border-collapse:collapse;font-size:14px;width:100%}td{border:1px solid var(--line);padding:4px 7px;vertical-align:top}
.answer p{margin:.4em 0;font-size:14px}.heading{font-weight:700}.footer{opacity:.7}.item{padding-left:1em}
.bar{position:sticky;top:0;background:var(--soft);padding:10px max(3vw,16px);display:flex;gap:14px;align-items:center;flex-wrap:wrap;z-index:1}
button{font:inherit;min-height:44px;padding:0 16px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:inherit;cursor:pointer}button:focus-visible{outline:3px solid var(--go)}.pick{display:flex;gap:10px;margin-top:14px;flex-wrap:wrap}
button[aria-pressed=true][data-v=right]{border:2px solid var(--go);color:var(--go);font-weight:700}button[aria-pressed=true][data-v=wrong]{border:2px solid var(--bad);color:var(--bad);font-weight:700}
</style></head><body><header><h1>Drug lists and other new pages to check</h1>
<p>These kinds of documents were not among the first 20 pages you checked. Left is the PDF page, right is what code read from it. Mark whether the tables are right: every value in its own row and column, nothing lost. Small text slips don't matter.</p><p>When you're done, copy the result and paste it in the thread. If more than 1 of the 16 is wrong, the page choice is fixed before any training.</p></header>
<div class=bar><span id=count></span><button id=copy>Copy the result</button><span id=said role=status></span></div>
""" + "\n".join(cards) + """
<script>{const K='check16',$=i=>document.getElementById(i);let v={};try{v=JSON.parse(localStorage.getItem(K))||{}}catch{}
v=window.claude?.hot?.data?.v||v;window.claude?.hot?.snapshot?.(()=>({v}));
const text=()=>{const w=[],m=[];for(let n=1;n<=NUM;n++){if(v[n]==='wrong')w.push(n);if(!v[n])m.push(n)}return `Checked ${NUM-m.length} of NUM. Wrong: ${w.join(', ')||'none'}.`+(m.length?` Not checked: ${m.join(', ')}.`:'')};
const draw=()=>{document.querySelectorAll('.pick button').forEach(b=>b.setAttribute('aria-pressed',v[b.dataset.n]===b.dataset.v));$('count').textContent=text()};
document.querySelectorAll('.pick button').forEach(b=>b.onclick=()=>{const n=b.dataset.n;if(v[n]===b.dataset.v)delete v[n];else v[n]=b.dataset.v;try{localStorage.setItem(K,JSON.stringify(v))}catch{}draw()});
$('copy').onclick=()=>navigator.clipboard.writeText(text()).then(()=>$('said').textContent='Copied',()=>$('said').textContent='Copying is blocked here; select the line on the left');draw()}</script></body></html>""".replace("NUM", str(len(picks))))
