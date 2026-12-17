from screen import *
from collections import Counter
ky=read('hidden/order.json');pub=read('inputs/lessons.json')
assert len(ky)==4*len(pub)
out={k:{} for k in pub};summ={}
for role in ('judge','math'):
 for r in (0,1):
  label=role+str(r);folder='blind/'+label
  ids=[json.loads(t)[0] for t in Path(folder+'.jsonl').read_text().splitlines()]
  grades=tsv(folder+'.tsv',3);assert set(ids)==set(grades) and len(ids)==len(pub)
  for i,v in grades.items():
   k,m,j,order=ky[i];assert (m,j)==(role,r) and v[0] in ('A','B','T')
   out[k][label]=order['AB'.index(v[0])] if v[0]!='T' else 'tie'
  summ[label]=dict(display=Counter(v[0] for v in grades.values()),decoded=Counter(o[label] for o in out.values()))
 for k,z in out.items():
  w=[z[role+'0'],z[role+'1']]
  z[role]='G' if w.count('G')>w.count('W') else 'W' if w.count('W')>w.count('G') else 'tie'
 summ[role]=dict(votes=Counter(z[role] for z in out.values()),same=sum(z[role+'0']==z[role+'1'] for z in out.values()),reverse=sum(set([z[role+'0'],z[role+'1']])=={'G','W'} for z in out.values()))
d=dict(votes=out,summary=summ)
f='archive/choices.json'
if Path(f).exists():assert d==read(f)
else:save(f,d)
print('judge data ready',len(pub),summ)
