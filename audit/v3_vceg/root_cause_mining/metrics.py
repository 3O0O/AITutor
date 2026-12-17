from common import *
from math import comb
import re
disc={group[un(k)[-1]] for k,s in read('sealed/discovery_key.json').values()}
liveids=set().union(*(set(pairs[j]) for j in [fast,old,new]))
livef={group[i] for i in liveids}
gold={int(i):int(a) for i,a in read('sealed/source_answers.json').items() if re.fullmatch('-?[0-9]+',a)}
def colkeys(j,t,a):return [(j,t,a,i) for i in sorted(col(j,t,a))]
def H(k):return data[k]['transfer']['H']
def M(k):return data[k]['transfer']['M']
def W(k):return 16-H(k)-M(k)
def part(v,key):
 z=defaultdict(list)
 for x in v:z[key(x)].append(x)
 return z
def avg(z):
 z=list(z)
 return mean(z) if z else None
def corr(x,y):
 if not x or len(set(x))<=1 or len(set(y))<=1:return None
 m,n=mean(x),mean(y)
 return sum((a-m)*(b-n) for a,b in zip(x,y))/math.sqrt(sum((a-m)**2 for a in x)*sum((b-n)**2 for b in y))
def quant(z,p):return sorted(z)[round((len(z)-1)*p)]
def pp(x):return 100*x/16
def ratio(x,y):return x/y if y else None
def stat(xs):
 return dict(n=len(xs),sum=sum(xs),mean=avg(xs),sd=st.stdev(xs) if len(xs)>=2 else None)
def clust(vals): # (cluster id, point value, weight) CR1 intercept-only
 if not vals:return None
 m=sum(x*w for _,x,w in vals)/sum(w for _,x,w in vals)
 infl=Counter()
 for g,x,w in vals:infl[g]+=(x-m)*w
 n=len(infl)
 se=math.sqrt(n/(n-1)*sum(z*z for z in infl.values()))/sum(w for _,_,w in vals) if n>1 else None
 return dict(n=len(vals),clusters=n,mean=m,ci95=[m-1.96*se,m+1.96*se] if se!=None else None)
def diff(records): # cluster, stratum, flag, outcome Y, weight, residualize Y & flag in each stratum
 if not records:return None
 den=num=0;terms=[];covered=0;ns=0
 for ss in part(records,lambda r:r[1]).values():
  w=sum(r[-1] for r in ss)
  a=sum(wi*x for g,s,x,y,wi in ss)/w
  if a<=0 or a>=1 or len(set(x for g,s,x,y,wi in ss))==1:continue
  b=sum(wi*y for g,s,x,y,wi in ss)/w
  ns+=1
  for g,s,x,y,wi in ss:
   xx=wi*(x-a)**2;xy=wi*(x-a)*(y-b)
   den+=xx;num+=xy;terms.append((g,xx,xy));covered+=wi
 if not den:return None
 beta=num/den;adj=Counter()
 for g,xx,xy in terms:adj[g]+=(xy-beta*xx)/den
 n=len(adj)
 se=math.sqrt(sum(v*v for v in adj.values())*n/(n-1)) if n>1 else None
 return dict(n=len(terms),clusters=n,strata=ns,covered_weight=covered,delta_pp=beta,ci95=[beta-1.96*se,beta+1.96*se] if se!=None else None)
def keyname(k):return '.'.join(k[:3])
cells=part([k for k in data if k[1]!='Cold'],keyname)
def basic(ks):
 s=[k for k in ks if 'transfer' in data[k]]
 A=[k for k in s if H(k)<9]
 return dict(n=len(ks),scored=len(s),H=sum(map(H,s)),W=sum(map(W,s)),M=sum(map(M,s)),pass9=len(s)-len(A),zero=sum(H(k)==0 for k in s),misses=sum(16-H(k) for k in s),miss_on_fail=sum(16-H(k) for k in A),H_pct=avg(pp(H(k)) for k in s))
def contrast(j,t,a,b='N',subset=None):
 ix=sorted(set(col(j,t,a))&set(col(j,t,b)))
 if subset is not None:ix=[i for i in ix if i in subset]
 return [((j,t,a,i),(j,t,b,i)) for i in ix]
def dsum(kp):
 if not kp:return {}
 dh=[H(a)-H(b) for a,b in kp]
 return dict(n=len(kp),H=sum(dh),W=sum(W(a)-W(b) for a,b in kp),M=sum(M(a)-M(b) for a,b in kp),
  plus=sum(v>0 for v in dh),minus=sum(v<0 for v in dh),equal=dh.count(0),
  pos_mass=sum(max(x,0) for x in dh),neg_mass=sum(min(x,0) for x in dh),
  pos_top3=sum(sorted([max(x,0) for x in dh],reverse=True)[:3]),
  pct=clust([(group[a[-1]],pp(H(a)-H(b)),1) for a,b in kp]),
  pass_changes=Counter('%d%d'%(H(b)>=9,H(a)>=9) for a,b in kp),
  same_text=sum(view(a)==view(b) for a,b in kp))
def qtable(ks):
 return dict(all=basic(ks),bins={l:basic(v) for l,v in part(ks,lambda k:binC(k[-1])).items()})
def dtable(kp):
 return dict(all=dsum(kp),bins={l:dsum(v) for l,v in part(kp,lambda z:binC(z[0][-1])).items()},no_discovery=dsum([(a,b) for a,b in kp if group[a[-1]] not in disc]))
def base(i):return (hist,'Cold','N',i)
def same(k):return data[k]['same']['H']
def flow(ks):
 out={}
 ks=[k for k in ks if 'same' in data[k]]
 for label,fn,fn0 in [('same_transfer',same,H),('cold_post',lambda k:cold(k[-1]),H),('same0_same1',lambda k:same(base(k[-1])),same)]:
  z={}
  for tag,v in sorted(part(ks,lambda k:'%d%d'%(fn(k)>=9,fn0(k)>=9)).items()):
   z[tag]=dict(basic(v),first=sum(fn(k) for k in v),second=sum(fn0(k) for k in v),first0=sum(fn(k)==0 for k in v),second0=sum(fn0(k)==0 for k in v))
  out[label]=z
 for b,v in [('all',ks),('cold18',[k for k in ks if binC(k[-1])==1])]:
  out['same_predicts_'+b]=diff([(group[k[-1]],cold(k[-1]),int(same(k)>=9),pp(H(k)),1) for k in v])
 return out
def check():
 assert len(rows)==len(data)==2877
 for f,h in read('freeze.json').items():assert sha(f)==h,f
 for k,r in data.items():
  if 'turns'in r:
   assert len(r['student_tokens'])==len(r['turns'][2::2]) and all(t==('S' if n%2==0 else 'T') for n,(t,_) in enumerate(view(k)))
   assert r['problem']==data[hist,'TR','N',k[-1]]['problem']
  for kind in ('same','transfer'):
   if kind in r:
    v=r[kind];assert len(v['lengths'])==16 and 0<=v['H']<=16-v['M']
    masks=[l for p,l in zip(v.get('group',v.get('outcomes')),v['lengths']) if p in (-1,'M')]
    assert len(masks)==v['M']
 for j,t,d in [(fast,'TR',read(opt/'live_fast_summary/gate.json')),(old,'TR',read(opt/'check_live_summary/gate.json')),(new,'TR',meta('tr_disentangle')),(new,'E',meta('eduardo4b'))]:
  for a,z in d['arms'].items():
   ix=d.get('source_order',ids['e_indices' if t=='E' else 's_indices' if a=='S' else 'indices'])
   assert set(ix)==set(col(j,t,a))
   assert [live(j,t,a,i) for i in ix]==z['source_hits']
   assert sum(M((j,t,a,i)) for i in ix)==z['malformed']
