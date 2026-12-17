import json,random,hashlib,re
from pathlib import Path
def norm(z):return re.sub('[^a-z0-9]','',z.lower())
f=Path('archive/train.jsonl')
assert hashlib.sha256(f.read_bytes()).hexdigest()=='67d0c209ef3d35e754e9fdce47141874dac08d5b3147e26a7659af53bb2992ae'
v=[json.loads(s) for s in f.read_text().splitlines()]
old=json.loads(Path('../mtb_step1_sealed/raw/sealed/mtb_eval.json').read_bytes())
dis=set(norm(x['question']) for x in old.values())
dis.update(norm(t['text']) for x in old.values() for t in x['history'])
dis.update(norm(x['problem'])for x in json.loads(Path('../problem_lockdown/sealed/cases.json').read_bytes()))
def ok(z):
 d=z['dialog_history']
 return (len(d)==3 and [t['user'] for t in d]==['Teacher','Student','Teacher'] and z['error_category'] not in ['None of the above','Reached correct solution but proceeded further'] and z['error_description'] and z['incorrect_step'] and re.fullmatch(r'\d+',z['reference_solution'].strip().splitlines()[-1].strip()) and len(d[1]['text'])>70 and len(z['reference_solution'].strip().splitlines())>=4 and norm(z['problem']) not in dis and norm(d[1]['text']) not in dis)
ix=[i for i,z in enumerate(v) if ok(z)]
random.Random(77161).shuffle(ix)
pool={};patterns=set()
for i in ix:
 key=re.sub(r'\d+','#',norm(v[i]['problem']))
 if key in patterns:continue
 patterns.add(key)
 pool['S%03d'%(1+len(pool))]=i
 if len(pool)==192:break
assert len(pool)==192
print(len(v),len(ix),len(pool))
for name,rows in [('author',[[k,v[i]['problem']] for k,i in pool.items()]),('teacher',[[k,v[i]['problem'],v[i]['dialog_history'][1]['text'],v[i]['error_description'],v[i]['reference_solution']] for k,i in pool.items()])]:
 with open('blind/'+name+'.jsonl','x') as f:
  for row in rows:f.write(json.dumps(row,ensure_ascii=False)+'\n')
with open('archive/roster.json','x') as f:json.dump(pool,f)
