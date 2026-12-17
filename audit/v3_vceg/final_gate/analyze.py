"""Non-networked analysis of the frozen trial. Only stdlib and approved archived data."""
from screen import *
from collections import Counter,defaultdict
from statistics import mean
from math import floor,ceil
import csv
def store(f,x):
 path=Path(f)
 if path.exists():assert read(path)==json.loads(json.dumps(x,allow_nan=False)),f
 else:save(path,x)
def seed(i,m,r,a,stage):
 return int(hashlib.sha256(f'276513|{i}|{m}|{r}|{a}|{stage}'.encode()).hexdigest()[:8],16)%2147483647
def check(hfile,skip=0):
 for line in Path(hfile).read_text().splitlines()[skip:]:
  h,f=line.split('  ',1);assert sha(f)==h,f
def key(z):return (z['k'],z['m'],z['r'],z['a'])
def indexed(path,ks):
 v=read(path);d={key(z):z for z in v}
 assert len(v)==len(d) and set(d)==ks,path
 return d
def answer(s,strict=False):
 # Predeclared diagnostic: last explicit box or last number in the second response.
 if strict:
  b=re.findall(r'\\boxed\s*\{([^{}]*)\}',s)
  if not b:return None
  s=b[-1]
 v=re.findall(r'(?<![\d.])[-+]?\d+(?:\.\d+)?',s.replace(',',''))
 return Q(v[-1]) if v else None
def summary(d,sim=False):
 if not d:return {}
 scale=100/6
 rng=random.Random(4697);n=len(d);B=30000
 a=sorted(sum(rng.choices(d,k=n)) for _ in range(B))
 ci=lambda q:[a[floor(B*q/2)]*scale/n,a[ceil(B*(1-q/2))-1]*scale/n]
 return dict(n=n,net=sum(d),pp=mean(d)*scale,ci95=ci(.05),ci975=ci(.025),positive=sum(t>0 for t in d),negative=sum(t<0 for t in d),same=d.count(0))
def best(g,w,tie):return 'G' if g>w else 'W' if w>g else tie
def analyze():
 check('register.sha',1);check('archive/design.sha',1);check('frozen.sha');check('archive/judged.sha',1);check('raw/retrieved.sha')
 tasks=read('inputs/blocks.json');split=read('inputs/split.json')
 gold=read('inputs/gold.json');papers=read('hidden/exam.json');pub=read('inputs/lessons.json')
 choices=read('archive/choices.json');vote=choices['votes']
 assert set(pub)==set(split)==set(papers)==set(gold)==set(vote)==set(x for xs in tasks.values() for x in xs)
 assert sum(map(len,tasks.values()))==len(pub)==131
 dev=sorted(k for k,v in split.items() if v=='dev');test=sorted(set(split)-set(dev))
 assert len(dev)==32 and len(test)==99
 modes=['closed','natural800','natural'];tally=defaultdict(Counter)
 off=defaultdict(Counter);seen=set();meta=defaultdict(Counter);lengths=defaultdict(list)
 for b,ids in tasks.items():
  ks={(k,m,r,a)for k in ids for m in range(2) for r in range(6) for a in 'GW'}
  lesson,exam,score=[indexed('raw/'+b+'.'+tag+'.json',ks) for tag in ('class','final','score')]
  for key0 in sorted(ks):
   k,m,r,a=key0;u,v,w=lesson[key0],exam[key0],score[key0]
   assert papers[k][0]['author']!=papers[k][1]['author'] and papers[k][0]['answer']!=papers[k][1]['answer']
   assert v['seed']==seed(k,m,r,'pair',3) and v['n']<=1600 and v['nclose']<=800
   assert v['n']>736 or v['closed']==v['natural']
   assert v['n']>800 or v['natural']==v['natural800']
   for t in [1,2]:
    s=u['s'+str(t)]
    assert s['seed']==seed(k,m,r,a,t) and s['length']<=500
    assert s['seed'] not in seen;seen.add(s['seed'])
    assert all(e['q'] not in s['text'] for e in papers[k])
    if split[k]=='test':
     meta[a]['s'+str(t)+'_cap']+=int(s['length']==500)
     lengths[a+'s'+str(t)].append(s['length'])
   for attr in modes:
    assert w[attr] in ('H','M','W')
    tally[k,m,a,attr][w[attr]]+=1
   for x in modes:
    for y in modes:
     if v[x]==v[y]:assert w[x]==w[y]
   if split[k]=='test':
    meta[a]['n']+=1;meta[a]['forced']+=int(v['n']>736)
    for t in ('n','nclose'):lengths[a+t].append(v[t])
   for strict,rule in [(False,'last'),(True,'box')]:
    u0=answer(u['s2']['text'],strict)
    off[k,m,a][rule]+=int(u0==gold[k])
    off[k,m,a][rule+'_available']+=int(u0 is not None)
   if m==1 and split[k]=='test':
    meta[a]['800to1600_'+w['natural800']+w['natural']]+=1
    meta[a]['800toClosed_'+w['natural800']+w['closed']]+=1
 res=dict(n=len(split),trials=24*len(split),judges=choices['summary'],meta=meta,avg_tokens={k:mean(v) for k,v in lengths.items()},modes={})
 res['off_totals']={a:sum((off[k,1,a] for k in test),Counter()) for a in 'GW'}
 for mode in modes:
  def ct(k,m,a):return tally[k,m,a,mode]
  def h(k,m,a):return ct(k,m,a)['H']
  def pool(ids,m,a):return {t:sum(ct(k,m,a)[t] for k in ids) for t in 'HMW'}
  ref=best(sum(h(k,0,'G') for k in dev),sum(h(k,0,'W') for k in dev),'G')
  other='W' if ref=='G' else 'G'
  z=dict(K=ref,other=other,dev={a:pool(dev,0,a) for a in 'GW'},arms={m:{a:pool(test,j,a) for a in 'GW'} for j,m in enumerate(['A','B'])})
  def contrast(k,m):return h(k,m,'G')-h(k,m,'W')
  pairs={k:[contrast(k,m) for m in (0,1)] for k in test}
  z['pair_signs']=Counter(''.join('G' if v>0 else 'W' if v<0 else '=' for v in vals) for vals in pairs.values())
  z['contrast_GW']=[summary([u[j] for u in pairs.values()]) for j in (0,1)]
  estimates={};records={}
  for k in test:
   V=vote[k];D={x:(ref if V[x]=='tie' else V[x]) for x in V}
   D.update(diag=best(h(k,0,'G'),h(k,0,'W'),ref),K=ref,other=other)
   for tag in ('last','box'):D['offline_'+tag]=best(off[k,1,'G'][tag],off[k,1,'W'][tag],ref)
   records[k]=D
  for name in records[test[0]]:
   scores=[h(k,1,records[k][name]) for k in test]
   dif=[v-h(k,1,ref) for k,v in zip(test,scores)]
   est=dict(chosen=Counter(records[k][name]for k in test),outcomes={f:sum(ct(k,1,records[k][name])[f] for k in test)for f in 'HMW'},pct=100*sum(scores)/len(test)/6,vs_K=summary(dif))
   if name in ('judge','math'):est['diag_minus']=summary([h(k,1,records[k]['diag'])-v for k,v in zip(test,scores)])
   estimates[name]=est
  z.update(policies=estimates,actions=records)
  z['diag_minus_other']=summary([h(k,1,records[k]['diag'])-h(k,1,other) for k in test])
  z['tie_random_minus_K']=summary([h(k,1,records[k]['diag'])-h(k,1,ref) if pairs[k][0] else (h(k,1,other)-h(k,1,ref))/2 for k in test])
  z['by_writer']={u:summary([h(k,1,records[k]['diag'])-h(k,1,ref) for k in test if papers[k][1]['author']==u]) for u in ('dawn','dusk')}
  res['modes'][mode]=z
 modes0=res['modes'];base=modes0['closed'];pol=base['policies']
 e=pol['diag']['vs_K']
 passes=e['pp']>=3 and e['ci95'][0]>0 and base['diag_minus_other']['pp']>0 and all(modes0[m]['policies']['diag']['vs_K']['pp']>0 for m in modes[1:])
 enough=[];weak=[]
 for judge in ('judge','math'):
  s=pol[judge]
  if s['diag_minus']['ci975'][1]<=1.5 and s['vs_K']['ci95'][0]>0 and all(modes0[m]['policies'][judge]['vs_K']['pp']>0 for m in modes[1:]):enough.append(judge)
  if s['diag_minus']['ci975'][0]>1.5 and all(modes0[m]['policies'][judge]['diag_minus']['pp']>0 for m in modes[1:]):weak.append(judge)
 res['decision']=dict(first_pass=passes,noninferior=enough,underperform=weak,branch='STOP' if e['ci95'][1]<3 else 'PIVOT_TO_BASELINE' if passes and enough else 'GO' if passes and len(weak)==2 else 'HOLD')
 store('statistics.json',res)
 store('cells.json',{k:dict(split=split[k],metrics={m:{a:{tag:dict(ct0) for tag,ct0 in [(tag,tally[k,m,a,tag])for tag in modes]}for a in 'GW'}for m in (0,1)},original={m:{a:off[k,m,a] for a in 'GW'}for m in (0,1)}) for k in split})
 print(res['decision'],e)
if __name__=='__main__':analyze()
