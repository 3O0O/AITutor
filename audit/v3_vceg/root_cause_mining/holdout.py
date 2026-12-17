from metrics import *
# Lock exact replication cohorts, no choice by H. All available paired history scores
# on families outside the live panels and discovery; all fast TR N incl discovery sensitivity.
target=[k for k in data if (k[:3]==(fast,'TR','N') or (k[0]==hist and k[1]!='Cold' and 'transfer'in data[k] and group[k[-1]] not in livef|disc))]
prior={un(a['key']) for a in read('sealed/validation_key.json').values()}
remain=sorted(set(target)-prior)
rng=random.Random(775508)
rng.shuffle(remain);pools=[[] for _ in range(6)];load=Counter();seen=defaultdict(set);out={}
for n,k in enumerate(remain):
 i=k[-1];token='Y%03d'%(n+1)
 z=min((load[q],rng.random(),q) for q in range(6) if q not in seen[i])[-1]
 seen[i].add(z)
 pools[z].append((token,k))
 load[z]+=sum(len(s) for _,s in view(k))
 out[token]=dict(key=link(k),primary=z+15,stratum='replication',weight=1)
for n,pool in enumerate(pools):
 print(n+15,len(pool),load[n])
 printpacket('blind/v%d.json'%(n+15),pool)
save('sealed/replication_key.json',out)
save('replication_freeze.json',{f:sha(f) for f in ['taxonomy.md','protocol.md','holdout.py','sealed/replication_key.json',*['blind/v%d.json'%i for i in range(15,21)]]})
