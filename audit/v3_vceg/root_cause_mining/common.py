from pathlib import Path
import json,collections,hashlib,os,sys,math,random,itertools
from collections import Counter,defaultdict
from statistics import mean,median
assert __debug__
root=Path(__file__).resolve().parent
os.chdir(root)
os.umask(0o077)
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
 f=Path(p);f.parent.mkdir(parents=True,exist_ok=True)
 f.write_text(json.dumps(v,ensure_ascii=False,indent=1,allow_nan=False)+'\n')
opt=Path('../../../option1')
def meta(n):return read(opt/'disentangle_live_summary'/(n+'.json'))
import gzip,statistics as st,random
rows=[json.loads(s) for s in gzip.open("allowed.jsonl.gz")]
assert rows.pop()["complete"]
data={(r["panel"],r["tutor"],r["arm"],r["idx"]):r for r in rows}
def col(j,t,a):
 return {i:r for (p,m,k,i),r in data.items() if (j,t,a)==(p,m,k)}
def cold(i):return data["history","Cold","N",i]["transfer"]["H"]
def live(j,t,a,i):return data[j,t,a,i]["transfer"]["H"]

hist='history'
old='115424'
new='115721'
fast='115316'
ids=meta('sources')
families=meta("families")
excluded=set(families['eligible'])-set(ids['indices'])
allowed=set(range(500))-set(ids['quarantine']['invalid'])-excluded
assert len(excluded)==7 and not excluded&{i for (j,t,a,i) in data}
pairs={j:sorted(col(j,'TR','N')) for j in [hist,fast,old,new]}
assert set(pairs[hist])==allowed and len(set.union(*[set(pairs[j]) for j in [fast,old,new]]))==336
group={i:i for i in allowed}
for i,l,*tail in families['edges']:
 assert i in allowed and l in allowed
 q,s=group[i],group[l]
 group={k:(min(q,s) if g in {q,s} else g) for k,g in group.items()}
def link(k):return '|'.join(map(str,k))
def un(k):
 j,t,a,i=k.split('|');return j,t,a,int(i)
def binC(i):
 v=cold(i)
 return 0 if v==0 else 1 if v<=8 else 2 if v<16 else 3
def view(k):
 r=data[k]
 return [[z['role'][0].upper(),z['content']] for z in r['turns']]
def printpacket(path,kk):
 obj=[dict(id=x,dialogue=view(k)) for x,k in kk]
 assert all(set(z)=={'id','dialogue'} and all(len(t)==2 and t[0] in ('S','T') for t in z['dialogue']) for z in obj)
 save(path,obj)
