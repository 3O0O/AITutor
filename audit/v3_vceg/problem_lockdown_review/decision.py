from history import *
from math import comb
from functools import lru_cache
def interval(x):
 u=mean(x);se=(sum((v-u)**2 for v in x)/(len(x)*(len(x)-1)))**.5
 return [100*z for z in [u,u-1.96*se,u+1.96*se]]
@lru_cache(None)
def halves(n,p,m):
 k=n//2;r=[]
 for x in range(0,min(p,k)+1):
  for y in range(0,min(m,k-x)+1):
   v=comb(p,x)*comb(m,y)*comb(n-p-m,k-x-y)/comb(n,k)
   if v:r.append((x-y,p-m-x+y,v))
 assert abs(sum(z[-1] for z in r)-1)<1e-8
 return r
def compare_policies(xx):
 # each tuple = common source, arm A and B draws, signals
 na=len(xx);L=len(xx[0][1]);mid=L//2
 diff=[[int(u=='H')-int(v=='H') for u,v in zip(a,b)] for _,a,b,_ in xx]
 assert len({i for i,*_ in xx})==na and all(len(d)==L for d in diff)
 delta=[sum(q)/L for q in diff]
 x=mean([v.count('H')/L for _,v,w,z in xx]);y=mean([w.count('H')/L for _,v,w,z in xx])
 out=dict(n=na,A=100*x,B=100*y,policy={})
 for name in xx[0][3]:
  label=[]
  for _,a,b,f in xx:
   r,s=f[name]
   label.append(0 if r==None or s==None else int(r>s)-int(r<s))
  vs_A=[(t-1)*.5*d for t,d in zip(label,delta)]
  vs_B=[(t+1)*.5*d for t,d in zip(label,delta)]
  vs_A_default_A=[-d if t<0 else 0 for t,d in zip(label,delta)]
  pref=[t*d for t,d in zip(label,delta) if t]
  out['policy'][name]=dict(select_A=label.count(1),select_B=label.count(-1),ties=label.count(0),rate=100*(x+mean(vs_A)),vs_A=interval(vs_A),vs_B=interval(vs_B),vs_random=interval([.5*d*t for d,t in zip(delta,label)]),vs_A_tie_A=interval(vs_A_default_A),discordant=interval(pref) if len(pref)>1 else None)
 for scheme in ('paired_halves','first_half'):
  distributions=[halves(L,z.count(1),z.count(-1)) if scheme=='paired_halves' else [(sum(z[:mid]),sum(z[mid:]),1)] for z in diff]
  def vals(fn):return [sum(fn(q,r)*p for q,r,p in v) for v in distributions]
  def prob(fn):return mean(vals(fn))
  out[scheme]=dict(above_A=interval(vals(lambda q,r:(1 if q>0 else .5 if q==0 else 0)*r/mid-r/mid)),above_B=interval(vals(lambda q,r:(1 if q>0 else .5 if q==0 else 0)*r/mid)),same=prob(lambda q,r:q*r>0),opposite=prob(lambda q,r:q*r<0),tie=prob(lambda q,r:q*r==0))
 return out
def assemble_full():
 li=[]
 for i in sorted(c):
  x,y=c[i],n[i]
  f={name:tuple(None if flag(v)[label]=='?' else int(flag(v)[label] in vals) for v in [x,y]) for name,label,vals in [('original','Z','ST'),('rigorous','F','V'),('no_error','E','0')]}
  f['short']=tuple(-sum(z['student_tokens']) for z in (x,y))
  li.append((i,x['transfer']['outcomes'],y['transfer']['outcomes'],f))
 return {k:compare_policies([v for v in li if k=='all' or c[v[0]]['panel']==k]) for k in ('all','115424','115721')}
def assemble_local():
 g=read('answers.json')
 def sign(k,z,what):
  a,b,_,_=g[z]['ids'][k]; assert b!='-'
  if what=='short':return -jj[k][z]['len']
  if what=='repair':return jj[k][z]['repair']
  if what=='primary':return a=='C' if a!='X' else None
  if b=='X':return None
  return int(b in ('V','G')) if what=='numeric' else int(b=='V')
 out={}
 for d in (0,1):
  li=[]
  for k in sorted(jj):
   signals={name:tuple(sign(k,t,name) for t in 'FU') for name in ['repair','short','primary','numeric','rigorous']}
   li.append((k,*[[q[d] for q in jj[k][t]['draws']] for t in 'FU'],signals))
  out[['800','1600'][d]]=compare_policies(li)
 return out
if __name__=='__main__':save('decision.json',dict(full=assemble_full(),local=assemble_local()))
