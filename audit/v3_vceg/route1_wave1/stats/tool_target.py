"""After-the-fact comparison of exact tool values with target numbers. Does not grade explanations."""
from fractions import Fraction
from collections import Counter
import json
from formal_stats import W,seal,get
def check():
 items,d=seal()
 k=get(W.parent/'route1_preflight/truth_frozen/keys.json')
 out={};ct=Counter();per={}
 votes={r['id']:r for r in d['votes']['J4']}
 for family,t in k.items():
  refs=list(t['scenarios'])
  all_tools=[{z:y for z,y in votes[x]['tool'].items()if z!='id'}for x in refs]
  assert len(all_tools)==8 and all(v==all_tools[0]for v in all_tools)
  u=all_tools[0]
  ct[u['status']]+=1
  if not u['covered']:continue
  same=Fraction(t['correct'])==Fraction(u['value'])
  ct['matches_final_target']+=same
  if not same:
   per[family]=dict(expression=u['expression'],value=u['value'],target=t['correct'],correct_votes={})
   for role in ['J1','J4']:
    v=[r for r in d['votes'][role]if r['id']in t['scenarios']]
    per[family]['correct_votes'][role]=sum(r['vote']==t['scenarios'][r['id']]['answer']for r in v)
 assert ct['exact']==d['tool_coverage']['covered']
 return dict(families=len(k),status=ct,different_target=per)
if __name__=='__main__':print(json.dumps(check(),indent=2))
