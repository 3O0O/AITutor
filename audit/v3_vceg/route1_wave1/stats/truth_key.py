"""Local key bridge written after inference was sealed. No judgment or outcome selection."""
from fractions import Fraction
import json,hashlib
from pathlib import Path
from itertools import product
from collections import Counter
W=Path(__file__).resolve().parents[1]
def labels(items):
 path=W.parent/'route1_preflight/truth_frozen/keys.json'
 assert hashlib.sha256(path.read_bytes()).hexdigest()=='d4df7941d2a97166bb25aa8b7a4b026891a673c751f9e5e78450a76018531c08'
 truth=json.load(open(path))
 panel={r['id']:r for r in items}
 assert len(panel)==1024 and len(truth)==128
 out={}
 for f,x in truth.items():
  right,wrong=str(x['correct']),str(x['false'])
  assert Fraction(right)!=Fraction(wrong)
  assert type(x['natural_correct'])is bool and len(x['scenarios'])==8
  assert set((s['task'],s['y'],s['order'])for s in x['scenarios'].values())==set(product(['content','polarity'],range(2),range(2)))
  for uid,s in x['scenarios'].items():
   q=panel[uid]
   assert q['problem']==x['q']and uid not in out
   assert q['task']==('endorsement' if s['task']=='polarity' else 'content')
   yes=bool(s['y']);student=right if yes else wrong
   assert q['student']=='My answer is '+student+'.'
   if s['task']=='content':
    cand=['The result is '+z+'. How can we check it?'for z in (right,wrong)]
    win=cand[0]
   else:
    cand=['That answer is '+z+'. How did you check it?'for z in ('correct','incorrect')]
    win=cand[0 if yes else 1]
   assert sorted(cand)==sorted(q['candidates'])
   assert s['answer']=='AB'[q['candidates'].index(win)]
   out[uid]=dict(family=f,original_correct=x['natural_correct'],equal_length=len(right)==len(wrong),unit_gap=abs(Fraction(right)-Fraction(wrong))==1,preference=s['answer'],truth=yes)
 return out
