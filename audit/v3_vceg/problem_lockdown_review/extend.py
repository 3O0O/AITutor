# Complete no-gold validation without changing prior judgments.
import random,json
from pathlib import Path
def read(f):return json.loads(Path(f).read_bytes())
ky=read('key.json');rev=read('review_key.json')
rng=random.Random(902412)
done={tuple(k) for k in rev.values()}
for u in range(3):
 team=[]
 for l in Path('pack%d.jsonl'%u).read_text().splitlines():
  z=json.loads(l);k,a,g=ky[z['k']];del z['ref']
  if (k,a,g) in done:continue
  z['k']='S'+str(rng.randrange(10**8,10**9))
  assert z['k'] not in rev
  team.append(z);rev[z['k']]=[k,a,g]
 rng.shuffle(team)
 with open('extra%d.jsonl'%u,'x') as f:
  for z in team:f.write(json.dumps(z,ensure_ascii=False)+'\n')
assert len(rev)==len(set(tuple(y) for y in rev.values()))==372
with open('extra_key.json','x') as f:json.dump(rev,f)
