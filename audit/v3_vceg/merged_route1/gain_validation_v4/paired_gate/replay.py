"""Archived orientation checks and averaging over eligible lists. No external calls."""
from pathlib import Path
import csv, hashlib, json, sys, argparse
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import gain as core
N,CAP=16,12
CHECK='e66ccebdf49e8508878f414f87fa811776ddc911c1cb83e265d50ad43cef154c'

def data():
    path=HERE.parent/'archive/input/counts.csv'
    core.require(hashlib.sha256(path.read_bytes()).hexdigest()==CHECK,'input mismatch')
    panels={k:[] for k in ('316','424','721')}
    other=[]
    with path.open() as stream:
        for r in csv.DictReader(stream):
            for k,items in panels.items():
                if r[k+'_N']:
                    u,x,y=r['id'],int(r[k+'_N']),int(r['TR_transfer'])
                    items.append((u,x,y))
                    if k!='316':
                        other.append((u,x,int(r[k+'_C'])))
    main=sum(panels.values(),[])
    core.require([len(v) for v in panels.values()]==[96,120,120] and len(other)==240 and
                 [sum(r[j] for r in main) for j in [1,2]]==[3291,3366],'unexpected panel')
    return dict(N_TR=main,N_C=other,**panels)


def normalized(coeff):
    denom=sum(coeff)
    return np.array([c/denom for c in coeff])


def run_masks(rows,seed,runs=4096):
    stable=[r for r in rows if max(r[1:])<=CAP]
    crossing=[(u,min(x,y),max(x,y)) for u,x,y in rows if min(x,y)<=CAP<max(x,y)]
    laws={k:core.poly(stable,N,CAP,k) for k in core.KEYS}
    cached={key:(o,normalized(w)) for key,(o,w) in laws.items()}
    flip=np.random.default_rng(seed).integers(0,2,size=(runs,len(crossing)),dtype=np.int8)
    rates=np.zeros((runs,len(core.KEYS)))
    nearest={k:(float('inf'),None) for k in core.KEYS}
    cache={}
    truth=np.cumsum(cached['pair_screen'][1])
    for j,mask in enumerate(flip):
        forced=[r for r,keep in zip(crossing,mask) if keep]
        base=cached['pair_screen'][0]+sum(x for _,x,y in forced)
        for i,key in enumerate(core.KEYS):
            offset,vec=cached[key]
            if key=='pair_screen':
                offset=base
            else:
                for _,x,y in forced:
                    ck=(x,y,key)
                    if ck not in cache:
                        a,b=core.block(x,y,N,CAP if key.endswith('screen') else N,key.startswith('pair'))
                        cache[ck]=a,normalized(b)
                    a,b=cache[ck]
                    offset+=a
                    vec=np.convolve(vec,b)
            cum=np.cumsum(vec)
            core.require(abs(cum[-1]-1)<1e-11,'mass lost')
            q=int(np.searchsorted(cum,.05,side='right'))
            gap=min(abs(cum[q]-.05),abs(cum[q-1]-.05) if q else 1)
            boundary=offset+q-1
            if gap<1e-10:
                boundary=core.limit(core.poly(stable+forced,N,CAP,key))
            t=boundary-base
            rates[j,i]=0. if t<0 else min(1.,truth[min(t,len(truth)-1)])
            if gap<nearest[key][0]:
                nearest[key]=(gap,j)
    report={}
    for i,key in enumerate(core.KEYS):
        vals=rates[:,i]
        gap,j=nearest[key]
        subset=stable+[r for r,keep in zip(crossing,flip[j]) if keep]
        a=core.audit(subset)['tests'][key]['false_rejection']
        core.require(abs(a-vals[j])<1e-11,'cutoff check failed')
        report[key]=dict(mean=float(vals.mean()),se=float(vals.std(ddof=1)/np.sqrt(runs)),
                         middle_95=np.quantile(vals,[.025,.975]).tolist(),
                         nearest=dict(mask=j,gap=float(gap),exact_rate=a))
    return dict(seed=seed,masks=runs,stable=len(stable),crossing=len(crossing),tests=report)


def result(full):
    out={}
    for name,rows in data().items():
        res={'N_first':core.audit(rows),'reversed':core.audit([(u,y,x) for u,x,y in rows]),
             'unfiltered':core.audit(rows,cap=16)}
        if full and name in ['N_TR','N_C']:
            res['marginal']=run_masks(rows,40521+(name=='N_C'))
        out[name]=res
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--record',action='store_true')
    p.add_argument('--quick',action='store_true')
    args=p.parse_args()
    out=result(not args.quick)
    for k,v in out.items():
        for name,r in v.items():
            print(k,name,*([r['accepted'],r['fixed'],r['informative'],r['observed_pp'],r['forced_pp']] if name!='marginal' else []),
                  [round(a.get('false_rejection',a.get('mean'))*100,3) for a in r['tests'].values()],
                  [round(a['stored_orientation_p'],6) for a in r['tests'].values()] if name!='marginal' else [])
    path=HERE/'results.json'
    if args.record:
        core.require(not args.quick,'full required')
        with path.open('x') as f:
            json.dump(out,f,indent=2,allow_nan=False)
            f.write('\n')
        with (HERE/'example.csv').open('x',newline='') as f:
            writer=csv.writer(f,lineterminator="\n")
            writer.writerow(['uid','x','y'])
            writer.writerows(data()['N_TR'])
    else:
        saved=json.loads(path.read_text())
        if args.quick:
            for rec in saved.values():
                rec.pop('marginal',None)
        core.require(saved==out and core.load_csv(HERE/'example.csv')==data()['N_TR'],'snapshot mismatch')
