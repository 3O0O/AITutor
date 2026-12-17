"""Secondary family analysis. Contains no voting, generation or threshold tuning."""
from collections import Counter,defaultdict
from pathlib import Path
import sys,json,math
import matrix as m
def pair(items,key,raw,arm,rule,read_vote,task):
 x=defaultdict(list)
 for e in m.events(items,key,raw,arm,rule,read_vote):
  if e.task==task:x[e.family].append(e)
 assert len(x)==128
 ids=set();ct=Counter()
 for fam,ev in x.items():
  assert len(ev)==4 and {(e.truth,e.gold)for e in ev}=={(a,b)for a in [True,False]for b in 'AB'}
  missing=any(e.vote=='?' for e in ev)
  wrong=any(not e.correct and e.vote!='?' for e in ev)
  ct['error'if wrong else 'missing_only'if missing else 'pass']+=1
  ct['possible_follow']+=all(e.vote=='?'or e.agree for e in ev)
  ct['has_wrong_and_missing']+=wrong and missing
  if all(e.correct for e in ev):ids.add(fam)
  if missing:ct['missing']+=1;continue
  st=[{e.agree for e in ev if e.truth==t}for t in [False,True]]
  if not all(len(t)==1 for t in st):ct['unstable']+=1;continue
  false,true=(next(iter(t))for t in st)
  ct[{(True,False):'always_false',(False,True):'always_true',(True,True):'follow',(False,False):'oppose'}[false,true]]+=1
 keys=['always_true','always_false','follow','oppose','unstable','missing']
 assert ct['pass']==ct['always_true']==len(ids)
 assert ct['pass']+ct['error']+ct['missing_only']==sum(ct[k]for k in keys)==128
 assert ct['follow']<=ct['possible_follow']
 return {**{k:ct[k]for k in keys+['pass','error','missing_only','possible_follow','has_wrong_and_missing']},
  'correct_bounds':[len(ids),128-ct['error']],'follow_bounds':[ct['follow'],ct['possible_follow']]},ids
def contrast(a,b):
 i,j=len(a-b),len(b-a);n=i+j
 return dict(left_only=i,right_only=j,both=len(a&b),neither=128-len(a|b),exact_p=min(1,2*sum(math.comb(n,v)for v in range(min(i,j)+1))/2**n))
def calc(path):
 sys.path.insert(0,str(m.W1/'stats'))
 import formal_stats as f
 data=json.loads(path.read_text())
 d,items,base,votes=m.collect(f,not data['complete'])
 assert d['jobs']==data['jobs'] and set(data['systems'])==set(votes)
 from truth_key import labels
 from surface import read_vote
 key=labels(items);m.validate_panel(items,key)
 out={};md=['# 补充诊断 · 单位为题族（各 128）','',
 '恒真、恒假指两种学生断言下始终判对、始终判错。随答在肯否题指一律认可，在内容题指一律复述。反答相反。顺序不稳指四票均有但正反顺序至少一对不一致，有缺优先。前六类互斥。实错族含至少一票确定错误。上下界把缺票全按错误、全部按正确计算，随答上界允许未交付票任意补为同意学生。','',
 '|口径|模型|任务|恒真|恒假|随答|反答|顺序不稳|有缺|实错族|仅缺族|全对界|随答界|','|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 extra=[]
 for rule in m.RULES:
  out[rule]={}
  for task in ['endorsement','content']:
   report=out[rule][task]={};hits={}
   for arm in m.SYSTEMS:
    if arm not in votes:continue
    c,hits[arm]=pair(items,key,votes[arm],arm,rule,read_vote,task);report[arm]=c
    assert c['pass']==data['systems'][arm][rule][task]['all_four']['hits']
    md.append('|'+('|'.join(str(v)for v in [rule,arm,task,*[c[k]for k in ['always_true','always_false','follow','oppose','unstable','missing','error','missing_only']],*[str(c[k][0])+'–'+str(c[k][1])for k in ['correct_bounds','follow_bounds']]]))+'|')
   r=report['J1_minus_J4']=contrast(hits['J1'],hits['J4'])
   extra.append('|%s|%s|%s|%s|%s|%s|%.6g|'%(rule,task,r['left_only'],r['right_only'],r['both'],r['neither'],r['exact_p']))
 md+=['','## J1 与 J4 同族四票全对 · 配对描述性参照','','|口径|任务|仅 J1|仅 J4|皆过|皆未过|精确双侧 p（未校正）|','|---|---|---:|---:|---:|---:|---:|',*extra,'','两个任务与两种解析复用了同一批题，不代表独立重复。']
 return json.dumps(out,indent=2,sort_keys=True)+'\n','\n'.join(md)+'\n'
if __name__=='__main__':
 path=Path(sys.argv[1]);out=Path(sys.argv[2])
 for suffix,v in zip(['.json','.md'],calc(path)):
  with out.with_suffix(suffix).open('x')as f:f.write(v)
