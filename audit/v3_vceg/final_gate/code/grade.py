from pathlib import Path
import os,sys,json,hashlib
root=Path(os. environ['ROOT'])
sys.path.insert(0,str(root/'src/h100_benchmarks'))
from eduardo_score import grader
g=grader()
name=sys.argv[1];p=Path('results')/name
v=json.loads(Path(str(p)+'.final.json').read_bytes())
questions=json.loads(Path('hidden/exam.json').read_bytes())
scores=[]
for x in v:
 k=x['k'];z=questions[k][x['m']]['answer'];s={t:x[t] for t in ['k','a','m','r']}
 cache={}
 for col in ['closed','natural800','natural']:
  t=x[col]
  if t not in cache:
   w=g(t,str(z));assert not (w['acc'] and w['incorrect_format'])
   cache[t]='H' if w['acc'] else 'M' if w['incorrect_format'] else 'W'
  s[col]=cache[t]
 scores.append(s)
assert len({tuple(z[k] for k in ('k','a','m','r')) for z in scores})==len(scores)
out=Path(str(p)+'.score.json')
with out.open('x') as f:json.dump(scores,f,separators=(',',':'))
print('GATE SCORED',name,len(scores),hashlib.sha256(out.read_bytes()).hexdigest())
