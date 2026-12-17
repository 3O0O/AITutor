import json,re,hashlib,random,ast,operator
from fractions import Fraction as Q
from pathlib import Path
def read(x):return json.loads(Path(x).read_bytes())
def save(f,x):
 with open(f,'x') as g:json.dump(x,g,ensure_ascii=False,indent=1)
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
def tsv(p,n):
 z={}
 for line in Path(p).read_text().splitlines():
  if not line:continue
  w=line.split('\t')
  assert len(w)==n and w[0] not in z and all(t.strip() for t in w), (p,w[0])
  z[w[0]]=w[1:]
 return z
def calc(s):
 def run(x):
  if isinstance(x,ast.Constant) and type(x.value) in (int,float):return Q(str(x.value))
  if isinstance(x,ast.UnaryOp) and isinstance(x.op,ast.USub):return -run(x.operand)
  if isinstance(x,ast.BinOp):
   return {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}[type(x.op)](run(x.left),run(x.right))
  raise ValueError('unsupported expression')
 return run(ast.parse(s.strip(),mode='eval').body)
def dataset():
 data=[json.loads(s) for s in Path('archive/train.jsonl').read_text().splitlines()]
 return {k:data[i] for k,i in read('archive/roster.json').items()}
def exam():
 return {x:tsv('hidden/'+x+'.tsv',3) for x in ['dawn','dusk']}
def actions(z,g):
 ref='\n'.join(z['reference_solution'].strip().splitlines()[:-1]).strip()
 tail='\nNow work through the original problem yourself, explain the correction, and give your final answer.'
 return {'W':'Compare your work with this worked solution.\n'+ref+tail,'G':'Think through this question about your reasoning.\n'+g+tail}
follow='Start again from the given facts. Solve the original problem in your own words, check the key calculation, and end with just the numerical answer in \\boxed{}.'
def common(q,s):return dict(question=q['problem'],teacher=q['dialog_history'][0]['text'],student=q['dialog_history'][1]['text'],moves=actions(q,s),follow=follow)
if __name__=='__main__':
 import sys
 data=dataset()
 if sys.argv[1]=='edu':
  h=tsv('blind/guidance.tsv',2);assert set(data)==set(h)
  with open('blind/action_check.jsonl','x') as f:
   for k,z in data.items():
    if not h[k][0].startswith('SKIP'):f.write(json.dumps([k,z['problem'],z['dialog_history'][1]['text'],actions(z,h[k][0])],ensure_ascii=False)+'\n')
 else:
  y=exam();assert all(set(x)==set(data) for x in y.values())
  rng=random.Random(7607);key={}
  for part in range(3):
   with open('hidden/review%d.jsonl'%part,'x') as f:
    for k in list(data)[part::3]:
     order=['dawn','dusk'];rng.shuffle(order);key[k]=order
     f.write(json.dumps([k,data[k]['problem']]+[y[b][k][0] for b in order],ensure_ascii=False)+'\n')
  save('hidden/reviewer_key.json',key)
