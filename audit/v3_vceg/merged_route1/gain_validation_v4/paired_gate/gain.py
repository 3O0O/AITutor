"""One-sided audit for Y > X. Each X,Y is a whole classroom score.
Requires independent fair random assignment of pairs to X or Y, not inferred from counts.
"""
import argparse, csv, json
from math import comb, exp, fsum
from functools import lru_cache
from pathlib import Path

KEYS=('answer','answer_screen','pair','pair_screen')

def require(ok,msg):
    if not ok:
        raise ValueError(msg)


@lru_cache(maxsize=4096)
def block(x,y,n,cap,whole):
    """Offset, integer weights on X. A low X favors Y, conditional on X+Y."""
    if whole:
        a,b=sorted((x,y))
        require(a<=cap,'inadmissible pair')
        return (a,(1,)) if a==b or b>cap else (a,(1,)+(0,)*(b-a-1)+(1,))
    t=x+y
    lo,hi=max(t-n,0),min(t,cap)
    require(lo<=hi,'inadmissible sum')
    return lo,tuple(comb(n,i)*comb(n,t-i) for i in range(lo,hi+1))


def poly(rows,n,cap,key):
    offset,w=0,[1]
    for _,x,y in rows:
        a,v=block(x,y,n,cap if key.endswith('screen') else n,key.startswith('pair'))
        offset+=a
        if len(v)==1:
            continue  # constants cancel when normalizing
        res=[0]*(len(w)+len(v)-1)
        for i,c in enumerate(v):
            if c:
                for j,h in enumerate(w):
                    res[i+j]+=c*h
        w=res
    return offset,w


def limit(law):
    """Largest X total with inclusive probability <= 5%. May lie below support."""
    a,w=law
    denom,acc=sum(w),0
    for i,h in enumerate(w):
        acc+=h
        if 20*acc>denom:
            return a+i-1
    raise ValueError('empty law')


def tail(law,x):
    a,w=law
    return sum(w[:max(0,x-a+1)])/sum(w)


def audit(rows,n=16,cap=12):
    require(type(n) is int and type(cap) is int and 1<=n<=256 and 0<=cap<=n,'invalid design')
    ids=set()
    chosen=[]
    for uid,x,y in rows:
        require(type(uid) is str and uid.strip()==uid and uid and uid not in ids,'invalid ID')
        require(all(type(z) is int and 0<=z<=n for z in (x,y)),'invalid count')
        ids.add(uid)
        if x<=cap:
            chosen.append((uid,x,y))
    require(chosen,'no eligible pairs')
    laws={key:poly(chosen,n,cap,key) for key in KEYS}
    null=laws['pair_screen']
    X=sum(x for _,x,y in chosen)
    Y=sum(y for _,x,y in chosen)
    fixed=[y-x for _,x,y in chosen if y>cap]
    info=sum(x!=y and y<=cap for _,x,y in chosen)
    scale=100/(n*len(chosen))
    base,w=null
    require(2*base+len(w)-1==X+Y-sum(fixed),'center mismatch')
    tests={k:dict(critical_max_x=limit(law),false_rejection=tail(null,limit(law)),
                  stored_orientation_p=tail(law,X)) for k,law in laws.items()}
    power=[]
    m=sum(w)
    for theta in (0.,.025,.05,.1,.2):
        weights=[(c/m)*exp(-2*theta*i) for i,c in enumerate(w)]
        total=fsum(weights)
        delta=scale*fsum(c*(len(w)-1-2*i) for i,c in enumerate(weights))/total
        power.append(dict(theta=theta,expected_excess_pp=delta,
                 detect=fsum(weights[:max(0,limit(null)-base+1)])/total))
    return dict(input_pairs=len(ids),accepted=len(chosen),trials=n,cap=cap,
                fixed=len(fixed),informative=info,ties=len(chosen)-info-len(fixed),
                x_hits=X,y_hits=Y,observed_pp=(Y-X)*scale,forced_pp=sum(fixed)*scale,
                excess_pp=(Y-X-sum(fixed))*scale,tests=tests,positive_control=power)


def load_csv(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=csv.reader(f)
        require(next(rows,None)==['uid','x','y'],'expected uid,x,y')
        return [(u,int(x),int(y)) for u,x,y in rows]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('--n',type=int,default=16)
    p.add_argument('--cap',type=int,default=12)
    p.add_argument('--pair-randomization',action='store_true',required=True,
                   help='Acknowledge independent whole-pair flips as the reference design.')
    args=p.parse_args()
    print(json.dumps(audit(load_csv(args.csv),args.n,args.cap),indent=2,allow_nan=False))
