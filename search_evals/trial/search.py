"""Trial searches. python3 search.py npi|npistop|name|typo|f2-10|f11-50|f51-9999, after build.py."""
import sqlite3,re,random,time,sys
from collections import defaultdict
S=__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/'; c=sqlite3.connect(f'file:{S}pilot.db?mode=ro',uri=True); random.seed(7)
job=sys.argv[1]
R=c.execute("select * from r order by id").fetchall(); by=defaultdict(list); fil=defaultdict(set)
for x in R:
    if x[3]: by[x[3]].append(x)
    if x[3] and x[5] and x[7]: fil[(x[5],x[7],x[8])].add(x[3])
STOP=set('who is provider with npi phone number of in the'.split())
T=[]
def s(text,k,stop=True):
    w=[t for t in dict.fromkeys(re.findall(r'\w+',text.lower())) if not(stop and t in STOP)]
    a=time.time(); ids=[r[0] for r in c.execute("select rowid from f where f match ? order by rank limit ?",(' OR '.join(f'"{t}"' for t in w),k))]; T.append(time.time()-a); return [R[j-1] for j in ids]
def out(n,v): print(f"{n}: {v}  mean ms {1000*sum(T)/len(T):.0f} n={len(T)}"); T.clear()
npis=sorted(by); sm=random.sample(npis,100); pick=[random.choice(by[n]) for n in sm]
def typo(w):
    L=re.split(r'[ ,]',w)[0]
    if len(L)<4: return w
    p=random.randrange(1,len(L)-2) if len(L)>4 else 1; return w.replace(L,L[:p]+L[p+1]+L[p]+L[p+2:],1)
if job=='stats': print('rows',len(R),'docs',len({x[1] for x in R}),'npis',len(by))
if job=='npi':
    out('npi hit@10',sum(any(y[3]==n for y in s('who is provider with NPI '+n,10)) for n in sm))
    fk=[f'{random.randrange(10**9,2*10**9)}' for _ in range(100)]; out('fake npi returns something',sum(bool(s('who is provider with NPI '+n,10)) for n in fk if n not in by))
if job=='npistop': out('fake npi, filler words kept, returns something',sum(bool(s('who is provider with NPI '+f'{random.randrange(10**9,2*10**9)}',10,False)) for n in range(25)))
if job=='name':
    g=[s(f'phone number of {x[4]} in {x[7]}',10) for x in pick]; out('name+city hit@10',sum(any(y[3]==x[3] for y in r) for x,r in zip(pick,g)))
    print('name+city hit@1',sum(r[0][3]==x[3] for x,r in zip(pick,g)),'mean distinct npis in top 10',sum(len({y[3] for y in r}) for r in g)/len(g))
if job=='typo': out('misspelled name+city hit@10',sum(any(y[3]==x[3] for y in s(f'phone number of {typo(x[4])} in {x[7]}',10)) for x in pick))
if job.startswith('f'):
    lo,hi=map(int,job[1:].split('-')); ks=sorted(k for k,v in fil.items() if lo<=len(v)<=hi); ks=random.sample(ks,min(40,len(ks)))
    res={10:[],50:[]}; pr=[]
    for k in ks:
        got=s(f'{k[0]} in {k[1]}, {k[2]}',50)
        for K in res: res[K].append(len({y[3] for y in got[:K]}&fil[k])/len(fil[k]))
        pr.append(sum(y[3] in fil[k] for y in got[:10])/max(1,len(got[:10])))
    out(f'filter {lo}-{hi} answers: recall@10 {sum(res[10])/len(ks):.2f} recall@50 {sum(res[50])/len(ks):.2f} precision@10',f'{sum(pr)/len(ks):.2f}')
