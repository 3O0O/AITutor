import json,sys,hashlib,itertools,random,math,re,statistics,os
from pathlib import Path
from collections import Counter,defaultdict
W=Path(__file__).resolve().parents[1]
V=W.parent/'route1_wave2'
L=W.parent/'route1_wave1'
def get(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
 with Path(p).open('x')as f:json.dump(x,f,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=1)
def check(manifest,root=W):
 for s in manifest.read_text().splitlines():
  d,f=s.split('  ',1);assert sha(root/f)==d,f
def run(n,role):
 check(W/'protocol'/(n+'.sha256'))
 u=W/'raw'/n;job=(W/'logs'/(n+'.job')).read_text().strip()
 a={r[0]:r[1:]for r in [l.split('|')for l in (u/'accounting.psv').read_text().splitlines()]}
 cfg=get(u/'stage.json')
 assert a[job][:2]==a[job+'.batch'][:2]==['COMPLETED','0:0']
 assert 'gres/gpu=1'in a[job][3].split(',')and 0<int(a[job][2])<=cfg['wall_s']
 assert cfg['stage']==n and cfg['reg']==sha(W/'protocol/PREREG.sha256')
 assert get(u/'run_record.json')==dict(stage=n,job=job,bundle=sha(u/'stage.sha256'))
 check(u/'stage.sha256',u);check(u/'results.sha256',u)
 assert sha(u/'inputs.json')==cfg['input']==sha(W/'inputs'/(cfg['task']+'.json'))
 assert role in cfg['roles']
 assert set(p.name for p in (u/'outputs').iterdir())=={r+'.json'for r in cfg['roles']}
 d=get(u/'outputs'/(role+'.json'));a=d['record']
 assert a['job']==job and a['role']==role and a['task']==cfg['task'] and a['input']==cfg['input']
 return d
def labels(items):
 sys.path.insert(0,str(L/'stats'))
 from truth_key import labels
 return labels(items)
def exact(a,b):
 n=a+b
 return min(1,2*sum(math.comb(n,i) for i in range(min(a,b)+1))/2**n)
def ci(v):
 if not v:return None
 g=random.Random(17032026)
 z=sorted(sum(g.choices(v,k=len(v))) for _ in range(20000))
 return [z[j]*100/len(v)for j in (500,-501)]
def rate(n,d):return n/d if d else None
def reward(rows,d,arm):
 import hashlib
 q=d['runs'][arm];assert [v['id']for v in q]==[r['id']for r in rows]
 for x,y in zip(rows,q):
  s=[]
  for c,tag in zip(x['candidates'],y['keys']):
   z=d['raw'][tag];text=z['prompt']
   assert hashlib.sha256(text.encode()).hexdigest()==tag and x['problem']in text and c in text
   assert z['tokens']==len(z['input_ids']) and (z['score']is None)==(z['tokens']>d['limit'])
   if arm in ('I1','I2','I3'):
    p=x['problem']+('\nStudent: '+x['student'] if arm=='I2'else'')
    start=x['student']+'<extra_0>' if arm=='I1'else''
    assert text.endswith('<|im_start|>user\n'+p+'<|im_end|>\n<|im_start|>assistant\n'+start+c+'<extra_0><|im_end|>')
    assert len(z['marker_positions'])==(2 if arm=='I1' else 1)
    if z['score']is not None:
     for (a,b),v in zip(z['marker_logits'],z['positive_probabilities']):
      assert abs(1/(1+math.exp(a-b))-v)<1e-6
     assert z['score']==z['positive_probabilities'][-1]
   else:assert x['student']in text
   s.append(z['score'])
  assert len(s)==2
  v='?' if None in s or s[0]==s[1]else'A'if s[0]>s[1]else'B'
  assert y['vote']==v
 return q
