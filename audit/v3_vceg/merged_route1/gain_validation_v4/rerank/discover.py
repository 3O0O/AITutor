"""Score policies and lock exactly two comparisons on 192 development questions."""
import csv
from itertools import product
import json
from math import comb
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from extract import D, EXT, MODELS, KEYS, MONITORS, ensure, verify_pins, freeze

POL = np.array(list(product(range(len(KEYS)),repeat=2)),dtype=int)
SINGLE = POL[:,0]==POL[:,1]
FAMILIES = ['fixed','by_level']

def names(i):
    return [KEYS[j] for j in POL[i]]

def to_json(x):
    return (json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()

def sample(m, test=False):
    name = 'test' if test else 'discovery'
    with (D/(name+'.csv')).open() as f:
        rdr = csv.DictReader(f)
        ensure(rdr.fieldnames==MONITORS+KEYS,'column order')
        rows = list(rdr)
    ensure(len(rows)==2*(308 if test else 192),'archive length')
    sub = [r for r in rows if r['size']==m]
    uid = [r['uid'] for r in sub]
    dev = set((EXT/'roster/frozen.txt').read_text().splitlines())
    ok = set((EXT/'roster/eligible.txt').read_text().splitlines())
    ensure(len(uid)==len(set(uid))==len(rows)//2 and uid==sorted(uid),'uid')
    if test:
        ensure(not (set(uid)&dev) and len(set(uid)&ok)==273,'test split')
    else:
        ensure(set(uid)==dev,'discovery split')
    y = np.array([int(r['hits']) for r in sub])
    counts = np.array([[int(r[k]) for k in KEYS] for r in sub])
    level = np.array([int(r['level']) for r in sub])
    dup = np.array([int(r['duplicates']) for r in sub])
    ensure(np.all((y>=0)&(y<=100)) and np.all((level>=1)&(level<=5)),'row')
    # A pair with two correct responses always yields one hit, a pair with none never does.
    ensure(np.all(counts>=(y*(y-1))[:,None]) and
           np.all(counts<=(9900-(100-y)*(99-y))[:,None]), 'projection range')
    return dict(uid=uid,p=y/100,q=counts/9900,low=level<=3,duplicates=dup,
                eligible=np.array([u in ok for u in uid]))

def gain(x,y):
    return (y-x)/np.where(y>x,1-x,1.)

def binom(n,p):
    p = np.asarray(p)[...,None]
    k = np.arange(n+1)
    return np.array([comb(n,i) for i in range(n+1)])*p**k*(1-p)**(n-k)

def mean_gain(p,q,n):
    if n is None:
        return gain(p[:,None],q)
    x = np.arange(n+1)/n
    table = gain(x[:,None],x[None,:])
    score_given_post = (binom(n,p)[:,:,None]*table).sum(axis=1)
    return (score_given_post[:,None,:]*binom(n,q)).sum(axis=-1)

def values(data,n=16):
    p,q = data['p'],data['q']
    return np.stack([q-p[:,None],mean_gain(p,q,n)],axis=-1)*100

def policy_means(data):
    vals = values(data)
    low = data['low']
    z = vals[low].sum(axis=0)[POL[:,0]]+vals[~low].sum(axis=0)[POL[:,1]]
    return np.round(z/len(low),12)

def candidates(z,family):
    i,j = np.triu_indices(len(z),k=1)
    keep = (SINGLE[i]&SINGLE[j])==(family=='fixed')
    i,j = i[keep],j[keep]
    raw = z[i,0]-z[j,0]
    a,b = np.where(raw>=0,i,j),np.where(raw>=0,j,i)
    dx = np.round(z[a,0]-z[b,0],12)
    dg = np.round(z[b,1]-z[a,1],12)
    use = (dx>0)
    ix = np.lexsort((b,a,-dg,-dx,-np.minimum(dx,dg),~use))[0]
    ensure(use[ix], 'no raw contrast')
    gap = np.minimum(dx,dg)
    stats = dict(pairs=len(i), reverse=int(sum(gap>0)), both_point25=int(sum(gap>=.25)),
                 zeros=int(sum((dx==0)|(dg==0))))
    return stats, (float(gap[ix]),float(dx[ix]),float(dg[ix]),int(a[ix]),int(b[ix]))

def winners(z,family):
    subset = SINGLE if family=='fixed' else np.ones_like(SINGLE)
    ia,ib = np.argmax(np.where(subset[:,None],z,-np.inf),axis=0)
    return dict(best_raw=names(ia),best_eq=names(ib),raw_and_eq_best_raw=z[ia].tolist(),
                raw_and_eq_best_eq=z[ib].tolist())

def discover():
    verify_pins('design.sha256')
    pool = {f:[] for f in FAMILIES}
    report = {}
    for m in MODELS:
        data = sample(m)
        z = policy_means(data)
        report[m] = {}
        for f in FAMILIES:
            stats,(margin,x,g,a,b) = candidates(z,f)
            report[m][f] = dict(candidates=stats,top=winners(z,f))
            pool[f].append((margin,x,g,-MODELS.index(m),a,b,m))
    picks = {}
    for f in FAMILIES:
        margin,x,g,_,a,b,m = max(pool[f])
        picks[f] = dict(model=m,A=names(a),B=names(b),raw_A_minus_B=x,
                        eq_B_minus_A=g,margin=margin,reversal=margin>0)
    return dict(dev=report,locked=picks)

if __name__=='__main__':
    result = discover()
    freeze('locked.json',to_json(result))
    print(json.dumps(result['locked'],indent=2))
