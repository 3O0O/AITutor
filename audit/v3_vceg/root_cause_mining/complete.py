from metrics import *
# Census completion without changes to codebook. One judgement per unseen verbatim trajectory.
prior={}
for f in ('validation','extra','replication'):
 for x,y in read('sealed/'+f+'_key.json').items():
  k=un(y['key'])
  prior[k]=x
allk=[k for k in data if k[1]!='Cold']
by_text=part(allk,lambda k:tuple(map(tuple,view(k))))
todo=[];alias={}
for v in by_text.values():
 primary=sorted((set(v)&set(prior)) or v)[0]
 if primary not in prior:todo.append(primary)
 for k in v:
  if k!=primary and k not in prior:
   assert data[k]['idx']==data[primary]['idx']
   alias[link(k)]=link(primary)
assert len(todo)==1240
rng=random.Random(270324)
rng.shuffle(todo)
# Keep all versions of a source in different sessions across three rounds where possible.
N=30
packs=[[] for _ in range(N)]
seen=defaultdict(set);load=Counter();out={}
for i,k in enumerate(todo):
 token='Z%04d'%(i+1)
 b=min((load[q],rng.random(),q) for q in range(N) if q not in seen[k[-1]])[-1]
 seen[k[-1]].add(b)
 packs[b].append((token,k))
 load[b]+=sum(len(s) for _,s in view(k))
 out[token]=dict(key=link(k),primary=b+21,stratum='completion',weight=1)
for b,v in enumerate(packs):
 print(b+21,len(v),load[b])
 printpacket('blind/v%d.json'%(b+21),v)
save('sealed/finish_key.json',out)
save('sealed/aliases.json',alias)
save('finish_freeze.json',{f:sha(f) for f in ['taxonomy.md','complete.py','sealed/finish_key.json','sealed/aliases.json',*['blind/v%d.json'%i for i in range(21,51)]]})
