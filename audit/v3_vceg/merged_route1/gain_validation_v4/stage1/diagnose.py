"""Post-hoc descriptive localization. No filtering changes the main estimate."""
import csv, json, math, sys
from pathlib import Path
from collections import defaultdict,Counter
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).resolve().parent))
from public_analysis import root,check,gain,expectation,row_values,hashlib
def detail(rr):
    v=[r['correct'] for r in rr]
    pairs=[(t[:16].count('1'),t[16:].count('1')) for t in v]
    count=len(pairs)
    x=list(zip(*(row_values(a,b) for a,b in pairs)))
    return dict(n=count,first_hits=sum(a for a,b in pairs),second_hits=sum(b for a,b in pairs),
                rate_delta_pp=100*sum(x[0])/count,AtoB=100*sum(x[1])/count,BtoA=100*sum(x[2])/count,
                symmetric=100*sum(x[3])/count,all_splits=100*sum(expectation(a+b) for a,b in pairs)/count,
                k4_minus_16=100*sum(x[4])/count,capped=sum(r['capped'].count('1') for r in rr))
def drift(rr):
    # Exact two-sided tail under independent balanced repartitions by item.
    observed=abs(sum(r['correct'][16:].count('1')-r['correct'][:16].count('1') for r in rr))
    dist={0:1};denominator=1
    for r in rr:
        s=r['correct'].count('1')
        if s in (0,32):continue
        weights={s-2*i:math.comb(16,i)*math.comb(16,s-i) for i in range(max(0,s-16),min(16,s)+1)}
        updated=defaultdict(int)
        for q,w in dist.items():
            for delta,p in weights.items():updated[q+delta]+=w*p
        dist=updated;denominator*=math.comb(32,s)
    check(sum(dist.values())==denominator)
    return float(F(sum(w for q,w in dist.items() if abs(q)>=observed),denominator))
def main():
    f=root/'external/public_labels.csv'
    check(hashlib.sha256(f.read_bytes()).hexdigest()=='7edc6121daa45f8d8f78c40672655f1de380139040719ea5703c3826e178a877')
    by=defaultdict(dict)
    for r in csv.DictReader(f.open()): by[r['panel']][r['uid']]=r
    frozen=(root/'external/roster/frozen.txt').read_bytes()
    check(hashlib.sha256(frozen).hexdigest()=='5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9')
    by['Q35_frozen192']={u:by['Q35_math500'][u] for u in frozen.decode().splitlines()}
    result={}
    for label,index in by.items():
        rr=list(index.values())
        one=[r for r in rr if r['correct'].count('1')==31]
        d={'all':detail(rr),'two_sided_drift_p_unadjusted':drift(rr)}
        if one:
            d['exactly_one_error']=detail(one)
            d['one_error_AB']=dict(Counter(r['correct'].index('0')//16 for r in one))
            d['contribution_in_points']=len(one)*46.875/len(rr)
            d['share_symmetric']=d['contribution_in_points']/d['all']['symmetric']
        for key,part in [('omit_one_error',[r for r in rr if r not in one]),
                         ('omit_capped_items',[r for r in rr if '1' not in r['capped']]),
                         ('omit_repeated_items',[r for r in rr if int(r['duplicate_texts'])==0])]:
            if part:d[key]=detail(part)
        result[label]=d
    print(json.dumps(result['Q35_frozen192'],indent=2))
    (root/'results/diagnostic.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
