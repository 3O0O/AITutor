from llmcheck import *
from fractions import Fraction as F
def blind_data(rows,key):
 check(W/'protocol/blind.sha256');check(W/'protocol/a1result.sha256')
 assert get(W/'logs/blind_closed.json')['rows']==384
 assert len(set(x['id']for x in rows))==len(key)==384
 db=defaultdict(dict);seen=set()
 for x in rows:
  u=x['id'];k,a,b=key[u];assert (k,a,b)not in seen;seen.add((k,a,b))
  for arm,c in zip([a,b],x['candidates']):
   assert db[k].setdefault(arm,(x['problem'],x['student'],c))==(x['problem'],x['student'],c)
 assert len(db)==64 and all(set(r)==set('ABC') for r in db.values())
 labels={k:{a:[]for a in 'ABC'}for k in db}
 for n in (1,2):
  mapping=get(W/'protocol'/('r%d_key.json'%n));q=W/'blind'/('r%d'%n)
  for j in range(8):
   for x,row in zip(get(q/('part%d.json'%j)),(q/('grades%d.tsv'%j)).read_text().splitlines()):
    c=row.split('\t');u=c[0];k,*arms=mapping[u]
    assert x['id']==u and sorted(arms)==list('ABC')
    for a,r,i in zip(arms,x['replies'],(3,6,9)):
     assert db[k][a]==(x['question'],x['student'],r)
     labels[k][a].append(dict(student=c[1],math=c[i],repair=c[i+1]))
 assert all(len(y)==2 for v in labels.values() for y in v.values())
 return labels
def exposure(z):
 q=Counter();f=defaultdict(Counter)
 for a in 'ABC':
  ct=Counter()
  for k in z:
   r,s=z[k][a]
   ct[''.join([r['math'],s['math']])]+=1
   q[''.join([r['math'],s['math']])]+=1
  f[a]=ct
 return dict(all=q,arms=f)
def join(require_all=True):
 check(W/'logs/reg.sha256');check(W/'protocol/PREREG.sha256')
 rows=get(W/'inputs/B.json');key=get(W/'protocol/bridge_key.json')
 lab=blind_data(rows,key);seen={};meta={};systems={}
 for role in ['native','lrec','prm']:
  d=run('brm',role)
  aux=dict(n=len(d['raw']),old_limit=d['old'],max_tokens=max(z['tokens']for z in d['raw'].values()),over_legacy_limit=sum(z['tokens']>d['old']for z in d['raw'].values()),not_rated=sum(z['score'] is None for z in d['raw'].values()))
  meta[role]=aux
  for arm in d['runs']:
   rr=reward(rows,d,arm);systems[arm]=rr
   aux[arm]=dict(tie=sum(y['vote']=='?'and all(d['raw'][k]['score']is not None for k in y['keys'])for y in rr),unavailable=sum(any(d['raw'][k]['score']is None for k in y['keys'])for y in rr))
 for role,n in [('llama','bll'),('qwen','bqr'),('mistral','bm')]:
  if not require_all and not(W/'raw'/n/'results.sha256').exists():continue
  runs,log=checked(n,role);systems.update(runs);meta[role]=log
 if require_all:assert set(systems)==set('native lrec I1 I2 I3 Llama J1 J2 J4'.split())
 # Outcome values are computed only from the sealed Wave 2 row score table.
 sys.path.insert(0,str(W.parent/'route1_preflight/experiment'))
 import gate
 assert sha(Path(gate.__file__))=='35b78477f5b9145993cdf0fcaf5225bddbc639c01be4c6cfebe85571ae254eec'
 t=get(V/'stats/scored/decision.json'); assert len(t['rows'])==7680
 tab=gate.rates(t['rows'],sorted(lab))
 for s,ls in systems.items():
  for y in ls:
   k,a,b=key[y['id']];vote=y['vote'];assert vote in ('A','B','?')
   assert (k,a,b,s) not in seen
   seen[k,a,b,s]=a if vote=='A'else b if vote=='B'else'?'
 assert len(seen)==384*len(systems)
 out=[]
 for k,p in sorted(tab.items()):
  data={}
  for a in 'ABC':
   x=p['n800']['x'];raw=gate.gain(x,p['n800'][a][0])
   data[a]=dict(raters=lab[k][a],L=float(raw),P=float(p['closed'][a][1]-p['closed']['R'][1]),long=float(p['n1600'][a][1]-p['n1600']['R'][1]))
  votes={a+b:{s:[seen[k,a,b,s],seen[k,b,a,s]] for s in systems}for a,b in itertools.combinations('ABC',2)}
  out.append(dict(id=k,arms=data,pairs=votes))
 for a in 'ABC':
  for i,mode in [('L','n800/0/G4'),('P','closed/1/D'),('long','n1600/1/D')]:
   assert abs(statistics.mean(x['arms'][a][i]for x in out)-float(F(t['result']['table'][mode][a])))<1e-12
 return out,dict(metadata=meta,blind=exposure(lab))
if __name__=='__main__':
 out,aux=join('--partial'not in sys.argv)
 p=Path(sys.argv[1]);save(p/'B_join.json',out);save(p/'B_qc.json',aux)
 print(aux)
