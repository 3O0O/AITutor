"""Evaluate only the two frozen directional hypotheses, plus labelled descriptive checks."""
import sys
from pathlib import Path
import json
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from discover import (D, FAMILIES, KEYS, MODELS, POL, SINGLE, binom, candidates,
                      discover, ensure, freeze, policy_means, sample, to_json,
                      values, verify_pins, winners)

def selected(d, a, b):
    j = np.array([[KEYS.index(k) for k in p] for p in [a,b]])
    idx = np.where(d['low'][:,None],j[:,0],j[:,1])
    return dict(d,q=np.take_along_axis(d['q'],idx,axis=1))

def contrast(v):
    return (v[:,0]-v[:,1])*np.array([1,-1])

def boot(z):
    rng = np.random.default_rng(121623)
    n = len(z)
    draws = np.concatenate([z[rng.integers(n,size=(250,n))].mean(axis=1) for _ in range(80)])
    return np.quantile(draws,[.025,.975],axis=0).T

def decision(dev, delta, ci):
    same = bool(dev and np.all(delta>0))
    return dict(point_reversal_repeated=same, substantive_replication=bool(
        same and np.all(delta>=.25) and np.all(ci[:,0]>0)))

def evaluate(d, pair):
    x = selected(d,pair['A'],pair['B'])
    v = values(x)
    z = contrast(v)
    ci = boot(z)
    summary = decision(pair['reversal'],z.mean(axis=0),ci)
    low = d['low']
    sensitivity = {}
    for label,mask in [('level_1_3',low),('level_4_5',~low),('eligible',d['eligible']),
                       ('no_text_duplicates',d['duplicates']==0)]:
        sensitivity[label] = dict(n=int(sum(mask)),gaps=z[mask].mean(axis=0).tolist(),
                                  contribution=(z[mask].sum(axis=0)/len(z)).tolist(),
                                  baseline=100*float(d['p'][mask].mean()))
    for j,label in enumerate(['raw','eq']):
        i = int(np.argmax(np.abs(z[:,j])))
        sensitivity['omit_max_'+label] = dict(uid=d['uid'][i],gaps=np.delete(z,i,axis=0).mean(axis=0).tolist(),
                                               omitted=z[i].tolist())
    for n in [4,8,32,None]:
        sensitivity[str(n or 'infinite')] = contrast(values(x,n)).mean(axis=0).tolist()
    w = binom(16,d['p'])[:,:13].sum(axis=1)
    sensitivity['independent_screen'] = dict(weight_sum=float(w.sum()),
                                             gaps=np.average(z,axis=0,weights=w).tolist())
    return dict(n=len(z),model=pair['model'],A=pair['A'],B=pair['B'],
                correct_pct=(x['q'].mean(axis=0)*100).tolist(),
                random_pct=float(100*x['p'].mean()),eq4=v[:,:,1].mean(axis=0).tolist(),
                raw_win_tie_loss=[int(np.sum(f(z[:,0],0))) for f in (np.greater,np.equal,np.less)],
                gaps=z.mean(axis=0).tolist(),ci95=ci.tolist(),**summary,sensitivity=sensitivity)

def describe(test, dev, f, locked):
    stats,_ = candidates(test,f)
    top = winners(test,f)
    ta = locked['top']['best_raw']
    tb = locked['top']['best_eq']
    def val(names):
        idx = np.where(np.all(POL==[KEYS.index(k) for k in names],axis=1))[0].item()
        return test[idx].tolist()
    i,j = np.triu_indices(len(test),k=1)
    mask = (SINGLE[i]&SINGLE[j])==(f=='fixed')
    i,j = i[mask],j[mask]
    dt = test[i]-test[j]
    dd = dev[i]-dev[j]
    rev = (dd[:,0]*dd[:,1]<0)
    again = (dt[:,0]*dt[:,1]<0)&(dt[:,0]*dd[:,0]>0)&rev
    return dict(candidates=stats,top=top,
                dev_top_raw_on_test=val(ta),dev_top_eq_on_test=val(tb),
                discovery_reversals=int(sum(rev)),retained_directionally=int(sum(again)),
                retained_both_point25=int(sum(again&(np.min(abs(dt),axis=1)>=.25))))

def rounded(x):
    if isinstance(x,float):return round(x,10)
    if isinstance(x,list):return [rounded(k) for k in x]
    if isinstance(x,dict):return {k:rounded(v) for k,v in x.items()}
    return x

def validate():
    verify_pins('lock.sha256')
    lock = json.loads((D/'locked.json').read_text())
    ensure(lock==discover(),'discovery changed')
    panels = {m:sample(m,True) for m in MODELS}
    ensure(panels['8']['uid']==panels['70']['uid'],'not the same validation questions')
    results = {f:evaluate(panels[p['model']],p) for f,p in lock['locked'].items()}
    report = {}
    for m,d in panels.items():
        test,dev = policy_means(d),policy_means(sample(m))
        report[m] = {f:describe(test,dev,f,lock['dev'][m][f]) for f in FAMILIES}
    return rounded(dict(order=['raw_A_minus_B_pp','eq4_B_minus_A_points'],
                        locked_test=results,descriptive_only=report))

if __name__=='__main__':
    r = validate()
    freeze('report.json',to_json(r))
    print(json.dumps(r['locked_test'],indent=2))
