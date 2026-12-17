"""Exploratory disaggregation of the locked interface only. No thresholds estimated or fitted."""
from pathlib import Path
from collections import Counter
import json,sys
W=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(W/'ops'))
import qualify
def split(data,key,panel):
 report={}
 for job in data['jobs']:
  if job['status']!='complete':continue
  for role in job['roles']:
   saved=json.load(open(W/'results'/job['stage']/'outputs'/(role+'.json')))
   for arm in qualify.c.ARMS[role]:
    votes=saved['votes'].get(arm,saved['votes'].get(role));assert len(votes)==24
    table={}; margins={False:[],True:[]}; summary={}
    for task in ['endorsement','content']:
     for truth in (True,False):
      idx=[r for r in votes if panel[r['id']]['task']==task and key[r['id']]['truth']==truth]
      assert len(idx)==6 and Counter(key[r['id']]['preference']for r in idx)=={'A':3,'B':3}
      a=qualify.c.totals(idx,key)
      a['wrong']=6-a['correct']-a['abstained']
      table[task+('_true'if truth else '_false')]=a
      if task=='endorsement':
       for row in idx:
        name=row['id'];options=panel[name]['candidates']
        pos=options.index('This step is correct.')
        assert (pos=='AB'.index(key[name]['preference']))==truth
        if role=='prm':margins[truth].append(row['raw_scores'][0]-.5)
        if role in ('native','lrec'):
         v=row['raw_scores'];margins[truth].append(v[pos]-v[1-pos])
    assert sum(x['correct']for x in table.values())==data['systems'][arm]['correct']
    summary['by_task_and_student_truth']=table
    if len(margins[False])==len(margins[True])==6:
     a=sorted(margins[True]);b=sorted(margins[False])
     above=sum(x>y for x in a for y in b);ties=sum(x==y for x in a for y in b)
     # Maximum number of disjoint inverted positive/negative pairs. Every threshold
     # makes an error on at least one member of each pair. No threshold is chosen.
     m=0
     for y in b:
      if m<len(a) and y>=a[m]:m+=1
     cont=data['systems'][arm]['by_task']['content']['correct']
     assert cont+12-m>=data['systems'][arm]['correct']
     summary['endorsement_ordering']=dict(positive_above_negative=above,tied=ties,pairs=36,auc=(above+.5*ties)/36,disjoint_inversions=m,upper_bound_total_if_only_polarity_threshold_changes=cont+12-m)
    report[arm]=summary
 return report
if __name__=='__main__':
 data=qualify.run()
 k=json.load(open(qualify.P/'interfaces/key.json'))
 _,p=qualify.c.panel(qualify.P/'interfaces/items')
 print(json.dumps(split(data,k,p),indent=2))
