"""One-sided joint conditional test using all three blocks; no model calls."""
from functools import lru_cache
from math import comb
from pathlib import Path
import argparse, csv, json, sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import power
from power import check


@lru_cache(maxsize=256, typed=True)
def weights(t,n=16,cap=12):
    """Numbers of labeled allocations for each possible post count b."""
    check(all(type(v) is int for v in (n,t,cap)) and 1<=n<=64 and
          0<=cap<=n and 0<=t<=2*n+cap, 'invalid support')
    return tuple(comb(n,b)*sum(comb(n,s)*comb(n,t-b-s) for s in range(cap+1)
                    if 0<=t-b-s<=n) for b in range(n+1))


def convolve(totals,n=16,cap=12):
    check(len(totals)>0,'empty')
    counts=[1]
    for t in totals:
        res=[0]*(len(counts)+n)
        for b,w in enumerate(weights(t,n,cap)):
            if w:
                for k,h in enumerate(counts):
                    res[k+b]+=h*w
        counts=res
    return counts


def cutoff(counts):
    """Least count whose inclusive upper tail is at most 1/20."""
    mass=sum(counts)
    check(mass>0,'zero mass')
    tail=0
    for j in range(len(counts)-1,-1,-1):
        tail+=counts[j]
        if 20*tail>mass:
            return j+1
    raise AssertionError('missing cutoff')


def rate(counts,critical,u,v):
    """Exact coefficient tilting, division to float only for reporting."""
    check(0<=critical<=len(counts) and u>=1 and v>=1,'invalid tilt')
    # Homogeneous Horner evaluation, starting at highest degree.
    def eval_at(coeffs):
        result=0
        scale=1
        for c in reversed(coeffs):
            result=result*u+c*scale
            scale*=v
        return result
    num=eval_at(counts[critical:])*u**critical
    return num/eval_at(counts)


def analyze(rows,n=16,cap=12):
    """Rows have a unique uid followed by observed screen, pre and post hits."""
    ids=set()
    totals=[]
    pre=post=0
    for uid,s,a,b in rows:
        check(isinstance(uid,str) and uid.strip() and uid not in ids,'duplicate or blank uid')
        ids.add(uid)
        check(all(type(k) is int for k in (s,a,b)) and
              0<=s<=cap and 0<=a<=n and 0<=b<=n,'invalid count or screen')
        totals.append(s+a+b)
        pre+=a
        post+=b
    law=convolve(totals,n,cap)
    c=cutoff(law)
    check(law[post]>0 and (post>=c)==(20*sum(law[post:])<=sum(law)),'inconsistent tail')
    out=dict(items=len(ids), screen_max=cap, trials_per_block=n,
             separate_raw_pp=100*(post-pre)/(n*len(ids)), post_hits=post,
             p_growth=sum(law[post:])/sum(law), reject_at_005=post>=c,
             critical_post_hits=c if c<len(law) and sum(law[c:]) else None,
             rates={str(u/v):rate(law,c,u,v) for u,v in power.RATIOS})
    return out


def archive():
    frozen=(HERE.parent/'external/roster/frozen.txt').read_text().splitlines()
    with (HERE/'marks.csv').open() as stream:
        data={(row['size'],row['uid']):row['marks'] for row in csv.DictReader(stream)}
    result={}
    for m,w,t in power.counts():
        rows=[]
        start=48*(w-1)
        for uid in frozen:
            bits=data[m,uid]
            s,a,b=[bits[j:j+16].count('1') for j in range(start,start+48,16)]
            if s<=12:
                rows.append((uid,s,a,b))
        check(t.tolist()==[sum(r[1:]) for r in rows], 'panel changed')
        result.setdefault(m,{})[str(w)]=analyze(rows)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--counts',type=Path,help='Accepted items only. CSV uid,screen,pre,post. Three blocks of 16, screen<=12.')
    args=parser.parse_args()
    if args.counts:
        with args.counts.open() as f:
            r=csv.reader(f)
            check(next(r,None)==['uid','screen','pre','post'],'incorrect schema')
            d=analyze([(uid,int(s),int(a),int(b)) for uid,s,a,b in r])
    else:
        d=archive()
        path=HERE/'joint.json'
        if path.exists():
            check(d==json.loads(path.read_text()),'joint result differs')
        else:
            with path.open('x') as f:
                json.dump(d,f,indent=2,allow_nan=False)
                f.write('\n')
    print(json.dumps(d,indent=2,allow_nan=False))
