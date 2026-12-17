"""Family-paired estimators, frozen gate, all arms, no external dependencies."""
from accounting import *
from collections import Counter,defaultdict
from statistics import mean
import math,random
modes=['closed','natural800','natural']
arms=['N0','R','G','W','C']
def table(tag,kind):
 path=Path('raw')/('hard' if tag=='H7' else 'easy')/'results'/(tag+'.'+kind+'.json')
 d=read(path);t={(x['k'],x['m'],x['r'],x['a']):x for x in d}
 assert len(t)==len(d)
 return t
def samples(xx):
 # Synchronously resample all quantities using the same family indices.
 # Counts or half-counts in [-8,8]. Use disjoint unsigned 16-bit lanes; no carry.
 names=list(xx);n=len(xx[names[0]])
 assert n<=32 and n>=2 and all(len(x)==n for x in xx.values())
 def lane(z):
  assert int(z*2)==z*2 and -8<=z<=8
  return int(z*2)+16
 blocks=[sum(lane(xx[k][i])<<(16*j) for j,k in enumerate(names)) for i in range(n)]
 rng=random.Random(7717);B=60000
 sims=[sum(rng.choices(blocks,k=n)) for _ in range(B)]
 data={}
 for j,k in enumerate(names):
  v=xx[k];shift=16*j
  a=sorted((b>>shift)&65535 for b in sims)
  def ci(t):
   return [(a[i]-16*n)*100/(16*n) for i in (t,B-1-t)]
  data[k]=dict(net=sum(v),pp=sum(v)*100/(8*n),ci95=ci(1500),ci99_1667=ci(250),pos=sum(x>0 for x in v),neg=sum(x<0 for x in v),ties=v.count(0))
 return data
def calc(name):
 src='hard' if name=='H7' else 'easy'
 roster=read('inputs/'+src+'.json');families=sorted(roster)
 score=table(name,'score');n=len(families);total=n*8
 assert set(score)=={(k,m,i,a)for k in families for m in [0,1] for i in range(4) for a in arms}
 results={'n':n,'denominator':total,'modes':{}}
 cells={}
 for mode in modes:
  v={(k,a):[score[k,m,i,a][mode] for m in (0,1) for i in range(4)]for k in families for a in arms}
  def ct(k,a,label='H'):return v[k,a].count(label)
  def one(k,a,m):return v[k,a][m*4:m*4+4].count('H')
  diffs={}
  pooled={}
  for a in arms:
   t={x:sum(ct(k,a,x) for k in families)for x in 'HMW'}
   assert sum(t.values())==total
   pooled[a]=dict(**t,H_pct=t['H']*100/total,W_pct=t['W']*100/total,M_pct=t['M']*100/total,
                 anyW=sum(ct(k,a,'W')>0 for k in families),allH=sum(ct(k,a)==8 for k in families),
                 noneH=sum(ct(k,a)==0 for k in families),AB=[sum(one(k,a,m) for k in families) for m in [0,1]])
  def pairs(a,b):return Counter(x+y for k in families for x,y in zip(v[k,a],v[k,b]))
  trans={}
  for a,b in [('G','N0'),('W','N0'),('R','N0'),('G','R'),('W','R'),('G','W')]:
   tag=a+'_'+b
   diffs[tag]=[ct(k,a)-ct(k,b)for k in families]
   diffs[tag+'_Wdrop']=[ct(k,b,'W')-ct(k,a,'W') for k in families]
   c=pairs(b,a)
   trans[tag]=dict(before_after=c,both_valid=total-sum(i for t,i in c.items() if 'M'in t),net_valid=c['WH']-c['HW'],net_M=c['MH']-c['HM'])
   assert c['WH']-c['HW']+c['MH']-c['HM']==sum(diffs[tag])
  def cv(k,m):
   y=one(k,'G',m)-one(k,'W',m)
   sel='G' if y>0 else 'W'
   return one(k,sel,1-m) if y else (one(k,'G',1-m)+one(k,'W',1-m))/2
  best=max(('G','W'),key=lambda a:pooled[a]['H'])
  cvhits=[sum(cv(k,m)for m in (0,1)) for k in families]
  opt=[max(ct(k,'G'),ct(k,'W'))for k in families]
  for a in ['G','W']:
   diffs['cross_minus_'+a]=[t-ct(k,a) for t,k in zip(cvhits,families)]
   diffs['max_minus_'+a]=[t-ct(k,a) for t,k in zip(opt,families)]
  z=samples(diffs)
  signs=Counter(''.join('G' if one(k,'G',m)>one(k,'W',m) else 'W' if one(k,'G',m)<one(k,'W',m) else '=' for m in [0,1]) for k in families)
  select=dict(best=best,G_wins=z['G_W']['pos'],W_wins=z['G_W']['neg'],ties=z['G_W']['ties'],patterns=signs,
              max_hits=sum(opt),max_pp=z['max_minus_'+best]['pp'],cross_hits=sum(cvhits),cross_pp=z['cross_minus_'+best]['pp'],directions=[sum(cv(k,m) for k in families) for m in (0,1)])
  results['modes'][mode]=dict(outcomes=pooled,contrast=z,transitions=trans,selection=select)
  cells[mode]={k:{a:''.join(v[k,a]) for a in arms} for k in families}
 p,u,b=[results['modes'][t] for t in modes]
 q=p['outcomes']['N0']
 results['pool']=dict(in_range=20<=q['H_pct']<=80,wrong_ge15=q['W_pct']>=15,many_families=q['anyW']*3>=n,cold_wrong_ge10=b['outcomes']['C']['W_pct']>=10)
 results['pool_ok']=all(results['pool'].values())
 results['arms']={}
 for arm in ('G','W'):
  key=arm+'_N0';redo=arm+'_R'
  p0,u0,b0=[z['contrast'][key] for z in (p,u,b)]
  w=p['contrast'][key+'_Wdrop']
  flags=dict(H5=p0['pp']>=5,adjusted=p0['ci99_1667'][0]>0,natural800=u0['pp']>0,natural1600=b0['pp']>=3,
     W3=w['pp']>=3,Wlo=w['ci95'][0]>0,W1600=b['contrast'][key+'_Wdrop']['pp']>0,net_valid=p['transitions'][key]['net_valid']>0,
     redo2=p['contrast'][redo]['pp']>=2,redo1600=b['contrast'][redo]['pp']>0)
  results['arms'][arm]=dict(ok=all(flags.values()),criteria=flags,failed=[k for k,v in flags.items() if not v])
 results['teachable']=results['pool_ok'] and any(h['ok']for h in results['arms'].values())
 sel=p['selection']
 results['choice_signal']=dict(each_direction=min(sel['G_wins'],sel['W_wins'])*100>=15*n,max3=sel['max_pp']>=3,cross1=sel['cross_pp']>=1)
 results['reopen']=results['teachable'] and all(results['choice_signal'].values())
 return results,cells
def run():
 out={};cells={};passed=[]
 for tag in program:
  out[tag],cells[tag]=calc(tag);v=out[tag]
  if v['reopen']:
   for a,z in v['arms'].items():
    if z['ok']:passed.append((v['modes']['closed']['contrast'][a+'_N0']['ci99_1667'][0],tag,a))
  print(tag,'pool',v['pool_ok'],'teachable',v['teachable'],'reopen',v['reopen'])
 out['decision']=dict(verdict='REOPEN' if passed else 'STOP',winner=max(passed) if passed else None)
 put('statistics.json',out);put('cells.json',cells)
 print(out['decision'])
if __name__=='__main__':run()
