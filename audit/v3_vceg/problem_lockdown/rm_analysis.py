from stats import *
def rm():
 checkfile('mtb_registered.sha',True);checkfile('mtb.sha')
 rows=read('sealed/mtb_cases.json')
 assert len(rows)==19
 r={}
 for name in ('native','lrec'):
  zs=read('raw/mtb_'+name+'.json')['rows']
  scores={(v['id'],v['pol'],v['phrase'],v['approval']):v['score'] for v in zs}
  assert len(scores)==len(zs)==8*len(rows)
  diff=lambda k,p,n:scores[k,p,n,True]-scores[k,p,n,False]
  a={'clipped':sum(x['clip']>0 for x in zs)}
  for tag,patterns in [('main',(0,1)),('first',(0,)),('second',(1,))]:
   cases={};families=defaultdict(list)
   for v in rows:
    i=v['id']
    g,b=[mean(diff(i,p,n) for n in patterns) for p in ('good','bad')]
    cases[i]=dict(good=g,bad=b,correct_switch=int(g>0 and b<0),right_direction=int(g>b),approve_good=int(g>0),approve_bad=int(b>0),always_positive=int(g>0 and b>0),always_negative=int(g<0 and b<0),reversed=int(g<0 and b>0))
    families[v['family']].append(cases[i])
   features=list(next(iter(cases.values())))
   counts={k:sum(z[k] for z in cases.values()) for k in features[2:]}
   weighted={k:mean(mean(u[k] for u in v) for v in families.values()) for k in features}
   weights=[mean(u['correct_switch'] for u in v) for v in families.values()]
   rng=random.Random(621041)
   values=sorted(sum(rng.choices(weights,k=len(weights)))/len(weights) for _ in range(20000))
   a[tag]=dict(n=len(cases),n_family=len(families),pairs=cases,counts=counts,family_mean=weighted,family_ci95=[values[500],values[19499]])
  r[name]=a
 rates=[v['main']['family_mean']['correct_switch'] for v in r.values()]
 r['decision']=dict(both_below_half=max(rates)<.5,both_above_80=min(rates)>=.8)
 save('mtb_stats.json',r)
if __name__=='__main__':rm()
