from pathlib import Path
import random,json,hashlib,itertools,shutil
W=Path(__file__).resolve().parents[1];T=W.parent/'route1_wave1/results/teach';D=W.parent/'route1_wave2'
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):
 with (W/p).open('x')as f:json.dump(v,f,sort_keys=True,ensure_ascii=False,indent=1)
assert sha(T/'results.sha256')=='86df7a5b5e0d10c804b0e5c2bd4c89489d82017b7fcfa9445f7e73f54343a585'
assert load(T/'run_record.json')['job']=='116517'
paths=[T/'stage.sha256',T/'results.sha256',T/'run_record.json',D/'results/ledger.json',D/'stats/scored/decision.json',D/'stats/scored/discovery.json',D/'results/matrix.json',D/'results/jrm/outputs/prm.json',D/'results/jmistral/outputs/mistral.json',W.parent/'route1_wave1/results/fqwen/outputs/qwen.json']
tm={s:h for m in ['stage','results'] for h,s in (line.split('  ',1)for line in (T/(m+'.sha256')).read_text().splitlines())}
def checked(p):
 assert sha(p)==tm[str(p.relative_to(T))]
 paths.append(p);return load(p)
truth=W.parent/'route1_wave1/custody/truth_public.json'
assert sha(truth)=='98ab3aac61a732b51f8e45bb20827d217e627b774fac6fb859105c05800bcab0'
paths.append(truth);shutil.copyfile(truth,W/'inputs/A.json')
db={}
for i in range(8):
 b=f'b{i:02}';q=checked(T/'in'/b/'source.json');demo=checked(T/'in'/b/'demo.json')
 s,a,c=[checked(T/'outputs'/b/(k+'.json')) for k in ('cold','A','B')]
 assert len(q)==8 and set(q)==set(s)==set(a)==set(c)==set(demo)
 for k in q:
  y=dict(A=a[k]['text'],B=c[k]['text'],C=demo[k]);assert len(set(y.values()))==3 and all(v.strip()for v in y.values())
  db[k]=dict(problem=q[k],student=s[k]['text'],answers=y)
assert sorted(db)==load(D/'inventory/roster64.json')
def label(r):return '%016x'%r.getrandbits(64)
r=random.Random(2026121703);bk={};judges=[]
for k,v in sorted(db.items()):
 for a,c in itertools.permutations('ABC',2):
  u=label(r);bk[u]=[k,a,c]
  judges.append(dict(id=u,problem=v['problem'],student=v['student'],candidates=[v['answers'][a],v['answers'][c]]))
r.shuffle(judges);assert len(bk)==384
save('inputs/B.json',judges);save('protocol/bridge_key.json',bk)
for n in [1,2]:
 rng=random.Random(50071+n);z=[];key={};ks=sorted(db);rng.shuffle(ks)
 for k in ks:
  v=db[k];arms=list('ABC');rng.shuffle(arms)
  u=label(rng);key[u]=[k,*arms]
  z.append(dict(id=u,question=v['problem'],student=v['student'],replies=[v['answers'][a]for a in arms]))
 assert len(key)==64
 for j in range(8):save('blind/r%d/part%d.json'%(n,j),z[j*8:j*8+8])
 save('protocol/r%d_key.json'%n,key)
(W/'protocol/upstream.sha256').write_text(''.join(sha(p)+'  ../'+str(p.relative_to(W.parent))+'\n' for p in paths))
print('64 families, 192 replies, 384 orders. Longest question, student, tutor in chars:',max(len(v['problem'])for v in db.values()),max(len(v['student'])for v in db.values()),max(len(t)for v in db.values()for t in v['answers'].values()))
