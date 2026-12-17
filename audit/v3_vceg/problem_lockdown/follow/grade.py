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
f=read('follow/forced.json')
assert len(f)==1488
scores=[dict(id=z['id'],arm=z['arm'],draw=z['draw'],y=label(z['text'],z['id'])) for z in f]
for d in range(4):
 r=read('follow/ablate%d.json'%d);assert len(r)==248
 for z in r:
  assert z['arm'] in 'DE' and z['draw']==d
  scores.append(dict(id=z['id'],arm=z['arm'],draw=d,y800=label(z['text800'],z['id']),y1600=label(z['text'],z['id'])))
with Path('follow/scores.json').open('x') as out:json.dump(scores,out)
print('EVENT COMPLETE',len(scores),flush=True)
