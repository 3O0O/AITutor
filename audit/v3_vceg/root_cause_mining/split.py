from metrics import *
from functools import lru_cache
@lru_cache(None)
def half(h):
 return {x:comb(h,x)*comb(16-h,8-x)/comb(16,8) for x in range(max(0,h-8),min(8,h)+1)}
def single(ks):
 ks=[k for k in ks if 'transfer'in data[k]]
 d=Counter();ab=Counter()
 for k in ks:
  h=H(k)
  for x,p in half(h).items():d[str(int(x>=5))+str(int(h-x>=5))]+=p
  if k[0]!=hist:
   x=data[k]['transfer']['outcomes'][:8].count('H')
   ab[str(int(x>=5))+str(int(h-x>=5))]+=1
 return dict(n=len(ks),random_expected=d,ordered_observed=ab,discordance=ratio(d['10']+d['01'],len(ks)))
@lru_cache(None)
def joint(p,n):
 q=16-p-n
 z=Counter()
 for a in range(min(8,p)+1):
  for b in range(min(n,8-a)+1):z[a-b]+=comb(p,a)*comb(n,b)*comb(q,8-a-b)/comb(16,8)
 assert abs(sum(z.values())-1)<1e-10
 return z
def split(kp,mode):
 ct=Counter()
 for a,b in kp:
  x,y=[data[k]['transfer']['outcomes'] for k in (a,b)]
  d=H(a)-H(b)
  if mode=='paired':
   dd=[int(u=='H')-int(v=='H') for u,v in zip(x,y)]
   for u,w in joint(dd.count(1),dd.count(-1)).items():ct[u,d-u]+=w
  if mode=='independent':
   for u,p in half(H(a)).items():
    for v,q in half(H(b)).items():ct[u-v,d-u+v]+=p*q
  if mode=='ordered':
   u=x[:8].count('H')-y[:8].count('H')
   ct[u,d-u]+=1
 m=len(kp)
 def m0(f):return sum(w*f(x,y) for (x,y),w in ct.items())/m
 def sig(x):return '+' if x>0 else '-' if x<0 else '0'
 tab=Counter()
 for (x,y),w in ct.items():tab[sig(x)+sig(y)]+=w
 ex=m0(lambda x,y:x);ey=m0(lambda x,y:y)
 vx=m0(lambda x,y:(x-ex)**2);vy=m0(lambda x,y:(y-ey)**2)
 def chooser(tie):return m0(lambda x,y:(1 if x>0 else tie if x==0 else 0)*y)*12.5
 return dict(n=m,table=tab,replicate_positive=ratio(tab['++'],sum(w for (x,y),w in ct.items() if x>0)),strict_same=ratio(tab['++']+tab['--'],m),opposite=ratio(tab['+-']+tab['-+'],m),any_tie=sum(w for k,w in tab.items() if '0' in k)/m,
  corr=ratio(m0(lambda x,y:(x-ex)*(y-ey)),math.sqrt(vx*vy)),half1_pp=ex*12.5,half2_pp=ey*12.5,first_winner_training=m0(lambda x,y:max(x,0))*12.5,second_gain_over_N=chooser(0),gain_over_fixed_random_tie=chooser(.5)-max(0,ey*12.5),gain_over_fixed_tieN=chooser(0)-max(0,ey*12.5),expected_in_sample_16=max(0,m0(lambda x,y:max(x+y,0))*6.25))
res=dict(single={p:single(v) for p,v in cells.items()},contrasts={})
res['single']['cold']=single(colkeys(hist,'Cold','N'))
for j,t,arms in [(fast,'TR','FG'),(old,'TR','PC'),(new,'TR','BURCS'),(new,'E','BR')]:
 for a in arms:
  z={}
  kp=contrast(j,t,a)
  for key,pp0 in [('all',kp),('mid',[v for v in kp if binC(v[0][-1])==1]),('0',[v for v in kp if not cold(v[0][-1])]),('upper',[v for v in kp if binC(v[0][-1])==2]),('independent',[v for v in kp if group[v[0][-1]] not in disc])]:
   if pp0:z[key]={m:split(pp0,m) for m in ['paired','ordered','independent']}
  res['contrasts'][j+t+a]=z
save('split.json',res)
