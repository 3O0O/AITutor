"""Exploratory reanalysis of public test-time samples, never a fresh inference run."""
from collections import defaultdict,Counter
from pathlib import Path
from fractions import Fraction as F
from functools import lru_cache
from math import comb
import hashlib,csv,runpy,json,statistics,random
import numpy as np
root=Path(__file__).resolve().parents[1]
audit=runpy.run_path(str(root/'protocol/audit_draws.py'))
rule=audit['rule']
def check(cond):
    if not cond: raise ValueError('public data integrity')
def gain(a,b):
    return F(b-a,16-a if b>a else 16)
@lru_cache(None)
def expectation(s):
    w=lambda i:F(comb(16,i)*comb(16,s-i),comb(32,s))
    terms=[(w(i),gain(i,s-i),F(s-2*i,16)) for i in range(max(0,s-16),min(16,s)+1)]
    check(sum(t[0] for t in terms)==1 and sum(p*r for p,g,r in terms)==0)
    total=sum(p*g for p,g,r in terms)
    check(total==sum(p*(g+gain(s-i,i))/2 for i,(p,g,r) in enumerate(terms,max(0,s-16))))
    return float(total)
def row_values(a,b):
    vals=list(rule['values'](a,b))
    m,M=sorted((a,b))
    symmetric=F((M-m)*m,32*(16-m)) if m!=M else F()
    check(symmetric==(gain(a,b)+gain(b,a))/2)
    check(abs(float(symmetric)-vals[3])<1e-12)
    return vals
def analyze(records):
    pairs=[];rows=[];ndup=empty=caps=0
    for r in records:
        c=r['correct']
        check(len(c)==len(r['capped'])==32 and not (set(c+r['capped'])-{'0','1'}))
        a,b=c[:16].count('1'),c[16:].count('1')
        e,o=c[::2].count('1'),c[1::2].count('1')
        pairs.append((a,b))
        vals=row_values(a,b); odd=row_values(e,o)
        rows.append(vals+[expectation(a+b),odd[3],odd[0],(a+b)/32,a/16,b/16,odd[1],odd[2]])
        ndup+=int(r['duplicate_texts']);empty+=int(r['empty_texts']);caps+=r['capped'].count('1')
    n=len(rows)
    labels=['raw_pp','A_to_B','B_to_A','symmetric','k4_minus_k16','all_splits_expected','odd_even_symmetric',
        'odd_even_raw_pp','accuracy_pct','A_pct','B_pct','odd_to_even','even_to_odd']
    # Same resampling indices as confirm.py, respecting dependence within questions.
    x=np.array(rows,dtype=np.float64)*100
    rng=random.Random(4262)
    boot=np.concatenate([x[np.asarray([rng.choices(range(n),k=n) for _ in range(100)])].mean(axis=1) for _ in range(100)])
    lo,hi=np.sort(boot,axis=0)[[249,9749]]
    metrics={k:dict(mean=round(v,7),lo=round(l,7),hi=round(h,7)) for k,v,l,h in zip(labels,x.mean(0),lo,hi)}
    if n==192:
        prev=rule['analyze'](pairs)
        for dst,src in zip(labels[:5],list(prev)[:5]):
            for k in ('mean','lo','hi'):check(abs(metrics[dst][k]-prev[src][k])<1e-6)
    counts=Counter(a+b for a,b in pairs)
    groups=[]
    for low,high in ((0,0),(1,8),(9,16),(17,24),(25,31),(32,32)):
        ids=[i for i,(a,b) in enumerate(pairs) if low<=a+b<=high]
        if ids:groups.append(dict(range=[low,high],n=len(ids),conditional_mean=float(x[ids,5].mean()),contribution=float(x[ids,5].sum()/n)))
    return dict(n=n,metrics=metrics,dispersion=audit['audit_dispersion'](pairs),
        counts=dict(sorted(counts.items())),repeated_texts=ndup,empty_texts=empty,length_capped=caps,
        symmetric_positive=int(sum(v>0 for v in x[:,3])),conditional_by_total=groups)
def main():
    f=root/'external/public_labels.csv'
    check(hashlib.sha256(f.read_bytes()).hexdigest()=='7edc6121daa45f8d8f78c40672655f1de380139040719ea5703c3826e178a877')
    sets=defaultdict(dict)
    for r in csv.DictReader(f.open()):
        check(r['uid'] not in sets[r['panel']])
        sets[r['panel']][r['uid']]=r
    ids=(root/'external/roster/frozen.txt').read_bytes()
    check(hashlib.sha256(ids).hexdigest()=='5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9')
    check(sum(map(len,sets.values()))==683)
    panels={'Q35_frozen192':[sets['Q35_math500'][u] for u in ids.decode().splitlines()]}
    for k,s in sets.items():panels[k]=list(s.values())
    full={}
    for k,rr in panels.items():
        d=full[k]=analyze(rr)
        print(k,len(rr),*[f"{m['mean']:.3f}[{m['lo']:.3f},{m['hi']:.3f}]" for m in list(d['metrics'].values())[:7]],
              'p',d['dispersion']['two_sided_MC_p'],'accuracy',d['metrics']['accuracy_pct']['mean'],'repeated',d['repeated_texts'],'empty',d['empty_texts'])
    result=dict(public_reanalysis_only=True,ratings=21856,problems_by_model=683,
            note='Q35_frozen192 is a subset. Q25 groups share seeds across items. Item bootstrap conditional on observed samples and publisher grades.',
            panels=full,conditional_curve=[dict(s=s,expected=100*expectation(s)) for s in range(33)])
    (root/'results/public_32.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':main()
