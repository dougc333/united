"""Builds demo/opus-vs-colab.html, one file that opens anywhere, from claude/test/. Run: /Users/dc/geha/.venv/bin/python build_demo.py"""
import base64, html as H, io, json, re
from pathlib import Path
import pymupdf
from PIL import Image
from lxml import html
HERE = Path(__file__).resolve().parent; e = H.escape
P = {f"{p['document']}/page-{p['page']:03d}": p for p in json.loads((HERE / "data/test/index.json").read_text())["pages"]}
S = json.loads((HERE / "claude/test/summary.json").read_text())
main = {k: v for k, v in S.items() if v["group"] == "colab wrong"}
extra = {k: v for k, v in S.items() if v["group"] == "left out by dc"}
find = lambda s: next(k for k in S if k.startswith(s))
KY, MD, HRA = find("KY-Medicaid-Handbook-Addendum"), find("MD-Healthy"), find("HRA_")
T = json.loads((HERE / "judge/demo-strict.json").read_text())  # every version judged alike, by the stricter check
def count(k, w):
    return sum(bool(i.get("serious")) and i["check"] != "false" for i in T[f"{k}|{w}"]["issues"])
for k, v in {**main, **extra}.items():  # the final version of a page is its last try
    v.update(colab=0 if k == HRA else count(k, "colab"), first=count(k, "opus 1"), final=count(k, f"opus {v['tries']}"))
colab_n = sum(v["colab"] for v in main.values()); first = sum(v["first"] for v in main.values()); final = sum(v["final"] for v in main.values())
bad_pages = sum(v["colab"] > 0 for v in main.values()); first_pages = sum(v["first"] > 0 for v in main.values()); cleared = 31 - bad_pages
assert len(main) == 32


def pic(k, clip, width, dpi=220):
    d = pymupdf.open(HERE.parent / P[k]["rel_path"]); p = d[P[k]["page"] - 1]
    if p.rotation: p.remove_rotation()
    r = p.rect; x = p.get_pixmap(dpi=dpi, clip=pymupdf.Rect(r.width * clip[0], r.height * clip[1], r.width * clip[2], r.height * clip[3]))
    im = Image.frombytes("RGB", (x.width, x.height), x.samples)
    if im.width > width: im = im.resize((width, im.height * width // im.width), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=86); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def grid(path):
    t = html.parse(str(path)).find(".//table"); g = {}
    for i, r in enumerate(t.iter("tr")):
        j = 0
        for c in r:
            while (i, j) in g: j += 1
            w, h = int(c.get("colspan") or 1), int(c.get("rowspan") or 1)
            for y in range(h):
                for x in range(w): g[i + y, j + x] = c.text_content().strip()
            j += w
    return [[g.get((i, j), "") for j in range(max(j for _, j in g) + 1)] for i in range(max(i for i, _ in g) + 1)]


n = lambda s: re.sub("[^a-z]", "", s.lower())
opus, colab = grid(HERE / "claude/test" / MD / "page.html"), grid(HERE / "data/test" / MD / "after.html")
wrong = total = 0; rows = {}
for r in opus[2:]:
    if not any(r[2:]): continue
    lab = n(r[1]); q = next((x for x in colab if lab in (n(x[0]), n(x[1]))), None)
    q = (q + [""] * 40)[2 if n(q[1]) == lab else 1:][:29]
    total += 29; wrong += sum(a != b for a, b in zip(r[2:], q)); rows[r[1]] = (r[2:], q)
ages = opus[1][2:]
def marks(name, which):
    good, c = rows[name]; v = good if which else c
    return "".join(f'<td class="{"bad" if a != b else ""}">{e(b)}</td>' for a, b in zip(good, v))
pick = ["Medical and family history/update", "Peri-natal history", "Lead assessment by questionnaire", "HIV Test", "Dental education/referral"]
def table(which): return '<div class="scroll"><table class="grid"><tr><th>Age</th>' + "".join(f"<th>{e(a)}</th>" for a in ages) + "</tr>" + "".join(f"<tr><th>{e(x)}</th>{marks(x, which)}</tr>" for x in pick) + "</table></div>"

def body(path, start, stop):
    a = html.parse(str(path)).find(".//article"); s = html.tostring(a, encoding="unicode"); s = re.sub(r'\s(id|data-[a-z]+)="[^"]*"', "", s)
    i = s.index(start); i = s.rindex("<h", 0, i); return s[i:s.rindex("<li", i, s.index(stop, i))]
hra_b = html.fromstring("<div>" + body(HERE / "data/test" / HRA / "before.html", "Medical services and treatments", "Dental treatments including") + "</div>")
hra_o = html.fromstring("<div>" + body(HERE / "claude/test" / HRA / "page.html", "Medical services and treatments", "Dental treatments including") + "</div>")
box = lambda t: html.tostring(t, encoding="unicode")
codes = [("Health Plan", "80840", "08640"), ("Medicaid ID", "A999999991", "A99999991"), ("Group Number", "KYXXX", "KYYYYX"), ("Rx Grp", "KYM01", "KYNUI"), ("Rx PCN", "KYPROD1", "KYPROC1"), ("Printed", "02/01/2023", "03/01/2023")]
otext, ctext = (html.parse(str(f)).getroot().text_content() for f in (HERE / "claude/test" / KY / "page.html", HERE / "data/test" / KY / "after.html"))
for _, a, b in codes: assert a in otext and b in ctext and b not in otext, (a, b)
name = lambda k: f"{e(P[k]['title'])}, page {P[k]['page']}"
listing = "".join(f"<tr><td>{name(k)}</td><td>{'no result' if k == HRA else v['colab']}</td><td>{v['first']}</td><td>{v['final']}</td></tr>" for k, v in sorted(main.items(), key=lambda x: (-x[1]["colab"], x[0])))
fixed = next(k for k, v in main.items() if v["first"])
doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Reading hard PDF pages: open model and Claude Opus 5.6</title><style>
:root{{--ink:#18222f;--dim:#566273;--line:#d7dce3;--bad:#b3261e;--good:#17693a}}*{{box-sizing:border-box}}body{{margin:0;font:16px/1.55 -apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color:var(--ink);background:#fff}}main{{max-width:1080px;margin:0 auto;padding:44px 24px 70px}}
h1{{font-size:31px;line-height:1.2;margin:0 0 10px;letter-spacing:-.01em;text-wrap:balance}}h2{{font-size:22px;margin:52px 0 6px}}p{{max-width:74ch;margin:8px 0}}.dim{{color:var(--dim)}}
.score{{display:grid;grid-template-columns:repeat(3,1fr);margin:28px 0 14px;border:1px solid var(--line);border-radius:8px}}.score div{{padding:18px 22px}}.score div+div{{border-left:1px solid var(--line)}}.score b{{display:block;font-size:46px;line-height:1.1;font-variant-numeric:tabular-nums}}.r{{color:var(--bad)}}.g{{color:var(--good)}}
table{{border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{border-bottom:1px solid var(--line);padding:6px 12px 6px 0;text-align:left;vertical-align:top}}.codes td{{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:15px}}.codes td:first-child{{font-family:inherit}}
img{{width:100%;border:1px solid var(--line);display:block}}.cols{{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:14px}}.cols h3,h3{{font-size:15px;margin:18px 0 6px}}.cols h3{{margin-top:0}}.pane{{border:1px solid var(--line);padding:4px 16px;font-size:14px}}.pane h1,.pane h2,.pane h3{{font-size:16px;margin:8px 0}}.pane ul{{list-style:none;padding-left:18px;margin:2px 0}}.pane li{{position:relative}}.pane .m{{position:absolute;left:-14px}}
.scroll{{overflow-x:auto}}.grid td,.grid th{{border:1px solid var(--line);padding:3px 5px;font-size:12.5px;text-align:center}}.grid td{{min-width:27px}}.grid tr>th:first-child{{text-align:left;min-width:170px;font-weight:500}}.grid .bad{{background:#f8d3d0;color:var(--bad);font-weight:700}}
@media(max-width:760px){{.score,.cols{{grid-template-columns:1fr}}.score div+div{{border-left:0;border-top:1px solid var(--line)}}}}@media print{{h2{{break-after:avoid}}img,.pane,table{{break-inside:avoid}}}}</style></head><body><main>
<h1>On 32 pages where the open model did badly, Claude Opus 5.6 ended with {final} serious errors</h1>
<p>We turn UnitedHealthcare PDF documents into structured text. An open model running on Google Colab (Qwen3.8-27B) made serious errors on some pages. Claude Opus 5.6 converted those same pages from the same input.</p>
<div class="score"><div><b class="r">{colab_n}</b>serious errors, open model<br><span class="dim">on {bad_pages} of 31 pages; it gave no result for 1 more</span></div><div><b>{first}</b>serious errors, Opus first try<br><span class="dim">on {first_pages} of 32 pages</span></div><div><b class="g">{final}</b>serious errors, Opus after one correction<br><span class="dim">on all 32 pages</span></div></div>
<p>A serious error misleads a reader or a search: a wrong word or number, missing text, a value in the wrong row or column, or text in an order that changes its meaning.</p>
<p><strong>What this does and doesn't show.</strong> These pages were chosen because a first check found serious errors in the open model's version, or it gave no result. The result shows that Opus can handle the pages that model could not. It is not an error rate for all documents, and it doesn't promise zero errors on other pages. A second Claude model and code did the checking; a person has not yet checked the Opus pages one by one.</p>

<h2>Example 1: codes on an insurance card</h2><p>The open model misread six codes on this specimen card. Opus got all six right.</p>
<img src="{pic(KY, (.07, .735, .80, .905), 1500, 300)}" alt="Specimen insurance card, front and back, as printed in the PDF">
<div class="scroll"><table class="codes" style="margin-top:14px;min-width:560px"><tr><th>On the card</th><th>PDF</th><th>Open model</th><th>Claude Opus 5.6</th></tr>{"".join(f'<tr><td>{a}</td><td>{b}</td><td class="r">{c}</td><td class="g">{b}</td></tr>' for a, b, c in codes)}</table></div>

<h2>Example 2: a dense table</h2><p>This schedule has 35 rows of marks under 29 ages. In the open model's version, {wrong} of {total:,} positions were wrong. In Opus's version none were, compared by code with where each mark is printed in the PDF.</p>
<img src="{pic(MD, (.02, .07, .98, .30), 1700, 220)}" alt="Top of the Maryland Healthy Kids schedule as printed">
<h3>Open model, five of the rows (wrong positions in red)</h3>{table(0)}<h3>Claude Opus 5.6, the same rows</h3>{table(1)}

<h2>Example 3: lists printed in columns</h2><p>The open model stopped with an error on this page, so the middle column shows the automatic first draft both models started from. It reads across the columns and turns the second column into sub-items. Opus restored the lists.</p>
<div class="cols"><div><h3>PDF</h3><img src="{pic(HRA, (0, .2, 1, .8), 900)}" alt="Lists of eligible expenses in three columns"></div><div><h3>First draft (no result from the open model)</h3><div class="pane">{box(hra_b)}</div></div><div><h3>Claude Opus 5.6</h3><div class="pane">{box(hra_o)}</div></div></div>

<h2>How it was tested</h2>
<p><strong>Pages.</strong> The open model was tested on 208 pages it completed, and a first check found serious errors on 41. Ten of those 41 were left out of this comparison, most of them because they are notices in many languages. The 32 pages are the other 31 plus one page the open model could not finish. Examples 1 and 2 are two of the pages left out, added here as illustrations: the open model had {sum(v['colab'] for v in extra.values())} serious errors on them and Opus had {sum(v['final'] for v in extra.values())}. They are not in the totals above.</p>
<p><strong>Counted again with a stricter check.</strong> An earlier version of this page used the first check. All numbers of errors here now come from a stricter check, used the same way on both models' versions. It no longer finds a serious error in the open model's version of {cleared} of the 31 pages. They stay in the list with a 0. On one of them it overlooked labels missing from a flowchart, so no check is perfect.</p>
<p><strong>Same input.</strong> Opus got the page picture, the text stored in the PDF and the same first draft. It was not told where the open model had failed. The instructions were not identical: the open model corrected the draft step by step, while Opus wrote the page again.</p>
<p><strong>Who checked.</strong> A different Claude model (Sonnet 5.6), in separate conversations, judged both versions with the same questions. In a test with 60 mistakes planted in tables on English pages, it caught all 60. On 30 pages without a planted mistake it raised 2 alarms, and both were real errors. Code also compared words and numbers with the PDF's own text where that was possible.</p>
<p><strong>The corrections.</strong> On {first_pages} of the 32 pages the first try had serious errors: two listed sub-benefits at the same level as the main benefits, and two turned a table of supplies and costs into headings and paragraphs, so a cost no longer stood next to its supply. Opus got the remarks for each page and corrected it once. The first check had overlooked or rated as small the errors on 3 of these 4 pages.</p>
<p><strong>Other pages.</strong> Opus also read 167 pages where the open model made only small errors or none. The first, less strict check found no serious error in Opus's versions of them. They have not had the stricter check.</p>
<h2>All 32 pages</h2><div class="scroll"><table><tr><th>Page</th><th>Open model</th><th>Opus, first try</th><th>Opus, corrected</th></tr>{listing}<tr><th>Total</th><th>{colab_n}</th><th>{first}</th><th>{final}</th></tr></table></div>
<p class="dim">Serious errors per page. Tested 25 December 2026. Source documents are public PDFs from UnitedHealthcare's website.</p></main></body></html>"""
out = HERE / "demo/opus-vs-colab.html"; out.write_text(doc, encoding="utf-8"); print(out, f"{len(doc) / 1e6:.1f} MB", colab_n, first, final, "table", wrong, total)
