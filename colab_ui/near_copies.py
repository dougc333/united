"""How many of the hard pages in batch 2 are near copies of each other? Uses no model.

    /Users/dc/geha/.venv/bin/python near_copies.py [run.db] [out.json]

Pages with the same key are copies. "words": numbers are ignored. "amounts": amounts count, but document codes, page numbers and phone numbers
are ignored, so copies can still differ in those. Pages with under 25 words also need the same small picture.
"""
import sqlite3,json,re,sys,collections as C,hashlib
from multiprocessing import Pool
import pymupdf
pymupdf.TOOLS.mupdf_display_errors(False)
def one(j):
    rel,ps=j; o=[]
    with pymupdf.open('/Users/dc/united/'+rel) as d:
        for p in ps:
            t=d[p-1].get_text().split()
            im=d[p-1].get_pixmap(dpi=9,colorspace=pymupdf.csGRAY).samples if len(t)<25 else b''
            a=sorted(w for w in t if not re.search(r'\d',w)); b=sorted(w for w in t if not re.fullmatch(r'[(]?[A-Z]*\d[\w()./_-]*\d{3,}[\w().,/_-]*|\d{1,3}|[YHR]\d{4}\S*',w))
            h=lambda x:hashlib.md5((' '.join(x)).encode()+im).hexdigest()
            o.append((rel,p,h(a),h(b),len(t)))
    return o
if __name__=='__main__':
    DB=sys.argv[1] if len(sys.argv)>1 else '/Users/dc/plan_united/out_batch2/run.db'; OUT=sys.argv[2] if len(sys.argv)>2 else '/Users/dc/united/colab_ui/claude/near_copies.json'
    c=sqlite3.connect(f'file:{DB}?mode=ro',uri=True); L={(x['document'],x['page']) for x in json.load(open('/Users/dc/plan_united/planning/leave_out_agreed.json'))}
    g=C.defaultdict(list)
    for d,p,r in c.execute("select document,page,rel_path from pages where status='for the model'"):
        if (d,p) not in L: g[r].append(p)
    with Pool(3) as pool: R=[x for l in pool.imap_unordered(one,g.items(),8) for x in l]
    json.dump([dict(zip(('rel_path','page','words','amounts','word_count'),x)) for x in R],open(OUT,'w'))
    for i,n in((2,'same words, numbers ignored'),(3,'same words and amounts, codes and phone numbers ignored')):
        k=C.Counter(x[i] for x in R); print(n,len(R),'->',len(k),'largest',[v for _,v in k.most_common(12)])
