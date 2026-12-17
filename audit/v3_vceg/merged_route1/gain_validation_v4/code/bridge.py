"""Exchangeability sensitivity analysis. No inference API or model is invoked."""
from fractions import Fraction as Q
from math import comb, log, log1p
from pathlib import Path
from functools import lru_cache
import csv, json

def hyper(n, s, k):
    for x in range(max(0, k+s-n), min(s,k)+1):
        yield x, Q(comb(s,x)*comb(n-s,k-x), comb(n,k))

@lru_cache(None)
def score(n, s):
    # E[g(X/n, (s-X)/n) | S=s] across balanced splits
    return sum(prob*Q(s-2*x, n-x if s>2*x else n) for x,prob in hyper(2*n,s,n))

def coefficients():
    # Choose a uniformly random 16-subset of 32 for the small split.
    return [(s,score(16,s),sum(w*score(8,k) for k,w in hyper(32,s,16))) for s in range(33)]

def kl_lower(observed, ma, size, block, alpha=0.05):
    # Fixed a priori independent clusters of size <= block, conditional sensitivity only.
    z=observed/ma
    t=block*log(1/alpha)/size
    lo,hi=0.,z
    for _ in range(80):
        p=(lo+hi)/2
        kl=z*log(z/p)+(1-z)*(log1p(-z)-log1p(-p))
        if kl>t: lo=p
        else: hi=p
    return ma*lo

def run(out, input_csv):
    co=coefficients()
    assert all((a==0)==(b==0) for s,a,b in co)
    ratios=[(a/b,s) for s,a,b in co if b>0]
    low,smin=min(ratios); high,smax=max(ratios)
    assert all(low*b<=a<=high*b for _,a,b in co)
    assert low==Q(2665,3671) and high==Q(15,7)
    cap=max(score(8,k) for k in range(17))
    assert cap==Q(7,16)
    result={'status':'MODEL_SENSITIVITY_ONLY_NO_NEW_DRAWS','ratio_bounds':[str(low),str(high)],
            'equality_at_total_correct':[smin,smax], 'scope':'exchangeable 32 responses per item; past 16 must represent a marginal',
            'interval_note':'Each confidence bound is conditional on its stated independent-cluster assumption, not simultaneous. No multiplicity or selection correction.'}
    with (out/'coefficients.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f); w.writerow(['total_out_of_32','full_16_16','subsample_8_8','full_over_subsample'])
        for s,a,b in co:w.writerow([s,str(a),str(b),str(a/b) if b else 'both_zero'])
    with input_csv.open() as f:
        rows=list(csv.DictReader(f))
    for name in ['cold_transfer','cold_same']:
        y=[score(8,int(r[name])) for r in rows]
        u=sum(y)/len(y)
        result[name]={'n':len(y),'mean_split_score_x100':100*float(u),
            'scaled_sample_summary_not_a_CI':[100*float(low*u),100*float(high*u)],
            'one_sided_95_lower_x100_by_assumed_max_cluster_size':{
                str(m):100*float(low)*kl_lower(float(u),float(cap),len(y),m) for m in (1,2,3,6,12,24)}}
    (out/'bridge.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]),Path(__file__).resolve().parents[1]/'archive/input/counts.csv')
