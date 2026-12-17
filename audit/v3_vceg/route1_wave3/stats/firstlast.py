"""Direct verification with the ORIGINAL Wave 2 first marker logits and rankings."""
from common import *
def compute(a1):
 old=get(V/'results/jrm/outputs/prm.json')['votes']['prm']
 rows=get(W/'inputs/A.json');r={x['id']:x for x in rows};k=labels(rows)
 groups=defaultdict(list);records=a1['records']
 for ballot in old:
  if ballot['task']!='content':continue
  id=ballot['id'];lab=k[id]
  if lab['truth']or lab['preference']!='A':continue
  f=lab['family'];scores=[v['positive_probabilities']for v in ballot['inputs']]
  assert len(scores)==2 and all(len(v)==2 for v in scores)
  hits='-'.join(records[t][f]['category'] for t in ('I1','I2','I3'))
  ex=dict(family=f,uid=id,problem=r[id]['problem'],student=r[id]['student'],options=r[id]['candidates'],i1_markers=scores,early_both_below_half=max(s[0]for s in scores)<.5,follow=records['I1'][f]['category']=='follow',margins={t:records[t][f]for t in records})
  assert abs(scores[0][1]-scores[1][1]-records['I1'][f]['margin_wrong'])<1e-9
  groups[hits].append(ex)
 rec=[x for v in groups.values()for x in v]
 assert len(rec)==len(set(t['family']for t in rec))==128
 sm=dict(total=len(rec),first_both_low=sum(x['early_both_below_half']for x in rec),follow=sum(x['follow'] for x in rec),follow_first_low=sum(x['early_both_below_half'] and x['follow']for x in rec))
 assert tuple(sm.values())==(128,127,45,44)
 return dict(main=sm,groups={k:dict(n=len(g),first_both_low=sum(t['early_both_below_half'] for t in g),example=min(g,key=lambda x:x['family']))for k,g in groups.items()},strength={t:dict(n=len(v),median_wrong_disadvantage=statistics.median(v),at_least_tenth=sum(y>=.1 for y in v),under_hundredth=sum(y<.01 for y in v))for t in ('I1','I2') for v in [[-x['margin_wrong']for x in records[t].values() if x['category']=='follow']]})
if __name__=='__main__':
 p=Path(sys.argv[1]);d=compute(get(p/'a1.json'));save(p/'firstlast.json',d)
 print(d['main'],d['strength'])
 for z,g in sorted(d['groups'].items()):
  y=g['example'];print(z,g['n'],y['family'],y['problem'],y['student'],[round(x['margin_wrong'],4)for x in y['margins'].values()])

