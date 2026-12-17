"""Exploratory. Strict W2 missing votes as a risk marker for the new structured check."""
from common import *
def diagnostic():
 rows=get(W/'inputs/A.json');k=labels(rows)
 ga={}
 for a in ['J1','J2','J4']:
  q=a!='J2'
  old=get((L/'results/fqwen/outputs/qwen.json')if q else(V/'results/jmistral/outputs/mistral.json'))['votes'][a]
  new=get(W/('raw/aq/outputs/qwen.json'if q else'raw/am/outputs/mistral.json'))['runs'][a]
  assert len(old)==len(new)==len(rows)
  for b,c,r in zip(old,new,rows):
   i=b['id'];assert c['id']==r['id']==i
   for s in [a,'pooled']:
    for z in [r['task'],'combined']:
     for label in ['all','was_missing' if b['vote']=='?'else'was_delivered']:
      cluster=k[i]['family']
      e=ga.setdefault(s,{}).setdefault(z,{}).setdefault(label,{}).setdefault(cluster,[0,0,0])
      e[0]+=1;e[1]+=c['vote']!='?';e[2]+=c['vote']==k[i]['preference']
 def total(tab):
  v=list(tab.values());N,D,C=map(sum,zip(*v))
  return dict(N=N,D=D,C=C,conditional=rate(C,D),wrong=D-C,families=len(v),families_with_any_error=sum(d>c for n,d,c in v))
 out={}
 for s,t in ga.items():
  out[s]={}
  for z,u in t.items():
   group={p:total(e)for p,e in u.items()};out[s][z]=group
   for p in ['N','D','C']:assert group['was_missing'][p]+group['was_delivered'][p]==group['all'][p]
   # Joint family resample, denominator weighted, complete cluster move.
   data=[(*u['was_missing'].get(f,[0,0,0])[1:],*u['was_delivered'].get(f,[0,0,0])[1:])for f in sorted(u['all'])]
   assert len(data)==128
   rng=random.Random(17032026);dist=[]
   for _ in range(20000):
    d,c,h,j=map(sum,zip(*rng.choices(data,k=len(data))))
    if d*h:dist.append(100*(c/d-j/h))
   dist.sort()
   group['conditional_delta_pp']=100*(group['was_missing']['conditional']-group['was_delivered']['conditional'])
   group['ref_ci']=[dist[len(dist)//40],dist[-1-len(dist)//40]]
 return out
if __name__=='__main__':
 d=diagnostic();save(sys.argv[1],d);print(d['pooled']['combined'])
