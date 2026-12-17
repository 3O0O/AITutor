"""Exploratory diagnostic only. Never issue new votes or pick a deployed threshold."""
import json,sys,math
from pathlib import Path
from collections import defaultdict,Counter
import matrix as m
def ceiling(pairs):
 # A correct response must strictly outrank an incorrect response. A threshold t
 # accepts (positive score > t) and rejects (negative < t); equalities abstain.
 # Count coverage for each open gap; record the envelope, never the argmax.
 starts=Counter();ends=Counter()
 plus=sum(lo<hi for lo,hi in pairs);ties=sum(lo==hi for lo,hi in pairs)
 for lo,hi in pairs:
  assert math.isfinite(lo)and math.isfinite(hi)
  if lo<hi:starts[lo]+=1;ends[hi]+=1
 best=cur=0
 for k in sorted(set(starts)|set(ends)):
  cur+=starts[k]-ends[k]
  best=max(best,cur)
 assert cur==0 and best<=plus
 return dict(N=len(pairs),correct_higher=plus,equal=ties,wrong_higher=len(pairs)-plus-ties,
             best_any_fixed_threshold=best)
def main(source):
 sys.path.insert(0,str(m.W1/'stats'))
 import formal_stats as f
 primary=json.loads(source.read_bytes())
 meta,items,old,votes=m.collect(f,not primary['complete'])
 assert meta['jobs']==primary['jobs']and set(votes)==set(primary['systems'])
 from truth_key import labels
 key=labels(items);m.validate_panel(items,key)
 out={}
 for arm,rows in votes.items():
  data=primary['systems'][arm]['strict']
  if arm in m.LLMS:
   raw=old if arm in ('J1','J4')else json.loads((m.ROOT/'results'/('jllama' if arm=='Llama'else'jmistral')/'outputs'/('llama.json'if arm=='Llama'else'mistral.json')).read_bytes())
   trunc={k['id']for k in raw['solutions']if k['truncated']}
   c=Counter()
   for i,r in zip(items,rows):
    a=r['solution_id']in trunc
    b=r['verification']['truncated']
    assert r['truncated']==(a or b)
    c['solve_only'if a and not b else 'vote_only'if b and not a else 'both'if a and b else 'neither']+=1
   assert c['neither']+data['overall']['truncated']==1024
   assert 8*len(trunc)==c['both']+c['solve_only']
   out[arm]=dict(truncated_solutions=len(trunc),by_position=dict(c))
   continue
  margins=defaultdict(lambda:defaultdict(list))
  for i,r in zip(items,rows):
   if i['task']!='endorsement':continue
   lab=key[i['id']]
   s=r['raw_scores']
   if arm=='prm':margin=s[0]-.5
   else:
    pos=i['candidates'].index(m.POSITIVE);margin=s[pos]-s[1-pos]
   margins[lab['family']][lab['truth']].append(margin)
  assert len(margins)==128
  # Lower and upper endpoints ensure success under BOTH orders.
  pairs=[(max(v[False]),min(v[True])) for v in margins.values()]
  perf=ceiling(pairs)
  perf.update(default=sum(a<0<b for a,b in pairs),order_drift=sum(any(len(set(g))>1 for g in v.values())for v in margins.values()))
  assert perf['default']==data['endorsement']['all_four']['hits']
  out[arm]=perf
 return out
if __name__=='__main__':
 data=main(Path(sys.argv[1]))
 with Path(sys.argv[2]).open('x')as f:json.dump(data,f,ensure_ascii=False,sort_keys=True,indent=2)
