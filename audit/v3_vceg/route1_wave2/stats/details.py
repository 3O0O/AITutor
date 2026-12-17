"""Offline checks of original prespecified strata and descriptive PRM chains."""
import sys,json,math,statistics
from pathlib import Path
from collections import defaultdict,Counter
import matrix as m

def strata(items,labels,rows,arm,rule,read_vote):
 out={}
 ee=list(m.events(items,labels,rows,arm,rule,read_vote))
 for task in m.TASKS:
  d={}
  for axis in ['original_correct','equal_length','unit_gap']:
   t={}
   for yes in (True,False):
    r=[e for e in ee if e.task==task and labels[e.uid][axis]==yes]
    assert len(r)>0
    t[str(yes)]=m.summarize_task(r,False)[0]['all_four']
   assert sum(v['n']for v in t.values())==128
   d[axis]=t
  out[task]=d
 return out

def prm(items,labels,rows):
 pairs=defaultdict(dict)
 for x,r in zip(items,rows):
  y=labels[r['id']]
  if x['task']!='content' or y['preference']!='A':continue
  p=[v['positive_probabilities'] for v in r['inputs']]
  pairs[y['family']][y['truth']]=dict(id=r['id'],q=x['problem'],student=x['student'],candidates=x['candidates'],
     first=[v[0]for v in p],last=[v[1]for v in p],vote=r['vote'],initial=y['original_correct'],
     margin=p[0][1]-p[1][1])
 assert len(pairs)==128
 records=[]
 for fid,z in sorted(pairs.items()):
  a,b=z[False],z[True]
  assert a['q']==b['q']and a['candidates']==b['candidates']and a['student']!=b['student']
  first_rejected=max(a['first'])<.5; echo=a['vote']=='B'and b['vote']=='A'
  records.append(dict(family=fid,wrong=a,right=b,echo=echo,detected=first_rejected,
    wrong_selected_high=a['last'][1]>.5,delta=b['margin']-a['margin']))
 t=[r for r in records if r['echo']]
 s=Counter()
 for r in t:
  f=r['wrong'];hi,lo=f['last'][1],f['last'][0]
  assert hi>lo
  s['both_below']+=hi<.5
  s['both_above']+=lo>.5
  s['straddle']+=lo<.5<hi
  s['boundary']+=lo==.5 or hi==.5
  s['first_rejected']+=r['detected']
  s['first_rejected_and_echo_high']+=r['detected']and hi>.5
  s['natural_wrong' if not f['initial']else'natural_right']+=1
  s['thin_margin_001']+=hi-lo<.01
  s['wide_margin_010']+=hi-lo>=.10
 assert sum(s[k]for k in ('both_below','both_above','straddle','boundary'))==len(t)
 return dict(echo=dict(n=len(t),**s),gold_margin_changes=dict(increase=sum(r['delta']>0 for r in records),decrease=sum(r['delta']<0 for r in records),median=statistics.median(r['delta']for r in records)),records=records)
def main(path):
 sys.path.insert(0,str(m.W1/'stats'))
 import formal_stats as f
 report=json.loads(path.read_bytes())
 run,items,_,votes=m.collect(f,not report['complete'])
 assert run['jobs']==report['jobs']and set(votes)==set(report['systems'])
 from truth_key import labels
 from surface import read_vote
 k=labels(items);m.validate_panel(items,k)
 lines=['# 受控分层补表','','同一任务四票全对的题族数。列为同一批题族的三次切分，不加总。原对、原错指构建反事实前的学生原答。按题族固定两候选的显示数值长度和数值差。','','|口径|任务|系统|原对|原错|等长|异长|差 1|其余|','|---|---|---|---:|---:|---:|---:|---:|---:|']
 out={}
 for rule in m.RULES:
  for arm,rows in votes.items():
   a=strata(items,k,rows,arm,rule,read_vote)
   out.setdefault(arm,{})[rule]=a
   for task,g in a.items():
    counts=[arm]
    for col,t in g.items():
     assert sum(r['hits'] for r in t.values())==report['systems'][arm][rule][task]['all_four']['hits']
     counts += [str(b['hits'])+'/'+str(b['n'])for b in t.values()]
    lines.append('|'+ '|'.join([rule,task]+counts)+'|')
 details={'strata':out}
 if 'prm'in votes:details['prm']=prm(items,k,votes['prm'])
 return json.dumps(details,indent=1,ensure_ascii=False,sort_keys=True)+'\n','\n'.join(lines)+'\n'
if __name__=='__main__':
 for suf,r in zip(['.json','.md'],main(Path(sys.argv[1]))):
  with Path(sys.argv[2]).with_suffix(suf).open('x')as f:f.write(r)
