"""Frozen disjoint windows, exact conditional reallocation, and a randomization stress test.
Reads the released binary ratings only. No generation, grading, or external calls.
"""
from functools import lru_cache
from fractions import Fraction as F
from math import comb
from pathlib import Path
import hashlib, csv, json, sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
SEED=121617
B=20000
ROSTER='5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9'
MARKS='2c7a2a18d56ab02ffe67b2aa3c001c3e6524d2b9a6e4683cda1c12909912fd5c'
def check(ok,why):
    if not ok: raise ValueError(why)

def load():
    f=HERE/'marks.csv'
    uid=(ROOT/'external/roster/frozen.txt').read_bytes()
    check(hashlib.sha256(uid).hexdigest()==ROSTER and hashlib.sha256(f.read_bytes()).hexdigest()==MARKS,'data drift')
    frozen=uid.decode().splitlines()
    data={'8':{},'70':{}}
    with f.open() as handle:
        for row in csv.DictReader(handle):
            m, k, bits=row['size'],row['uid'],row['marks']
            check(k not in data[m] and len(bits)==100 and set(bits)<={'0','1'},k)
            data[m][k]=row
    a,b=data.values()
    check(len(set(frozen))==len(frozen)==192 and a.keys()==b.keys() and len(a)==500 and set(frozen)<=a.keys(),'IDs')
    check(all(a[i]['prompt_sha256']==b[i]['prompt_sha256'] for i in a),'prompt drift')
    return data,frozen

@lru_cache(None)
def urn(n,h,k):
    check(0<=h<=n and 0<=k<=n,'invalid population')
    return tuple((i,F(comb(h,i)*comb(n-h,k-i),comb(n,k))) for i in range(max(0,k+h-n),min(h,k)+1))

def g(a,b):
    return F(100*(b-a),16-a if b>a else 16)

@lru_cache(None)
def baseline(s,cut=16):
    sub=[(a,p) for a,p in urn(32,s,16) if a<=cut]
    if not sub: raise ValueError('zero probability screen')
    return sum(p*g(a,s-a) for a,p in sub)/sum(p for a,p in sub)

def small(a,b):
    return sum(p*F(100*(4*i-a),16-a if 4*i>a else 16) for i,p in urn(16,b,4))

def score(a,b):
    ab,ba=g(a,b),g(b,a)
    check((ab>0)==(b>a),'direction error')
    return [F(100*(b-a),16),ab,ba,(ab+ba)/2,(ab-ba)/2,ab-baseline(a+b),(small(a,b)+small(b,a)-ab-ba)/2]

FIELDS=('raw_pp','G','reverse','sym','half_diff','center','regroup')
GRID=np.array([[score(a,b) for b in range(17)] for a in range(17)],dtype=float)

def rounded(t):
    return round(float(t),8)

def describe(names,estimate,sim):
    lo,hi=np.quantile(sim,[.025,.975],axis=0)
    return {k:[rounded(x) for x in stats] for k,stats in zip(names,zip(estimate,lo,hi))}

def summary(X,names=FIELDS,weights=None):
    """Resample item IDs. If pooled over two screens both decisions stay together."""
    n=len(X)
    if weights is None: weights=np.ones(n)
    check(len(X)==len(weights) and np.min(weights)>=0 and np.sum(weights)>0,'weights')
    rng=np.random.default_rng(SEED)
    # Multinomial counts via the sampled items, chunked for memory bounds.
    buf=[]
    for _ in range(B//250):
        ids=rng.integers(n,size=(250,n))
        shift=np.arange(250)[:,None]*n
        w=np.bincount((ids+shift).ravel(),minlength=250*n).reshape(250,n)
        den=w@weights
        check(np.all(den>0),'empty resample')
        buf.append((w@X)/den[:,None])
    return describe(names,X.sum(axis=0)/weights.sum(),np.concatenate(buf))

def screened(s,a,b):
    v=GRID[s,b]
    h=GRID[a,b]
    residual=np.array([float(g(int(x),int(y))-baseline(int(x+y),12)) if x<=12 else 0 for x,y in zip(s,b)])
    return np.column_stack((v[:,0],h[:,0],v[:,0]-h[:,0],v[:,1],h[:,1],v[:,1]-h[:,1],
                            v[:,5],h[:,5],residual))
SEL=('reuse_raw','disjoint_raw','extra_raw','reuse_G','disjoint_G','extra_G','reuse_center','disjoint_center','reuse_conditional')

@lru_cache(None)
def subscore(n,h):
    return sum(p*baseline(s) for s,p in urn(n,h,32))

@lru_cache(None)
def exact(h):
    """100 fixed binary marks. S,A,B are three samples without replacement."""
    p0=F(0)
    tot=[F(0) for _ in SEL]
    for s,p in urn(100,h,16):
        if s>12:continue
        p0+=p
        d=subscore(84,h-s)
        for b,q in urn(84,h-s,16):
            r=g(s,b)
            diff=F(100*(b-s),16)
            for j,x in enumerate([diff,0,diff,r,d,r-d,r-baseline(s+b),0,r-baseline(s+b,12)]):
                tot[j]+=p*q*x
    check(tot[-1]==0 and tot[0]>=0, 'selective calibration')
    return (subscore(100,h),p0,*tot)

def simulation(H,nrep=B):
    # Given h, choose pre a and post b without replacement independently by item.
    # Sample their joint law using inverse CDF of the finite urn. No new answers.
    rng=np.random.default_rng(SEED)
    s=np.zeros((nrep,3))
    for h,count in zip(*np.unique(H,return_counts=True)):
        if h==0 or h==100:continue
        support=[(a,b,p*q) for a,p in urn(100,int(h),16) for b,q in urn(84,int(h)-a,16)]
        check(sum(p for _,_,p in support)==1,'bad pmf')
        cdf=np.cumsum([float(p) for _,_,p in support])
        cdf/=cdf[-1]
        check(np.all(np.diff(cdf)>=0), "invalid cdf")
        vals=np.array([GRID[a,b,[0,1,5]] for a,b,p in support])
        for i in range(0,nrep,1000):
            v=rng.random((min(1000,nrep-i),count))
            s[i:i+len(v)]+=vals[np.searchsorted(cdf,v,side='right')].sum(1)
    s/=len(H)
    means=s.mean(0)
    check(abs(means[1]-np.mean([float(exact(int(h))[0]) for h in H]))<.10,'MC sanity')
    return dict(reps=nrep, by_metric={k:dict(mean=rounded(t.mean()),pct95=list(map(rounded,np.quantile(t,[.025,.975]))),
                 count_at_least_2=int((t>=2-1e-10).sum()),p_at_least_2=rounded((t>=2-1e-10).mean())) for k,t in zip(['raw_pp','G','center'],s.T)},
                 G_at_least_2_raw_nonpositive=rounded(((s[:,1]>=2-1e-10)&(s[:,0]<=1e-10)).mean()))

def panel(rows):
    n=len(rows)
    labels=np.array([list(r['marks']) for r in rows],dtype=np.int64)
    H=labels.sum(1)
    K=labels[:,:96].reshape(n,6,16).sum(-1)
    v=[];extra=[];keep=[];blocks=[]
    for s,a,b in [K[:,:3].T,K[:,3:].T]:
        m=s<=12
        z=GRID[a,b]
        e=screened(s,a,b)
        v.append(z);extra.append(e*m[:,None]);keep.append(m.astype(float))
        blocks.append(dict(hits=dict(S=int(s.sum()),A=int(a.sum()),B=int(b.sum())),items=n,
            stats=summary(z),pass_n=int(m.sum()),screen=summary(e[m],SEL),
            one_miss=int(((a+b)==31).sum()),one_miss_sym_share=rounded(((a+b)==31).sum()*46.875/z[:,3].sum())))
    contrasts={}
    check(np.array_equal(v[0][:,0]>=2,v[0][:,1]>=2), 'n=16 masks')
    for j,key in [(1,'G'),(0,'raw_pp')]:
        mask=v[0][:,j]>=2
        x=v[0][mask];y=v[1][mask]
        contrasts[key]=dict(n=int(mask.sum()),first=summary(x),second=summary(y),
          difference=summary(y-x),second_at_least_2=int((y[:,j]>=2).sum()))
    X=np.array([exact(int(h)) for h in H],dtype=float)
    duplicates=np.array([int(r['duplicates']) for r in rows])
    both=(v[0]+v[1])/2
    return dict(n=n,correct=int(H.sum()),total=100*n,duplicate_texts=int(duplicates.sum()),duplicate_items=int((duplicates>0).sum()),
        null_extractions=sum(int(r['null_extractions']) for r in rows),blocks=blocks,paired=summary(both),second_minus_first=summary(v[1]-v[0]),
        omit_any_duplicate=summary(both[duplicates==0]),
        omit_any_missing=summary(both[[int(r['null_extractions'])==0 for r in rows]]),selected=contrasts,
        screened_pooled=summary(extra[0]+extra[1],SEL,keep[0]+keep[1]),
        randomized_100=summary(X[:,:1],['G']),expected_passing=rounded(X[:,1].sum()),
        screened_100=summary(X[:,2:],SEL,X[:,1]),simulation=simulation(H))

def run():
    data,frozen=load()
    out=dict(estimand='public fixed ratings, no fresh inference',seed=SEED,bootstrap=B,
             format='[estimate, percentile 2.5%, percentile 97.5%] over matched problem IDs, simulations separately named',
             marks_sha256=MARKS,roster_sha256=ROSTER,panels={})
    for m,rows in data.items():
        for uids in [frozen,sorted(rows)]:
            key=m+'B_'+str(len(uids))
            out['panels'][key]=d=panel([rows[k] for k in uids])
            print(key,d['paired'],d['screened_100'],d['simulation'],flush=True)
    return out

if __name__=='__main__':
    buf=json.dumps(run(),indent=2,allow_nan=False)+'\n'
    target=HERE/'result.json'
    if sys.argv[1:]==['--write']:
        target.write_text(buf)
    else: check(sys.argv[1:]==[] and json.loads(target.read_text())==json.loads(buf),'saved results changed')
