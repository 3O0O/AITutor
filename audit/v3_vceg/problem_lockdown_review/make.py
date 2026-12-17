from pathlib import Path
import json,random,hashlib
def read(x):return json.loads(Path(x).read_bytes())
p=Path('../problem_lockdown'); m=Path('../root_cause_mining')
q=read(p/'sealed/cases.json');s=read(p/'raw/students.json')
assert len(q)==124 and len(s)==372
ans=read(m/'sealed/source_answers.json');assert len(ans)==336
v={(x['id'],x['arm']):x['text'] for x in s}
rng=random.Random(190923);key={};sh=[[] for _ in range(3)]
for z in q:
 arms=list('FTU');rng.shuffle(arms)
 for i,a in enumerate(arms):
  k='Q'+str(rng.randrange(10**8,10**9));assert k not in key
  key[k]=[z['id'],a,i]
  sh[i].append(dict(k=k,q=z['problem'],ref=ans[str(z['idx'])],response=v[z['id'],a]))
for i,t in enumerate(sh):
 rng.shuffle(t)
 with open('pack%d.jsonl'%i,'x') as f:
  for x in t:f.write(json.dumps(x,ensure_ascii=False)+'\n')
with open('key.json','x') as f:json.dump(key,f)
