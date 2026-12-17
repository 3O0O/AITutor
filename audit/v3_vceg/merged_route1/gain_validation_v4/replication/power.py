"""Conditional positive controls, simulated counts only. No learning or inference runs."""
from collections import Counter
from functools import cache
from pathlib import Path
from math import comb
import csv, hashlib, json
import numpy as np

HERE = Path(__file__).resolve().parent
ROSTER = '5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9'
MARKS = '2c7a2a18d56ab02ffe67b2aa3c001c3e6524d2b9a6e4683cda1c12909912fd5c'
RATIOS = [(1,1),(5,4),(3,2),(2,1)]
SEED, REPS, ALPHA = 2605217, 2000, .05
METHODS = ('reuse_ignore_screen', 'reuse_condition_screen', 'separate')


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def counts():
    roster = HERE.parent/'external/roster/frozen.txt'
    marks = HERE/'marks.csv'
    check(hashlib.sha256(roster.read_bytes()).hexdigest() == ROSTER and
          hashlib.sha256(marks.read_bytes()).hexdigest() == MARKS, 'input drift')
    ids = roster.read_text().splitlines()
    check(len(set(ids)) == len(ids) == 192, 'roster')
    data = {'8': {}, '70': {}}
    with marks.open() as handle:
        for row in csv.DictReader(handle):
            rows = data[row['size']]
            bits = row['marks']
            check(row['uid'] not in rows and set(bits) <= {'0','1'} and len(bits)==100, 'marks')
            rows[row['uid']] = [bits[i:i+16].count('1') for i in range(0,96,16)]
    for model, rows in data.items():
        check(len(rows)==500 and set(ids)<=rows.keys(), 'missing observations')
        blocks = np.array([rows[i] for i in ids], dtype=int).reshape(192,2,3)
        for j in range(2):
            keep = blocks[:,j,0] <= 12
            yield model, j+1, blocks[keep,j,:].sum(axis=1)


@cache
def law(t, u, v):
    """Integer weights proportional to C(16,s) C(16,a) C(16,b) (u/v)^b."""
    check(0<=t<=44 and u>0 and v>0, 'impossible control')
    triples, weights = [], []
    for s in range(13):
        for a in range(17):
            b = t-s-a
            if 0<=b<=16:
                triples.append((s,a,b))
                weights.append(comb(16,s)*comb(16,a)*comb(16,b)*u**b*v**(16-b))
    return triples, weights


def sample(totals, ratio, rng, reps):
    draws = np.empty((reps,3,len(totals)), dtype=int)
    for t in np.unique(totals):
        columns = np.flatnonzero(totals==t)
        triples, weights = law(int(t), *ratio)
        cdf = np.cumsum(np.array(weights, dtype=float))
        cdf /= cdf[-1]
        ids = np.searchsorted(cdf, rng.random((reps,len(columns))), side='right')
        draws[:,:,columns] = np.array(triples)[ids].transpose(0,2,1)
    check((draws.sum(axis=1)==totals).all() and (draws[:,0]<=12).all(), 'bad allocations')
    return draws


@cache
def poly(total, cap, mult):
    low, high = max(0,total-16), min(cap,total)
    check(low<=high and mult>=1, 'invalid pair')
    if mult==1:
        p = np.array([comb(16,i)*comb(16,total-i) for i in range(low,high+1)], dtype=float)
        return p/p.sum()
    return np.convolve(poly(total,cap,mult//2),poly(total,cap,mult-mult//2))


def pvalue(x, b, cap):
    """Upper-tail test for growth is the lower tail of the sum of pre counts."""
    law0 = np.ones(1)
    threshold = int(x.sum())
    for t, mult in sorted(Counter((x+b).tolist()).items()):
        threshold -= mult*max(0,t-16)
        block = poly(t,cap,mult)
        if len(block)>1:
            law0 = np.convolve(law0,block)
    check(0<=threshold<len(law0) and abs(law0.sum()-1)<1e-10, 'invalid null')
    return float(law0[:threshold+1].sum()/law0.sum())


def cell(totals, ratio, model, window, reps=REPS):
    rng = np.random.default_rng([SEED, int(model), window, *ratio])
    x = sample(totals, ratio, rng, reps)
    ps = np.array([(pvalue(s,b,16),pvalue(s,b,12),pvalue(a,b,16)) for s,a,b in x])
    rejected = (ps<=ALPHA).astype(int)
    ans = {}
    for k, h in zip(METHODS, rejected.T):
        rate = h.mean()
        ans[k] = dict(rejections=int(h.sum()),rate=round(float(rate),8),
                      mc_se=round(float(np.sqrt(rate*(1-rate)/reps)),8))
    delta = rejected[:,1]-rejected[:,2]
    ans['calibrated_minus_separate'] = dict(
        rate_difference=round(float(delta.mean()),8),
        paired_mc_se=round(float(delta.std(ddof=1)/np.sqrt(reps)),8),
        only_calibrated=int((delta==1).sum()), only_separate=int((delta==-1).sum()))
    ans['min_distance_to_cutoff'] = float(np.min(abs(ps-ALPHA)))
    return ans


def run():
    out = dict(label='Simulated conditional odds multipliers, no tutoring. Fixed selected items and 48-mark totals.',
               alpha_one_sided=ALPHA, seed=SEED, replicates_per_cell=REPS,
               roster_sha256=ROSTER, marks_sha256=MARKS, models={})
    for m,w,t in counts():
        entry = dict(selected=len(t), by_total_0_to_44=np.bincount(t,minlength=45).tolist(), ratios={})
        for ratio in RATIOS:
            key = str(ratio[0]/ratio[1])
            stats = cell(t,ratio,m,w)
            entry['ratios'][key] = stats
            print(m,w,len(t),key,*[stats[k]['rate'] for k in METHODS],
                  stats['calibrated_minus_separate']['paired_mc_se'],flush=True)
        out['models'].setdefault(m,{})[str(w)] = entry
    return out


if __name__ == '__main__':
    output = HERE/'power.json'
    result = run()
    if output.exists():
        check(json.loads(output.read_text())==result,'result changed')
    else:
        with output.open('x') as stream:
            json.dump(result,stream,indent=2,allow_nan=False)
            stream.write('\n')
