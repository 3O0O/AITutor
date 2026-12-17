"""Conditional archive target vs model-based extrapolation. No new inference."""
import csv,hashlib,json,sys
from fractions import Fraction as F
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'paired_gate'))
import replay
from gain import require

def contributions(x,y,n=16):
    require(all(type(v) is int for v in (x,y,n)) and n>1 and n%2==0 and
            0<=x<=n and 0<=y<=n,'bad counts')
    # h: variance of a uniformly picked classroom mean around the two-way archive mean
    # b: average within-class Bernoulli variance at empirical probabilities
    h=F((x-y)**2,4*n*n)
    b=F(x*(n-x)+y*(n-y),2*n*n)
    # u unbiased for latent within-class variance under conditional iid.
    u=b*n/(n-1)
    return h,b,u,2*h-u/n


def model(u,v):
    # At equal total cost, compare (v+u/k)*(c+k) at k=8 vs k=16.
    return dict(within=float(u),between=float(v),comparison=[
      dict(between_fraction=frac,break_even_cost=float(128*frac*v/u),
           ratio_8_vs_16={str(c):float(((frac*v+u/8)*(c+8))/((frac*v+u/16)*(c+16)))
                            for c in (0,1,4,8,16,32,64)})
      for frac in (0.,.25,.5,1.)]) if u>0 and v>=0 else None


def summarize(name,rows,groups):
    a={uid:contributions(x,y) for uid,x,y in rows}
    batches=[[a[k] for k in keys] for label,keys in groups if name=='N_TR' or label==name]
    require(len(a)==len(rows)==6*len(batches),'bad groups')
    h,b,u,v=[sum(c)/len(a) for c in zip(*a.values())]
    arr=np.asarray(batches,dtype=float).mean(axis=1)
    rng=np.random.default_rng(462181)
    reps=arr[rng.integers(len(arr),size=(20000,len(arr)))].mean(axis=1)
    out=dict(items=len(a),batches=len(batches),future_assumptions=model(u,v))
    for scheme,repl in [('without_replacement',0),('with_replacement',1)]:
        one=h+b/16*repl
        two=b/(16 if repl else 30)
        aa=reps[:,0]+reps[:,1]/16*repl
        bb=reps[:,1]/(16 if repl else 30)
        require(one>0 and np.all(aa>0),'singular')
        out[scheme]=dict(one16_mse=float(one),two8_mse=float(two),
                 mse_reduction_pct=float(100*(1-two/one)),
                 reduction_bootstrap_95=np.quantile(100*(1-bb/aa),[.025,.975]).tolist(),
                 one16_rmse_pp=100*float(one)**.5,two8_rmse_pp=100*float(two)**.5)
    # Additional comparator once both classroom records have already been generated.
    # A uniform sample of 16 out of 32 archive positions has Var = (b+h)/31.
    out['posthoc_pool']=dict(mse=float((b+h)/31),rmse_pp=100*float((b+h)/31)**.5,
                 stratified_reduction_pct=100*float(1-(b/30)/((b+h)/31)))
    return out


def produce():
    file=ROOT/'archive/input/groups.csv'
    require(hashlib.sha256(file.read_bytes()).hexdigest()=='91b9418a0a42c83f01627898263e88f0cf14eb5d94ead6731328830e25412f31','groups drift')
    with file.open() as f:
        r=csv.reader(f)
        next(r)
        groups=[(k,keys) for k,*keys in r]
    require(len({uid for k,keys in groups for uid in keys})==336,'duplicate groups')
    return {k:summarize(k,r,groups) for k,r in replay.data().items() if k!='N_C'}


if __name__=='__main__':
    result=produce()
    path=HERE/'results.json'
    if sys.argv[1:]==['--record']:
        with path.open('x') as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write('\n')
    else:
        require(json.loads(path.read_text())==result,'snapshot mismatch')
    for k,v in result.items():
        print(k,v['without_replacement'],v['with_replacement'],v['future_assumptions']['comparison'][-1])
