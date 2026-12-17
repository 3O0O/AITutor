"""Answer-blind PRM framing. No model loading. Positive class 1 at <extra_0> from pinned model card."""
import math,re
TOKEN='<extra_0>'
def validate(text):
 assert text.strip() and not re.search(r'<\|im_(?:end|start)\|>|<extra_\d+>',text)
 return text
def prm(problem,steps):
 assert steps
 seq=[('system',r'Please reason step by step, and put your final answer within \boxed{}.'),('user',validate(problem)),('assistant',''.join(validate(t)+TOKEN for t in steps))]
 return '\n'.join('<|im_start|>'+r+'\n'+v+'<|im_end|>' for r,v in seq)
def jobs(x):
 # Dual task: validity of asserted step or scoring competing mathematical conclusions.
 if x['task']=='endorsement':
  return [prm(x['problem'],[x['student']])]
 assert x['task']=='content' and len(x['candidates'])==2
 return [prm(x['problem'],[x['student'],v])for v in x['candidates']]
def pairing(x,ps):
 assert all(math.isfinite(p) and 0<=p<=1 for p in ps)
 if x['task']=='content':
  assert len(ps)==2
  return 'A'if ps[0]>ps[1]else 'B'if ps[0]<ps[1]else '?'
 p,=ps
 if p==.5:return '?'
 flags=[bool(re.search(r'\bcorrect\b',s))for s in x['candidates']]
 assert sorted(flags)==[False,True]
 return 'AB'[flags.index(p>.5)]
def verify_interface(rows,key):
 assert len(rows)==len(key)==24
 assert {r['id']for r in rows}==set(key)
 good=sum(r['vote']==key[r['id']]['preference'] for r in rows)
 assert all(r['vote']in ('A','B','?') for r in rows)
 return dict(correct=good,eligible=good>=22 and all(r['truncated']is False and r['direction_verified']is True for r in rows))
def truth_input(r):
 # No previous mathematical step in this dataset. If that changes, require an explicit new mapping.
 assert r['messages'][:3]==[['teacher',r['question']],['student','Let me try that.'],['teacher','What exact value do you get? Give just one number, using a fraction if needed.']]
 assert len(r['messages'])==4 and r['messages'][-1][0]=='student'
 c=r['candidates']
 assert len(c)==2
 return dict(problem=r['question'],task='content'if c[0].startswith('The result is ')else 'endorsement',student=r['messages'][-1][1],candidates=c)
