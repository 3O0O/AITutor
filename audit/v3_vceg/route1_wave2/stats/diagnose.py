"""Descriptive extra checks after opening all 64. No alternatives to the decision rule."""
from pathlib import Path
import json,sys,random,itertools,math
from collections import Counter
W=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_bytes())
def calc(src):
 assert load(W/'logs/full_release.json')['passed']
 sys.path.insert(0,str(W.parent/'route1_preflight/experiment'))
 import gate
 diag=load(src/'discovery.json')
 result=load(src/'decision.json');r=result['result']
 keys=load(W/'inventory/roster64.json');assert len(keys)==64
 tab=gate.rates(result['rows'],keys)
 actions={}
 for j in range(8):
  b='b%02d'%j
  path=W.parent/'route1_wave1/results/teach/outputs'/b
  a,c=load(path/'A.json'),load(path/'B.json')
  demos=load(W.parent/'route1_preflight/frozen/discovery'/b/'demo.json')
  for k in demos:actions[k]={'A':a[k]['text'].strip(),'B':c[k]['text'].strip(),'C':demos[k].strip()}
 assert sorted(actions)==keys
 valid={a+b:sum(bool(y[a] and y[b]and y[a]!=y[b]) for y in actions.values())for a,b in itertools.combinations('ABC',2)}
 out=dict(actual_distinct_arms=valid,views={},virtual_by_family={},allocation={},g4_weight={})
 gen=random.Random(20261217);draws=[gen.choices(range(64),k=64) for i in range(50000)]
 for mode in ['n800','closed','n1600']:
  out['allocation'][mode]={}
  for arm in 'ABCR':
   diff=[tab[k][mode][arm][1]-tab[k][mode][arm][0]for k in keys]
   out['allocation'][mode][arm]=dict(changed=sum(a!=0 for a in diff),higher=sum(a>0 for a in diff),lower=sum(a<0 for a in diff),hits=int(sum(diff)*16))
  for i,basis in enumerate(['1x16','2x8']):
   contrast={}
   for pair in ['AR','BR','CR','AX','BX','CX','RX']:
    a,b=pair
    def val(k,c):return tab[k][mode]['x']if c=='X'else tab[k][mode][c][i]
    nets=[int((val(k,a)-val(k,b))*16)for k in keys]
    hs=r['counts'][mode][basis]
    assert sum(nets)==hs[a]['H']-hs[b]['H']
    vals=sorted(sum(nets[l]for l in d)for d in draws)
    ci=[vals[1250]*100/1024,vals[-1251]*100/1024]
    if b=='R'or a=='R':
     ref=diag['HMW_differences'][a+'-'+b][mode+'/'+basis]['H']['ci95']
     assert all(abs(z-w)<1e-8 for z,w in zip(ref,ci))
    contrast[pair]=dict(hits=sum(nets),delta=100*sum(nets)/1024,ci=ci,positive=sum(n>0 for n in nets),negative=sum(n<0 for n in nets),tie=nets.count(0))
   out['views'][mode+'/'+basis]=contrast
   for arm in 'ABCR':
    raw=contrast[arm+'X']['delta']
    g=diag['scores'][mode+'/'+basis+'/G4'][arm]['points']
    out['g4_weight'][mode+'/'+basis+'/'+arm]=dict(raw=raw,g4=g,bonus=g-raw)
  for a,b in itertools.combinations('ABC',2):
   net=[int((tab[k][mode][a][0]-tab[k][mode][b][0])*16)for k in keys]
   g=diag['virtual_1x16'][mode][a+'-'+b]
   assert sum(net)==g['net_hits']
   # Variance of whole-family sign randomization versus position flips, conditional on realized data.
   out['virtual_by_family'][mode+'/'+a+b]=dict(variance_family=sum(v*v for v in net),variance_positions=g['discordant_positions'],ratio=sum(v*v for v in net)/g['discordant_positions'])
 out['adjusted_changes']={p:{t:d['ci95_bonf_12']for t,d in z['changes'].items()if math.prod(d['ci95_bonf_12'])>0}for p,z in diag['contrasts'].items()}
 return out
if __name__=='__main__':print(json.dumps(calc(Path(sys.argv[1])),indent=2,sort_keys=True))
