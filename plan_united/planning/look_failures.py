import json,collections,sys,re
sys.path.insert(0,'../src')
import pypdfium2,lxml.html,checks
from earlier_docling import ROOT,OLD
S=[json.loads(l) for l in open('earlier_docling.jsonl')]; S=[x[1:] for x in S if x[0]=='tables']
b=lambda x:'match' if x[3]<=.02 and x[4]<=.02 else 'lost>50%' if x[3]>.5 else 'lost 5-50%' if x[3]>.05 else 'lost 2-5%' if x[3]>.02 else 'added only'
print(collections.Counter(b(x) for x in S), 'repeated docs', len({x[0] for x in S}))
kinds=collections.Counter(x[0].split('/')[-2] for x in S); print(kinds.most_common(12))
for x in S:
    if b(x)=='match': continue
    r,p=x[:2]
    import os
    if not os.path.exists(ROOT+r): print('moved',r); continue
    t=pypdfium2.PdfDocument(ROOT+r)[p-1].get_textpage().get_text_range()
    h=lxml.html.parse(OLD+r[:-4]+f"/page-{p:03d}.html").getroot().find('body')
    for s in list(h.iter('style','script')): s.drop_tree()
    a=collections.Counter(checks.words(t)); o=collections.Counter(checks.words(' '.join(h.itertext())))
    print(b(x),r.split('/')[-1][:45],p,x[2:],'imgs',len(list(h.iter('img'))),'LOST',list((a-o).elements())[:14],'ADD',list((o-a).elements())[:12])
