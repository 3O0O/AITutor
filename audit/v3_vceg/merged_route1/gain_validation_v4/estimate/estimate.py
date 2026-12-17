"""Exact post-screen effect estimates. No model calls, network, or RNG."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from fractions import Fraction as F
from functools import lru_cache
from hashlib import sha256
import json
from math import comb, sqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MANIFEST = '048a204de5eca835460232f056869817e2e85b49d9b882afc7747d289f02b9e5'
ONE = F(1)
DRIFT = (F(4,5), F(20,21), ONE, F(21,20), F(5,4))
METHODS = ('held', 'screen', 'pooled', 'rb', 'known_drift_rb')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def factor(n, k, odds):
    """Integer proportional to choose(n,k) * odds**k, for a common n."""
    return comb(n,k) * odds.numerator**k * odds.denominator**(n-k)


def validate(ns, na, nb, lo, hi, drift):
    check(all(type(x) is int and 1 <= x <= 512 for x in (ns,na,nb)), 'trial counts')
    check(type(lo) is type(hi) is int and 0 <= lo <= hi <= ns, 'bounds')
    check(isinstance(drift, F) and drift > 0, 'odds must be a positive Fraction')


@lru_cache(maxsize=8192, typed=True)
def baseline(k, ns, na, lo, hi, drift=ONE):
    """Expected held-out rate given S+A=k, lo<=S<=hi; screen vs A odds drift."""
    validate(ns,na,1,lo,hi,drift)
    check(type(k) is int and lo <= k <= hi+na, 'infeasible total')
    mass = numerator = 0
    for s in range(max(lo,k-na), min(k,hi)+1):
        w = factor(ns,s,drift) * comb(na,k-s)
        mass += w
        numerator += w*(k-s)
    return F(numerator, mass*na)


def estimates(s,a,b,ns,na,nb,lo,hi,drift=ONE):
    validate(ns,na,nb,lo,hi,drift)
    check(all(type(x) is int for x in (s,a,b)) and
          lo <= s <= hi and 0 <= a <= na and 0 <= b <= nb, 'counts or eligibility')
    bases = [F(a,na),F(s,ns),F(s+a,ns+na),
             baseline(s+a,ns,na,lo,hi),baseline(s+a,ns,na,lo,hi,drift)]
    return tuple(F(b,nb)-x for x in bases)


@lru_cache(maxsize=2048, typed=True)
def moments(t, ns, na, nb, lo, hi, drift=ONE, post=ONE):
    """Exact conditional means/variances of each contrast at fixed total and gate."""
    validate(ns,na,nb,lo,hi,drift)
    check(type(t) is int and lo <= t <= hi+na+nb, 'three-way total')
    check(isinstance(post,F) and post > 0,'invalid post odds ratio')
    mass = 0
    m = [F()] * len(METHODS)
    sq = m.copy()
    loss = F()
    for s in range(lo,hi+1):
        for a in range(max(0,t-s-nb), min(na,t-s)+1):
            b = t-s-a
            w = factor(ns,s,drift) * comb(na,a) * factor(nb,b,post)
            obs = estimates(s,a,b,ns,na,nb,lo,hi,drift)
            mass += w
            for j,v in enumerate(obs):
                m[j] += w*v
                sq[j] += w*v*v
            loss += w*(obs[0]-obs[-1])**2
    avg = tuple(x/mass for x in m)
    var = tuple(x/mass-y*y for x,y in zip(sq,avg))
    check(avg[0]==avg[-1] and var[0]-var[-1]==loss/mass, 'projection identity')
    if post == 1:
        check(avg[0]==0, 'null drift')
    return tuple(zip(avg,var))


def label(x):
    return round(float(x),10)


def observed(rows):
    """Each row is uid,s,a,b,ns,na,nb,low,high for one accepted item."""
    ids = set()
    sums = [F()] * (len(METHODS)-1)
    bounds = [F(),F()]
    for uid,s,a,b,ns,na,nb,lo,hi in rows:
        check(type(uid) is str and uid.strip()==uid and uid and uid not in ids, 'item id')
        ids.add(uid)
        v = estimates(s,a,b,ns,na,nb,lo,hi)
        for j,x in enumerate(v[:-1]):
            sums[j] += x
        for j,d in enumerate((DRIFT[0], DRIFT[-1])):
            bounds[j] += F(b,nb)-baseline(s+a,ns,na,lo,hi,d)
    check(len(ids)>0, 'no eligible items')
    n = len(ids)
    check(bounds[0] <= sums[3] <= bounds[1], 'nonmonotone drift')
    return dict(items=n, gain_pp={key:label(100*x/n) for key,x in zip(METHODS,sums)},
                rb_drift_sensitivity_pp=[label(100*x/n) for x in bounds])


def aggregate(totals, ns, na, nb, lo, hi, drift=ONE, post=ONE):
    n = len(totals)
    check(n>0, 'empty data')
    first, second = [F()]*len(METHODS), [F()]*len(METHODS)
    for t,count in Counter(totals).items():
        for j,(m,v) in enumerate(moments(t,ns,na,nb,lo,hi,drift,post)):
            first[j] += count*m
            second[j] += count*v
    results = {}
    for j,name in enumerate(METHODS):
        mu = first[j]*100/n
        var = second[j]*10000/n**2
        bias = (first[j]-first[0])*100/n
        results[name] = dict(mean_pp=label(mu),variance_pp2=label(var),sd_pp=label(sqrt(var)),
                             bias_vs_held_pp=label(bias),mse_pp2=label(var+bias**2))
    if second[0]>0:
        results['rb_variance_reduction_pct'] = label(100*(1-second[3]/second[0]))
        results['rb_mse_relative_to_held'] = label((second[3]+(first[3]-first[0])**2)/second[0])
    return results


def panels():
    manifest = (HERE/'design.sha256').read_bytes()
    check(sha256(manifest).hexdigest()==MANIFEST,'manifest changed')
    files = manifest.decode().splitlines()
    names = ['estimate/design.md','replication/marks.csv','external/public_labels.csv','external/roster/frozen.txt']
    for line,name in zip(files,names):
        check(line==sha256((ROOT/name).read_bytes()).hexdigest()+'  '+name, 'input drift '+name)
    roster = (ROOT/names[3]).read_text().splitlines()
    check(len(set(roster))==len(roster)==192,'roster')
    data = defaultdict(dict)
    for filename,tag,field,n in [(names[1],'size','marks',100),(names[2],'panel','correct',32)]:
        with (ROOT/filename).open() as fp:
            for r in csv.DictReader(fp):
                bits = r[field]
                group = data[r[tag]]
                check(r['uid'] not in group and len(bits)==n and set(bits)<={'0','1'}, 'labels')
                group[r['uid']] = bits
    check(len(data)==9 and sum(map(len,data.values()))==1683, 'missing panel')
    for name,group in sorted(data.items()):
        if name in ('8','70'):
            check(len(group)==500 and set(roster)<=group.keys(), 'roster mismatch')
            for i in range(2):
                yield 'Llama'+name+'_'+str(i+1),16,{u:group[u][48*i:48*i+48] for u in roster}
        else:
            yield name,8,group


def replay():
    out = {}
    for name,n,group in panels():
        rows = []
        for uid,bits in group.items():
            s,a,b = [part.count('1') for part in (bits[:16],bits[16:16+n],bits[16+n:])]
            if s <= 12:
                rows.append((uid,s,a,b,16,n,n,0,12))
        totals = [sum(r[1:4]) for r in rows]
        out[name] = dict(pool=len(group),block_sizes=[16,n,n],observed=observed(rows),
                         conditional={str(d):aggregate(totals,16,n,n,0,12,drift=d) for d in DRIFT},
                         conditional_post_5_over_4=aggregate(totals,16,n,n,0,12,post=F(5,4)))
    return out


def read_counts(stream):
    r = csv.reader(stream)
    check(next(r,None)==['uid','screen','pre','post','n_screen','n_pre','n_post','low','high'],'schema')
    rows = []
    for row in r:
        check(len(row)==9 and all(x.isascii() and x.isdigit() for x in row[1:]),'integer columns')
        rows.append((row[0],*map(int,row[1:])))
    return observed(rows)


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--counts', type=Path, help='Accepted items only. See README.md.')
    g.add_argument('--write', action='store_true', help='Create absent snapshot.')
    arg = p.parse_args()
    if arg.counts:
        with arg.counts.open(encoding='utf-8-sig',newline='') as f:
            print(json.dumps(read_counts(f),indent=2))
    else:
        result = replay()
        snapshot = HERE/'results.json'
        if arg.write:
            with snapshot.open('x') as f:
                f.write(json.dumps(result,indent=2,allow_nan=False)+'\n')
        else:
            check(json.loads(snapshot.read_text())==result,'result mismatch')
        print('Verified',len(result),'conditional panels')
