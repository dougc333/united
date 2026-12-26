"""Planning probe: do two independent PDF readers (PyMuPDF, pdfium) agree on a random sample of prose pages?"""
import random, re, sqlite3, sys
from collections import Counter
import pymupdf, pypdfium2 as pdfium
con=sqlite3.connect("file:/Users/dc/united/rsi/data/corpus.db?mode=ro",uri=True)
rows=con.execute("select rel_path,page_num from canonical_pages where route_category='prose_or_skip' and is_blank_form=0 and word_count>40").fetchall()
random.seed(3); rows=random.sample(rows,400)
tok=lambda s: Counter(re.findall(r"[^\W_]+", s.replace("\xad","").replace("\ufffe","").replace("\x02","")))
bad=[];n=0
for rel,p in rows:
    f="/Users/dc/united/"+rel
    a=tok(pymupdf.open(f)[p-1].get_text()); d=pdfium.PdfDocument(f); b=tok(d[p-1].get_textpage().get_text_range()); d.close()
    miss=sum((b-a).values()); extra=sum((a-b).values()); t=max(1,sum(b.values()))
    if (miss+extra)/t>.01: bad.append((round((miss+extra)/t,3),rel[-70:],p,list((b-a))[:5],list((a-b))[:5]))
print(len(rows),"pages; disagree >1%:",len(bad))
for r in sorted(bad,reverse=True)[:25]: print(r)
