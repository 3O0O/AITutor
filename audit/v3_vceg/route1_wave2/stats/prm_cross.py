"""Post hoc paired check of already measured PRM marker orderings. No new votes."""
from pathlib import Path
from collections import defaultdict,Counter
import json,sys
import matrix as m
sys.path.insert(0,str(m.W1/'stats'))
import formal_stats as f
meta,items,original,votes=m.collect(f,False)
assert meta['complete']
from truth_key import labels
key=labels(items)
z=defaultdict(dict)
for x,y in zip(items,votes['prm']):
 k=key[x['id']]; name=k['family']
 if x['task']=='endorsement':
  score=y['raw_scores'][0]
  assert z[name].setdefault(k['truth'],score)==score
details=json.loads(Path(sys.argv[1]).read_bytes())['prm']['records']
assert set(z)=={r['family']for r in details}and len(z)==128
tab=Counter()
for r in details:
 b=z[r['family']]
 assert b[True]!=b[False]
 a='truth_higher' if b[True]>b[False]else'wrong_higher'
 c='follows' if r['echo']else'correct'if r['wrong']['vote']==r['right']['vote']=='A'else'other'
 tab[a+'_'+c]+=1
print(json.dumps(tab,sort_keys=True,indent=2))
