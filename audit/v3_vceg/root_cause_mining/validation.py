from common import *
rng=random.Random(930507)
disc={group[un(k)[-1]] for k,s in read('sealed/discovery_key.json').values()}
fresh=lambda i:group[i] not in disc
mid=[(j,'TR',a,i) for j in [old,new] for i in pairs[j] if binC(i)==1 and fresh(i) for a in 'NC']
assert len(mid)==98
draws={}
def put(k,b,p):
 assert k not in draws
 draws[k]=dict(key=link(k),stratum=b,weight=p)
for k in mid:put(k,'mid'+k[0],1)
# Second wave SRS within remaining strata, each eligible dialogue has positive probability.
strata=defaultdict(list)
for k,r in sorted(data.items()):
 j,t,a,i=k
 if t=='Cold' or not fresh(i) or k in draws:continue
 b=(j+t+('noscore' if 'transfer' not in r else '') if j==hist else j+t+a)
 strata[b].append(k)
sizes={hist+'TR':19,hist+'E':14,hist+'Enoscore':7}
for b,ks in strata.items():
 n=sizes.get(b,6 if b.endswith('N') or b.startswith(new+'E') else 4)
 for k in rng.sample(ks,n):put(k,b,len(ks)/n)
print(len(draws),Counter(v['stratum'] for v in draws.values()))
tokens=list(draws);rng.shuffle(tokens)
ids0={k:'V%03d'%(i+1) for i,k in enumerate(tokens)}
for start,part,extra in [(0,mid,15),(3,[k for k in draws if k not in mid],15)]:
 dis=defaultdict(set)
 load=Counter()
 groups=[[] for _ in range(3)]
 def assign(k,dupl):
  p=min((len(groups[b]),load[b],rng.random(),b) for b in range(3) if b not in dis[k[-1]])[-1]
  load[p]+=sum(len(z) for _,z in view(k))
  dis[k[-1]].add(p)
  groups[p].append((ids0[k],k))
  draws[k]['replicate' if dupl else 'primary']=p+start
 for attempt in range(100):
  dis.clear();load.clear();groups=[[] for _ in range(3)]
  rng.shuffle(part)
  try:
   for k in part:assign(k,False)
   seen=set()
   for k in rng.sample(part,len(part)):
    if len(seen)==extra:break
    if k[-1] not in seen and len(dis[k[-1]])<3:assign(k,True);seen.add(k[-1])
   assert len(seen)==extra
   break
  except ValueError:raise
 for b,pk in enumerate(groups):
  rng.shuffle(pk)
  printpacket('blind/v%d.json'%(b+start),pk)
  print(b+start,len(pk),load[b])
save('sealed/validation_key.json',{ids0[k]:v for k,v in draws.items()})
files=['taxonomy.md','discover.py','validation.py','allowed.jsonl.gz',*sorted(str(x) for x in Path('blind').glob('*.json')),*['blind/d%d.tsv'%i for i in range(3)],'sealed/discovery_key.json','sealed/validation_key.json']
save('freeze.json',{f:sha(f) for f in files})
