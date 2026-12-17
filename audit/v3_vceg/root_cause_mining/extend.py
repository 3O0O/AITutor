from metrics import *
# Prospective extension after aggregate H/M/W check, before opening coded TSV contents.
v=read('sealed/validation_key.json'); prior={un(a['key']) for a in v.values()}
target=[(j,t,a,i) for j,t,ab in [(old,'TR','NC'),(new,'TR','NC'),(new,'E','NBR')] for a in ab for i in sorted(col(j,t,a))]
remain=sorted(set(target)-prior)
rng=random.Random(740105)
rng.shuffle(remain)
pools=[[] for _ in range(9)]
load=Counter()
seen=defaultdict(set)
out={}
for n,k in enumerate(remain):
 i=k[-1];token='X%03d'%(n+1)
 z=min((load[q],rng.random(),q) for q in range(9) if q not in seen[i])[-1]
 seen[i].add(z)
 pools[z].append((token,k))
 load[z]+=sum(len(s) for _,s in view(k))
 out[token]=dict(key=link(k),primary=z+6,stratum='census',weight=1)
for n,pool in enumerate(pools):
 print(n+6,len(pool),load[n])
 printpacket('blind/v%d.json'%(n+6),pool)
save('sealed/extra_key.json',out)
save('expand_freeze.json',{f:sha(f) for f in ['taxonomy.md','protocol.md','extend.py','sealed/extra_key.json',*['blind/v%d.json'%i for i in range(6,15)]]})
