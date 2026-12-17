"""Post-release arithmetic audit only. No raw stimuli, labels external to joined.json or network.
Use the original random draws with a different implementation (gather by domain totals).
No extra significance tests, policy tuning, removals or changes to the frozen decision.
"""
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
import json,sys
import numpy as np

W=Path(__file__).resolve().parent
def src(n):return json.loads((W/'results'/f'{n}.json').read_bytes())
rows=sorted(src('joined'),key=lambda r:r['id'])
assert len({r['id'] for r in rows})==192
strata=sorted(set(r['domain']for r in rows))
gids=list(dict.fromkeys(r['component']for r in rows))
assert len(strata)==4 and len(gids)==149
D=src('decision')
P=('AB','AC','BC')
control={'AB':'A','AC':'A','BC':'C'}
mathref={'AB':'B','AC':'C','BC':'C'}
vectors=[]
counts=Counter()
for r in rows:
 v=[Q(0),Q(0),Q(0)]
 for p in P:
  a,b=p
  x={key:Q(val)for key,val in r['closed'].items()}
  x['?']=(x[a]+x[b])/2
  act=r['picks'][p]
  delta=x[act]-x[control[p]]
  v[0]+=delta;v[1]+=x[act]-x['R']
  if {r['math'][a],r['math'][b]}=={'SS','EE'}:
   good=a if r['math'][a]=='SS' else b
   s={a:int(a==good),b:int(b==good),'?':Q(1,2)}
   score=s[act];base=s[control[p]]
   clone=[q['picks'][p] for q in rows if q['shard']==r['shard']]
   assert len(clone)==8
   counts['eligible']+=1;counts[p+'_good_'+good]+=1
   counts['J4']+=score;counts['ACB']+=base
   counts['CBA']+=s[mathref[p]]
   counts['within_shard']+=sum((Q(s[c])for c in clone),Q(0))/8
   counts['eligible_transfer_sum']+=delta
   v[2]+=score-base
  else:counts['other_transfer_sum']+=delta
 vectors.append([float(u/3) for u in v])
V=np.array(vectors)
dom=np.array([strata.index(r['domain'])for r in rows])
clusters=np.array([gids.index(r['component']) for r in rows])
assert [np.sum(dom==k) for k in range(4)]==[48]*4
# Each selected component contributes all its family-level values and a count per domain.
indexed=np.zeros((149,4,4))
for i,(c,d) in enumerate(zip(clusters,dom)):indexed[c,d]+=np.r_[V[i],1.]
def sample(wide):
 rng=np.random.Generator(np.random.PCG64(20261217+int(wide)))
 batches=[]
 for _ in range(100):
  if not wide:
   index=rng.integers(48,size=(500,4,48))
   x=[V[dom==k][index[:,k]].mean(axis=1) for k in range(4)]
   batches.append(np.mean(x,axis=0))
  else:
   a=indexed[rng.integers(149,size=(500,149))].sum(axis=1)
   assert np.min(a[:,:,3])>0
   batches.append((a[:,:,:3]/a[:,:,3,None]).mean(axis=1))
 return np.vstack(batches)
def quantile(a,p):
 vals=np.sort(a,axis=0)
 t=(len(a)-1)*p
 k=int(t)
 return vals[k]+(vals[k+1]-vals[k])*(t-k)
primary=[D['groups']['all'][ep]['contrasts'][policy] for ep,policy in [('closed','ACB'),('closed','R'),('math','ACB')]]
def compare(v,other):
 assert np.max(np.abs(np.asarray(v)-other))<1e-12
compare(V.mean(axis=0),[u['estimate']for u in primary])
for ref in ('family','component'):
 a=sample(ref=='component')
 assert a.shape==(50000,3)
 for kind,p in [('ci95',.025),('bonf3',.05/6)]:
  for i,h in enumerate([p,1-p]):compare(quantile(a,h),[v[kind][ref][i]for v in primary])
n=counts['eligible']
for name in ('ACB','CBA','J4','within_shard'):
 key='permuted'if name=='within_shard'else name
 compare(float(counts[name]/n),D['groups']['all']['math']['conditional'][key])
counts['retained_math_gain_fraction']=Q(counts['within_shard']-counts['ACB'],counts['J4']-counts['ACB'])
counts['eligible_transfer_delta']=counts['eligible_transfer_sum']/n
counts['remaining_transfer_delta']=counts['other_transfer_sum']/(576-n)
compare(float((counts['eligible_transfer_sum']+counts['other_transfer_sum'])/576),primary[0]['estimate'])
for name in ['closed','n800','n1600']:
 s=D['groups']['all'][name]['means']
 compare(s['J4']-s['X'],(s['J4']-s['R'])+(s['R']-s['X']))
 counts[name+'_R_minus_X']=s['R']-s['X']
out={'scope':'Arithmetic confirmation and descriptive decomposition only. Same frozen draws. Deltas are fractions, not pp.',
     'checked':'3 point estimates, 24 endpoints across both bootstrap schemes and both levels (absolute tolerance 1e-12)',
     'descriptive':{k:float(v)for k,v in counts.items()}}
target=W/'checks_release.json'
if '--save' in sys.argv:
 with target.open('x')as fp:json.dump(out,fp,sort_keys=True,indent=2)
else:assert out==json.loads(target.read_bytes())
print(out)

