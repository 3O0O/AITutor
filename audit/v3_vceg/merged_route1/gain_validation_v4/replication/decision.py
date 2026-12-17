"""Conditional exact test for average raw accuracy growth at equal draw counts.

Default: replay the label experiment. --counts: CSV of accepted items only, with columns
uid,n,pre,post,low,high. Bounds are inclusive admissible counts for the *scored* pre.
Use 0,n only for a screen independent of pre/post. Intersect constraints before use.
Assumes exchangeable labels within item and independently randomized partitions by item.
"""
from collections import Counter
from functools import lru_cache
from math import comb
from pathlib import Path
import csv, json, sys, argparse, runpy
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from paired import check, load, rounded
SEED=526031
REPS=10000
NAMES=('reuse_ignore_screen','reuse_condition_screen','separate')
@lru_cache(maxsize=5000)
def polynomial(n,total,lo,hi,multiplicity):
    """PGF of sum of pre counts, grouped by identical conditional distribution."""
    start=max(lo,total-n)
    stop=min(hi,total)
    if start>stop: raise ValueError('unattainable allocation')
    if multiplicity==1:
        coeff=[comb(n,x)*comb(n,total-x) for x in range(start,stop+1)]
        p=np.array([x/sum(coeff) for x in coeff])
    else:
        _,a=polynomial(n,total,lo,hi,multiplicity//2)
        _,b=polynomial(n,total,lo,hi,multiplicity-multiplicity//2)
        p=np.convolve(a,b)
    return start*multiplicity,p

def tails(n,groups,pre):
    law=np.ones(1)
    start=0
    # Each one-step increase in pre reduces the raw change by two hits.
    for (t,l,h),m in sorted(groups.items()):
        offset,p=polynomial(n,t,l,h,m)
        start+=offset
        if len(p)>1: law=np.convolve(law,p)
    i=pre-start
    mass=law.sum()
    check(0<=i<len(law) and abs(mass-1)<1e-10,'invalid distribution')
    pos=float(law[:i+1].sum()/mass)
    neg=float(law[i:].sum()/mass)
    return pos,min(1.,2*min(pos,neg)),len(law)

def test_counts(rows):
    check(len(rows)>0,'empty input')
    keys=set()
    groups=Counter()
    n=rows[0]['n']
    check(type(n) is int and 1<=n<=512,'invalid common n')
    a=b=0
    for r in rows:
        k=r['uid']
        check(type(k) is str and k.strip() and k not in keys,'missing or duplicate uid')
        keys.add(k)
        check(all(type(r[j]) is int for j in ['n','low','high','pre','post']),'integer counts only')
        x,y,lo,hi=r['pre'],r['post'],r['low'],r['high']
        check(r['n']==n and 0<=lo<=x<=hi<=n and 0<=y<=n,'incompatible screen or count')
        groups[(x+y,lo,hi)]+=1
        a+=x;b+=y
    pos,two,k=tails(n,groups,a)
    return dict(items=len(rows),n=n,raw_pp=100*(b-a)/(len(rows)*n),p_growth=pos,p_two_tail=two,
                possible_pre_totals=k,informative_items=sum(m for (s,l,h),m in groups.items() if max(s-n,l)<min(s,h)))

def pval(x,y,cap=16):
    check(len(x)==len(y)>0 and (cap==16 or max(x)<=cap),'ineligible pair')
    c=Counter((int(s),0,cap) for s in (x+y))
    return tails(16,c,int(x.sum()))

def contrast(s,a,b):
    ok=s<=12
    x,y,z=s[ok],a[ok],b[ok]
    return [pval(x,z)[0],pval(x,z,12)[0],pval(y,z)[0]]

def experiment(m,H):
    rng=np.random.default_rng([SEED,int(m)])
    values=[]
    for _ in range(REPS//200):
        s=rng.hypergeometric(H,100-H,16,size=(200,len(H)))
        a=rng.hypergeometric(H-s,84-H+s,16)
        b=rng.hypergeometric(H-s-a,68-H+s+a,16)
        values.extend(contrast(*r) for r in zip(s,a,b))
    P=np.array(values)
    check(P.shape==(REPS,3),'missing simulation')
    hits=P<=.05
    rates=hits.mean(0)
    return {name:dict(count=int(hits[:,j].sum()),rate=rounded(rates[j]),
                      mc_se=rounded((rates[j]*(1-rates[j])/REPS)**.5),
                      min_distance_to_cutoff=rounded(np.min(abs(P[:,j]-.05)))) for j,name in enumerate(NAMES)}

def main():
    data,frozen=load()
    dispersion=runpy.run_path(str(HERE.parent/'protocol/audit_draws.py'))['audit_dispersion']
    out=dict(seed=SEED,replicates=REPS,scope='Monte Carlo on fixed marks, not model calls',models={})
    for m,records in data.items():
        d=out['models'][m]={}
        for ids in (frozen,sorted(records)):
            X=np.array([list(records[i]['marks']) for i in ids],dtype=int)
            blocks=[]
            k=X[:,:96].reshape(len(X),6,16).sum(2)
            for s,a,b in [k[:,:3].T,k[:,3:].T]:
                p1,p2,n=pval(a,b)
                blocks.append(dict(unscreened_p_growth=p1,unscreened_two_tail=p2,
                    dispersion=dispersion(list(zip(a.tolist(),b.tolist()))),
                    selected=int((s<=12).sum()),p_growth_if_screened=dict(zip(NAMES,contrast(s,a,b)))))
            d[str(len(ids))]=blocks
            if len(ids)==192:
                d['stress']=experiment(m,X.sum(1))
        print(m,d,flush=True)
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group()
    group.add_argument('--counts',type=Path)
    group.add_argument('--write',action='store_true')
    opt=p.parse_args()
    if opt.counts:
        with opt.counts.open(encoding='utf-8-sig') as f:
            reader=csv.DictReader(f)
            check(reader.fieldnames==['uid','n','pre','post','low','high'],'wrong header')
            rows=[{k:v if k=='uid' else int(v) for k,v in r.items()} for r in reader]
        print(json.dumps(test_counts(rows),indent=2))
    else:
        path=HERE/'decisions.json'
        obj=main()
        if opt.write: path.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')
        else: check(json.loads(path.read_text())==obj,'decision replay differs')
