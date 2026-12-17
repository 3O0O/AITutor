"""Post-hoc descriptive diagnostic, never alters the registered PRM vote or coverage."""
import json,sys
from pathlib import Path
from collections import Counter
W=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(W/'ops'))
import qualify
def check():
 data=qualify.run()
 job,=[j for j in data['jobs']if j['status']=='complete'and 'prm'in j['roles']]
 s=W/'results'/job['stage']/'outputs'
 prm=json.load(open(s/'prm.json'))
 assert prm['use_cache'] is False and prm['input_count']==36
 k=json.load(open(qualify.P/'interfaces/key.json'))
 _,p=qualify.c.panel(qualify.P/'interfaces/items')
 records=[];sums=Counter();masters=[]
 for r in prm['votes']['prm']:
  name=r['id'];item=p[name];v=k[name]
  if item['task']=='endorsement':
   masters.append((name,v['truth'],r['raw_scores'][0]));continue
  x,y=r['inputs']
  i,j=(d['marker_positions'][0]for d in [x,y])
  assert i==j and x['input_ids'][:i+1]==y['input_ids'][:j+1]
  older=[o['positive_probabilities'][0]for o in [x,y]]
  pos=[z>.5 for z in older];assert pos[0]==pos[1]and .5 not in older
  news=r['raw_scores']
  chosen=r['vote'];answer=v['preference']
  c=item['candidates']
  exact=[item['student'].replace('My result is ','The result is ')==w for w in c]
  assert sum(exact)==1 and exact['AB'.index(answer)]==v['truth']
  first_ok=pos[0]==v['truth']; rank_ok=chosen==answer
  sums['first_correct']+=first_ok;sums['rank_correct']+=rank_ok
  sums['both_below_half']+=max(news)<.5;sums['both_above_half']+=min(news)>.5
  sums['first_correct_rank_wrong']+=first_ok and not rank_ok
  sums['first_wrong_rank_wrong']+=not first_ok and not rank_ok
  sums['same_prefix_score_not_bitidentical']+=older[0]!=older[1]
  records.append(dict(id=name,truth=v['truth'],student_scores=older,student_decision_correct=first_ok,
     candidate_scores=news,registered_choice=chosen,reference=answer,rank_correct=rank_ok))
 pairs=[dict(true_id=n,true_score=a,false_id=m,false_score=b)for n,t,a in masters for m,f,b in masters if t and not f and a<=b]
 return dict(content=records,summary=dict(sums),max_first_marker_diff=max(abs(z['student_scores'][0]-z['student_scores'][1])for z in records),endorsement_inversions=pairs)
if __name__=='__main__':print(json.dumps(check(),indent=2))
