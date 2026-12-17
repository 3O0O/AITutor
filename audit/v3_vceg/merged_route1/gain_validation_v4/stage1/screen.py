"""Post-hoc stress test. Use only one of the two published E.1 conditions.
Draw a uniform question and a balanced 16:16 assignment, conditional on A<=12.
All reported conditional averages are ratios of finite sums, not means of ratios.
Compare two 8+8 subsplits after the same screening, without changing the retained mix.
"""
from collections import defaultdict
import csv,sys,math,json
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from public_analysis import root,check,hashlib,gain
def distrib(n,k,draw):
    return [(x,F(math.comb(k,x)*math.comb(n-k,draw-x),math.comb(n,draw)))
        for x in range(max(0,draw-(n-k)),min(draw,k)+1)]
def g8(a,b):return F(b-a,8-a if b>a else 8)
@lru_cache(None)
def item(s):
    w=raw16=eq16=held8=reuse8=F()
    for a,p in distrib(32,s,16):
        if a>12:continue
        b=s-a
        w+=p
        raw16+=p*F(b-a,16)
        eq16+=p*gain(a,b)
        # Screening sample A is unused in the held-out calculation.
        held8+=p*sum(r*g8(y,b-y) for y,r in distrib(16,b,8))
        # Same gate, but the first score reuses 8 observations in A.
        reuse8+=p*sum(q*r*g8(x,y) for x,q in distrib(16,a,8) for y,r in distrib(16,b,8))
    return w,raw16,eq16,held8,reuse8
def screen(rows):
    data=[r['correct'] for r in rows]
    kept=[t for t in data if t[:16].count('1')<=12]
    ab=[(t[:16].count('1'),t[16:].count('1')) for t in kept]
    wt,d,g,h,r=map(sum,zip(*(item(t.count('1')) for t in data)))
    check(wt>0)
    return dict(n=len(data),observed_kept=len(ab),observed_raw_pp=float(100*sum(F(b-a,16) for a,b in ab)/len(ab)),
       observed_forward=float(100*sum(gain(a,b) for a,b in ab)/len(ab)),
       accept_mass=float(wt/len(data)),conditional_raw16_pp=float(100*d/wt),conditional_eq16=float(100*g/wt),
       conditional_raw8_holdout_pp=0,conditional_raw8_reuse_pp=float(100*d/wt),
       conditional_eq8_holdout=float(100*h/wt),conditional_eq8_reuse=float(100*r/wt))
if __name__=='__main__':
    f=root/'external/public_labels.csv'
    check(hashlib.sha256(f.read_bytes()).hexdigest()=='7edc6121daa45f8d8f78c40672655f1de380139040719ea5703c3826e178a877')
    groups=defaultdict(list)
    for r in csv.DictReader(f.open()): groups[r['panel']].append(r)
    sel=set((root/'external/roster/frozen.txt').read_text().splitlines())
    groups['Q35_frozen192']=[r for r in groups['Q35_math500'] if r['uid'] in sel]
    check(len(groups['Q35_frozen192'])==192)
    out={k:screen(x) for k,x in groups.items()}
    print(json.dumps(out['Q35_frozen192'],indent=2));print(json.dumps(out['Q35_math500'],indent=2))
    (root/'results/screen.json').write_text(json.dumps(out,indent=2)+'\n')
