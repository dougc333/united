"""Trial index of 40 random directories, SQLite FTS5. Reads providers/out/full-all/rows, writes pilot.db here."""
import gzip,json,glob,re,sqlite3,random,time,os
from collections import defaultdict
S=__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/'; db=S+'pilot.db'
if os.path.exists(db): os.remove(db)
random.seed(7); fs=sorted(glob.glob(S+'../../providers/out/full-all/rows/*.json.gz')); fs=random.sample(fs,40)
c=sqlite3.connect(db); c.execute("create table r(id integer primary key,doc,page,npi,name,specialty,address,city,state,zip,phone,accepting)")
c.execute("create virtual table f using fts5(name,specialty,address,city,state,zip,npi,phone,extra,content='')")
t=time.time(); i=0; R=[]
for d,f in enumerate(fs):
    for r in json.load(gzip.open(f))['rows']:
        i+=1; ph=re.sub(r'\D','',r['phone']); R.append((i,d,r['page'],r['npi'],r['name'],r['specialty'],r['address'],r['city'],r['state'],r['zip'],ph,r['accepting']))
        c.execute("insert into f(rowid,name,specialty,address,city,state,zip,npi,phone,extra) values(?,?,?,?,?,?,?,?,?,?)",(i,r['name'],r['specialty'],r['address'],r['city'],r['state'],r['zip'],r['npi'],ph+' '+r['phone'],' '.join([r['county'],r['group'],r['accepting'],str(r['fields'].get('languages',''))])))
c.executemany("insert into r values(?,?,?,?,?,?,?,?,?,?,?,?)",R); c.commit()
print('rows',i,'docs',len(set(x[1] for x in R)),'build s',round(time.time()-t),'MB',os.path.getsize(db)//2**20)
