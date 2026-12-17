"""The only unblinding path. Operates exclusively after signed receipts. No SSH."""
from pathlib import Path
import sys
Q=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Q/'ops'))
from receipt import *
from scoring import mark
from fractions import Fraction
import mmap
from decision192 import analyze
def keys():
 # Mixed numeric manifest, no question text. Validate opaque container hash;
 # select only UID header and beta numeric answer records. No decoding of other answers.
 lock('protocol/ready.sha256')
 out={}
 for b in allblocks():
  root=W.parent/'route1_preflight/frozen/confirmation'/b
  p=root/'keys.json'
  with p.open('rb') as fd,mmap.mmap(fd.fileno(),0,access=mmap.ACCESS_READ) as mm:
   assert hashlib.sha256(mm).hexdigest()==data(root/'checkpoint.json')['keys']
   rows=re.findall(br'(?m)^ "([0-9a-f]{14})": \{$|^  "beta": "(-?\d+(?:/\d+)?)",?$',mm)
   allowed=sorted(data(W/'inputs/beta'/b/'beta.json'));assert len(rows)==16
   for i,k in enumerate(allowed):
    assert rows[2*i]==(k.encode(),b'')and rows[2*i+1][0]==b''
    v=rows[2*i+1][1].decode('ascii');assert str(Fraction(v))==v
    assert k not in out
    out[k]=v
 assert len(out)==192
 return out
def grades():
 roster=data(S/'design.json')
 out={k:{a:[]for a in 'ABC'}for k in roster};students={k:[]for k in roster}
 for i in (1,2):
  for b in allblocks():
   key=data(W/'protocol'/('r%d_%s.json'%(i,b)))
   for l in gradefile(i,b).read_text().splitlines():
    x=l.split('\t');k,*arms=key[x[0]]
    students[k].append(x[1])
    for a,j in zip(arms,[3,6,9]):out[k][a].append([x[j],x[j+1]])
 def agree(arr,labels):
  table={s:{t:0 for t in labels}for s in labels}
  for a,c in arr:table[a][c]+=1
  n=len(arr);yes=sum(table[t][t]for t in labels)
  joint=sum(sum(table[t].values())*sum(y[t]for y in table.values())for t in labels)
  return dict(matrix=table,agree=yes,n=n,agreement=yes/n if n else None,kappa=(yes*n-joint)/(n*n-joint) if n*n!=joint else None)
 mathcode={k:{a:''.join(i[0] for i in s)for a,s in r.items()}for k,r in out.items()}
 r={k:{a:''.join(i[1]for i in s)for a,s in v.items()}for k,v in out.items()}
 q=dict(student=agree(students.values(),'ECIU'),math=agree([v[a]for v in mathcode.values()for a in 'ABC'],'SNEU'),
        by_arm={a:agree([v[a]for v in mathcode.values()],'SNEU')for a in 'ABC'},
        repair=agree([v[a]for k,v in r.items()if students[k]==['E','E']for a in 'ABC'],'DWMFU'),
        repair_by_arm={a:Counter(v[a]for k,v in r.items()if students[k]==['E','E'])for a in 'ABC'})
 return mathcode,q,students,r
def votes():
 m={};qual=Counter()
 for i in range(3):
  p=W/'raw'/('j%d'%i)
  key=data(W/'protocol'/('j%d_key.json'%i))
  v=data(p/'outputs/qwen.json')
  qual['solves']+=len(v['solutions']);qual['tools']+=sum(x['covered']for x in v['tools'].values());qual['solve_capped']+=sum(x['truncated']for x in v['solutions'])
  for x in v['runs']['J4']:
   uid=x['id'];k,a,b=key[uid];assert (k,a,b)not in m
   m[k,a,b]=dict(A=a,B=b).get(x['vote'],'?')
   qual['solve_missing']+=x['solve_cap'];qual['draft_capped']+=x['draft_cap'];qual['abstain']+=x['vote']=='?'and not x['solve_cap']
 assert len(m)==1152 and qual['solves']==192
 result={};kind={}
 for k in data(S/'design.json'):
  result[k]={};kind[k]={}
  for p in ('AB','AC','BC'):
   a,b=p;f,g=m[k,a,b],m[k,b,a]
   result[k][p]=f if f==g else '?'
   kind[k][p]='two_missing'if f==g=='?'else 'one_missing'if '?'in (f,g)else 'valid'if f==g else'first'if f==a else'second'
 return result,kind,qual
def joined(truth,p):
 scored=[];hist={}
 for b in allblocks():
  where='e'+str(next(j for j in range(4)if b in blocks[j]))
  for x in data(W/'raw'/where/'outputs'/(b+'.json')):
   row={'key':x['key']}
   for mode in ('closed','n800','n1600'):row[mode]=mark(x[mode],truth[x['key'][0]])
   scored.append(row)
 assert len(scored)==23040
 dump(p/'positions.json',scored)
 raw=gate.rates(scored,sorted(truth))
 for u in ('closed','n800','n1600'):
  groups={v:{a:{t:0 for t in 'HMW'}for a in 'ABCRXS'}for v in ('one','two','all')}
  for x in scored:
   k,a,t,j,g,_=x['key'];z=x[u]
   if a=='N0':
    for v in groups:groups[v][g][z]+=1
   else:
    groups['all'][a][z]+=1
    if gate.first(k,a)==t:groups['one'][a][z]+=1
    if gate.first(k,a)!=t or j in gate.subset(k):groups['two'][a][z]+=1
  for v,cells in groups.items():
   for a,t in cells.items():
    n=sum(t.values());assert n==192*(8 if a=='S'else 24 if v=='all'and a!='X'else 16)
    if a in 'ABCR'and v!='all':assert t['H']==16*sum(x[u][a][int(v=='two')] for x in raw.values())
  hist[u]=groups
 rows=[];roster=data(S/'design.json')
 mathcode,q,students,repair=grades()
 picks,kinds,j4=votes()
 for k in sorted(truth):
  r=dict(id=k,math=mathcode[k],picks=picks[k],**roster[k])
  for u,x in raw[k].items():r[u]={**{a:float(x[a][1])for a in 'ABCR'},'X':float(x['x'])}
  rows.append(r)
 dump(p/'joined.json',rows);dump(p/'HMW.json',hist)
 dump(p/'process.json',dict(students=students,repair=repair,decisions=kinds))
 run={}
 for scope in ('all','AB','AC','BC'):
  counts=Counter();yes=Counter()
  for r in rows:
   for a in (('AB','AC','BC')if scope=='all'else [scope]):
    label=kinds[r['id']][a];counts[label]+=1
    code=r['math'];z,w=a
    if {code[z],code[w]}=={'SS','EE'}:
     yes[label]+=1
     if label=='valid':
      yes['correct'if code[r['picks'][a]]=='SS'else'wrong']+=1
  run[scope]=dict(all=counts,SE=yes)
 dump(p/'review.json',dict(raters=q,judge=j4,pairs=run))
 return rows
def unblind(p):
 lock('protocol/ready.sha256')
 assert ledger()==data('logs/ledger.json')
 truth=keys();dump(p/'beta_truth.json',truth)
 rows=joined(truth,p);r=analyze(rows);dump(p/'decision.json',r)
 print('Full roster committed',r['families'],r['decision']['verdict'])
if __name__=='__main__':
 assert sys.flags.optimize==0 and not (W/'results/decision.json').exists()
 unblind(W/'results')
