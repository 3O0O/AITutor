"""Secondary, after release only. Equal weight over six orders, no rescoring."""
from pathlib import Path
from fractions import Fraction as F
import itertools,json,sys
from collections import Counter,defaultdict
W=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_bytes())
def join(decision):
 assert load(W/'logs/full_release.json')['passed']
 sys.path.insert(0,str(W.parent/'route1_preflight/experiment'))
 import gate
 rec=load(decision);q=rec['result'];x=rec['rows']
 keys=load(W/'inventory/roster64.json')
 assert len(keys)==64 and len(x)==7680
 groups=[set(load(W.parent/'route1_wave1/results/teach/in'/('b%02d'%i)/'source.json')) for i in range(8)]
 assert sorted(k for b in groups for k in b)==keys and all(len(b)==8 for b in groups)
 base=gate.rates(x,keys)
 def score(key,arm,bits):
  m,r,d=bits
  a=base[key][['n800','closed'][m]]
  return a[arm][r]-a['R'][r]if d else gate.gain(a['x'],a[arm][r])
 def tab(sub,bits):
  return {a:sum(score(k,a,bits) for k in keys if k not in sub)/(64-len(sub)) for a in 'ABC'}
 def top(d):return '='.join(k for k,v in d.items() if v==max(d.values()))
 L=(0,0,0);P=(1,1,1)
 cells={b:tab(set(),b)for b in itertools.product(range(2),repeat=3)}
 for (m,r,d),v in cells.items():
  path='/'.join([['n800','closed'][m],str(r),['G4','D'][d]])
  assert all(F(q['table'][path][a])==v[a]for a in v)
 out={'pairs':{},'influence':{},'closed_2x8':{},'closure_transitions':{}}
 fmt=lambda x:float(x*100)
 for method,bits in [('L',L),('P',P)]:
  out['influence'][method]={}
  for kind,subsets in [('one_family',[{k}for k in keys]),('one_block',groups)]:
   d=[tab(u,bits)for u in subsets]
   w=Counter(top(v) for v in d)
   out['influence'][method][kind]=dict(champions=w,margins={a+b:list(map(fmt,[min(t),max(t)]))for a,b in itertools.combinations('ABC',2) for t in [[v[a]-v[b]for v in d]]})
 for a,b in itertools.combinations('ABC',2):
  change=[F(0)]*3
  gap=lambda z:cells[tuple(z)][a]-cells[tuple(z)][b]
  for order in itertools.permutations(range(3)):
   p=list(L)
   for step in order:
    before=gap(p);p[step]=1;change[step]+=(gap(p)-before)/6
  assert sum(change)==gap(P)-gap(L)
  by=defaultdict(list)
  for k,z in base.items():
   t=z['n800'];u=t['x'];left,right=t[a][0],t[b][0]
   d=left-right; j=gate.gain(u,left)-gate.gain(u,right)-d
   assert j==(0 if u==1 else u/(1-u)*(max(left-u,0)-max(right-u,0)))
   by['0-7'if u<F(1,2)else '8-14'if u<F(15,16)else '15'if u==F(15,16)else'16'].append((d,j))
  vals={k:dict(n=len(rows),D=fmt(sum(y[0]for y in rows)/64),bonus=fmt(sum(y[1]for y in rows)/64))for k,rows in by.items()}
  assert abs(sum(s['D']+s['bonus']for s in vals.values())-fmt(gap(L)))<1e-8
  out['pairs'][a+b]=dict(L=fmt(gap(L)),P=fmt(gap(P)),changes=dict(zip(['closing','rooms','scoring'],map(fmt,change))),bins=vals)
 c=q['counts']['closed']['2x8']
 for a in 'ABCR':
  for b in ('XR'if a!='R'else'X'):
   t={h:c[a][h]-c[b][h]for h in 'HMW'}
   assert sum(t.values())==0
   out['closed_2x8'][a+b]=t
 v=defaultdict(Counter)
 for r in x:
  k,a,t,j,g,_=r['key']
  if g=='S' or (g=='Y'and t==gate.first(k,a)and j not in gate.subset(k)):continue
  v['X' if g=='X'else a][r['n800']+r['closed']]+=1
 for a,cnt in v.items():
  assert sum(cnt.values())==1024
  for idx,mode in enumerate(['n800','closed']):
   for h in 'HMW':assert sum(n for k,n in cnt.items()if k[idx]==h)==q['counts'][mode]['2x8'][a][h]
  out['closure_transitions'][a]={k:cnt[k] for k in (i+j for i in 'HMW'for j in 'HMW')}
 return out
if __name__=='__main__':
 print(json.dumps(join(Path(sys.argv[1])),ensure_ascii=False,indent=2,sort_keys=True))
