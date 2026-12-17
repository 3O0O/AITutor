import random,json
from pathlib import Path
def read(f):return json.loads(Path(f).read_bytes())
ky=read('key.json');j=read('../problem_lockdown/joined.json');rng=random.Random(421589);keys={}
for u in range(3):
 team=[];spare=[]
 for l in Path('pack%d.jsonl'%u).read_text().splitlines():
  z=json.loads(l);k,a,g=ky[z['k']];del z['ref']
  z['k']='R'+str(rng.randrange(10**8,10**9))
  if j[k][a]['repair'] or k=='P003':team.append((z,k,a))
  else:spare.append((z,k,a))
 team.extend(rng.sample(spare,6))
 rng.shuffle(team)
 with open('review%d.jsonl'%u,'x') as f:
  for z,k,a in team:
   assert z['k'] not in keys
   keys[z['k']]=[k,a,g];f.write(json.dumps(z,ensure_ascii=False)+'\n')
with open('review_key.json','x') as f:json.dump(keys,f)
