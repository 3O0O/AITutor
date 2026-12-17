"""Exploration, not a new selection gate. Keep three choices together, no outcome-based rerolls."""
from common import *
from bridge import PAIRS,SYSTEMS,decision,reference
def run_controls(rows,results):
 members={}
 for j in range(8):
  shard=get(L/'results/teach/in'/('b%02d'%j)/'source.json')
  assert len(shard)==8
  for key in shard:
   assert key not in members;members[key]=j
 assert sorted(members)==sorted(r['id']for r in rows)
 ranks={'blind_fixed':'CBA','transfer_fixed':'ACB'}
 def judge(src,name,pair):
  if name in ranks:return min(pair,key=ranks[name].index)
  return decision(src['pairs'][pair][name])[0]
 def est(name):
  a=Counter();examples=[]
  for r in rows:
   match=[y for y in rows if members[y['id']]==members[r['id']]]
   assert len(match)==8
   for pair in PAIRS:
    u,v=pair;x,y=r['arms'][u]['P'],r['arms'][v]['P'];base=(x+y)*.5
    winner=reference(r['arms'],'SE')[pair];h=reference(r['arms'],'P')[pair]
    for k,g in [('obs',[r]),('shuffle',match)]:
     for src in g:
      pick=judge(src,name,pair);vote=r['arms'][pick]['P'] if pick else base
      w=1/len(g)
      a[k+'_P']+=w*vote
      if winner:
       a[k+'_math']+=w*(pick==winner)
       if h:
        a[k+'_correct_both']+=w*(winner==h and pick==winner)
        a[k+'_picked_math']+=w*(pick==winner)
        a[k+'_picked_transfer']+=w*(pick==h)
        a[k+'_math_aligned']+=w*(winner==h)
        a[k+'_overlap']+=w
    a['n']+=1;a['math']+=bool(winner)
  assert a['n']==192 and a['math']==58
  for k in ['obs','shuffle']:a[k+'_P']=100*a[k+'_P']/a['n']
  a['math_over_shuffle_pp']=100*(a['obs_math']-a['shuffle_math'])/a['math']
  a['P_over_shuffle_pp']=a['obs_P']-a['shuffle_P']
  if name in SYSTEMS:
   z=results['systems'][name]
   assert a['obs_math']==z['targets']['SE']['all']['correct']
   assert abs(a['obs_P']-z['outcomes']['P']['policy']*100)<1e-10
  return a
 return {s:est(s)for s in [*ranks,*SYSTEMS]}
if __name__=='__main__':
 p=Path(sys.argv[1]);d=run_controls(get(p/'B_join.json'),get(p/'bridge.json'))
 save(p/'negative.json',d)
 for s,x in d.items():print(s,*(round(x[k],3) for k in ['obs_math','math_over_shuffle_pp','obs_P','P_over_shuffle_pp','obs_overlap','obs_picked_math','obs_picked_transfer']))

