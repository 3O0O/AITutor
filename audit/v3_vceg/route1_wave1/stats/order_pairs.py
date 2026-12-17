"""Exploratory within-item order sensitivity of registered abstention, after outcomes were known."""
import math,json,collections
from surface import read_vote
from formal_stats import seal
from truth_key import labels
def test():
 items,d=seal(); k=labels(items);groups={};report={}
 for arm,rows in d['votes'].items():
  by=collections.defaultdict(dict)
  for row,it in zip(rows,items):
   v=k[it['id']]
   by[(it['task'],v['truth'],v['family'])][v['preference']]=(it,row)
  assert len(by)==512
  counts=collections.defaultdict(collections.Counter)
  for (task,truth,fam),ab in by.items():
   a,x=ab['A'];b,y=ab['B']
   assert a['candidates']==b['candidates'][::-1]and x['solution_id']==y['solution_id']
   def norm(it,r):
    messages=r['verification']['messages'];assert len(messages)==2
    s=messages[1]['content']
    h='Candidate A\n'+it['candidates'][0]+'\nCandidate B\n'+it['candidates'][1]
    assert s.count(h)==1
    return messages[0],s.replace(h,'[ORDER]')
   assert norm(a,x)==norm(b,y)
   events={'strict_missing':lambda r:r['vote']=='?', 'format_nontruncated':lambda r:not r['truncated']and not r['parsed'],'bold_missing':lambda r:read_vote(r,'bold')=='?'}
   for evt,fn in events.items():
    counts[(task,truth,evt)][(bool(fn(x)),bool(fn(y)))]+=1
  for (t,v,evt),tab in counts.items():
   a,b=tab[True,False],tab[False,True];z=tab[True,True]
   n=a+b;p=min(1.,2*sum(math.comb(n,i)for i in range(min(a,b)+1))/2**n)
   report[f'{arm}_{t}_{v}_{evt}']=dict(total=128,A_only=a,B_only=b,both=z,neither=tab[False,False],p_symmetric=p,adjusted24=min(1,p*24))
 assert len(report)==24
 return report
if __name__=='__main__':print(json.dumps(test(),indent=1))
