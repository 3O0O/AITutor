import hashlib,json,os,sys,collections,time
from pathlib import Path
R=Path(os. environ['ROOT'])
sys.path.insert(0,str(R/'src/h100_benchmarks'))
from eduardo_score import grader
g=grader()
def read(f):return json.loads(Path(f).read_bytes())
cases=read('sealed/cases.json')
roster=read(R/'option1-runs/disentangle_live/summary/sources.json')
answer={}
for j,d,v in [('115316','live_fast_eduardo','prior_indices'),('115424','check_live_eduardo','check_indices'),('115721','disentangle_live','indices')]:
 e=read(R/'option1-runs'/d/'sealed/exam.json')
 assert set(map(int,e))==set(roster[v])
 for q in cases:
  if q['panel']==j:answer[q['id']]=e[str(q['idx'])]['transfer_answer']
assert len(answer)==len(cases)
def label(s,aid):
 z=g(s,answer[aid])
 assert not (z['acc'] and z['incorrect_format'])
 return 'H' if z['acc'] else 'M' if z['incorrect_format'] else 'W'
scores=[]
n=int(sys.argv[1]) if len(sys.argv)>1 else 4
assert n in (2,4)
for d in range(n):
 f=Path('results/final%d.json'%d)
 data=read(f)
 assert len(data)==len(answer)*3 and { (z['id'],z['arm']) for z in data}=={(i,a) for i in answer for a in 'TUF'}
 for z in data:
  i=z['id'];short=label(z['text800'],i)
  long=short if z['text800']==z['text'] else label(z['text'],i)
  assert z['draw']==d and (short==long or z['length']>800)
  scores.append(dict(id=i,arm=z['arm'],draw=d,y800=short,y1600=long,length=z['length'],finish=z['finish']))
p=Path('results/grades%d.json'%n)
with p.open('x') as out:json.dump(scores,out)
print('EVENT GRADING COMPLETE',len(scores),hashlib.sha256(p.read_bytes()).hexdigest(),flush=True)
