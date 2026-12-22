"""Prefix-only numeric feature maps and five-fold participant-key-disjoint training."""
import json, itertools, time
import numpy as np
import pandas as pd
from scipy.special import expit,logit
from scipy.optimize import minimize
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from .common import CFG as cfg, code, fold, frozen, save, inroot
BASE=['B'+str(i) for i in range(8)]
ALL=BASE+['M0','M1','M2','A1','A2']
META=('pre','hard','diff','fmt','arm')
BLOCK=('y','a','tn','sn','tc','sc','pid','first')
def visible(r,L='ALL'):
    b=r['blocks'] if L=='ALL' else r['blocks'][-int(L):]
    if not b: raise ValueError('empty prefix')
    return {**{k:r[k] for k in META},'blocks':[{k:v[k] for k in BLOCK} for v in b]}
def shuffle(b,key):
    g=np.random.default_rng(code(key,cfg['seed_shuffle']))
    return [[b[i] for i in g.permutation(len(b)-1)]+[b[-1]] for j in range(cfg['shuffle_repeats'])]
def base_maps(v):
    b=v['blocks']; n=len(b); t=b[-1]
    y=np.array([a['y'] for a in b],float);a=np.array([s['a'] for s in b])
    attempts=sum(s['pid']==t['pid'] for s in b)
    b1=[v['pre'],v['hard'],v['diff'],float(v['fmt']=='MCQ')]
    b2=b1+[attempts,int(attempts>=3)]
    b3=b2+[n,int(n==1),sum(y),np.mean(y),a.sum(),a.mean(),(a==1).sum(),
           sum(z['first'] for z in b),sum(z['first']*z['y'] for z in b),
           sum(z['a']>0 and z['first'] for z in b),t['y'],t['a'],
           *[np.log1p(sum(z[k] for z in b)) for k in ('tn','sn','tc','sc')]]
    exp=set(); independent=set(); fail=0
    for z in b:
        if z['a']>0:exp.add(z['pid'])
        if z['y'] and z['pid'] not in exp:independent.add(z['pid'])
        fail=0 if z['y'] else fail+1
    ledger=[len(exp),len(independent),int(t['pid'] in exp),int(t['pid'] in independent),fail]
    e=y*(1-a)-(1-y)
    pooled=np.stack((y,a,e),axis=1)
    return b1,b2,b3,ledger,np.r_[pooled.mean(0),pooled.var(0),pooled.sum(0)]
def opts(model):
    if model in ('M0','M2','A1'):return list(itertools.product(cfg['fast'],cfg['slow']))
    if model in ('B6','M1'):return [(h,h) for h in cfg['half_lives']]
    if model=='B7':return list(itertools.product(cfg['bkt']['L0'],cfg['bkt']['T']))
    return [()]
def state(b,model,h):
    if model=='B7':
        p,t=h
        for z in b:
            q,w=(.9,.2) if z['y'] else (.1,.8)
            p=p*q/(p*q+(1-p)*w)
            p+=t*(1-p)
        return [p]
    fast,slow=h
    u=2**(-1/fast);v=2**(-1/slow); k=c=0.
    for z in b:
        y=z['y'];a=z['a']
        k=v*k+(1-v)*(y if model in ('M0','B6') else y*(1-a)-(1-y))
        c=u*c+(1-u)*(y if model in ('M0','B6') else a)
    return [k] if model=='B6' else [k,c]
def design(rows,L,models):
    vis=[visible(r,L) for r in rows]
    b1,b2,b3,l,p=map(np.asarray,zip(*(base_maps(v) for v in vis)))
    b=[v['blocks'] for v in vis]
    for m in models:
        if m=='B0':continue
        if m=='A1':bb=[x for r,t in zip(rows,b) for x in shuffle(t,r['id'])]
        else:bb=b
        for h in opts(m):
            if m=='B1':x=b1
            elif m=='B2':x=b2
            elif m in ['B3','B4']:x=b3
            elif m=='B5':x=np.c_[b3,l]
            elif m=='A2':x=np.c_[b3,p]
            else:
                q=cfg['shuffle_repeats'] if m=='A1' else 1
                s=np.asarray([state(z,m,h) for z in bb])
                x=np.c_[np.repeat(b3,q,axis=0),s]
            if not np.isfinite(x).all():raise ValueError('nonfinite features')
            yield m,h,x
def platt(p,y):
    x=logit(np.clip(p,1e-6,1-1e-6))
    def obj(t):
        z=t[0]+t[1]*x
        return np.sum(np.logaddexp(0,z)-y*z)+.5*(t[0]**2+(t[1]-1)**2)
    return minimize(obj,[0.,1.],bounds=[(None,None),(0,None)],method='L-BFGS-B').x
def calibrated(p,ab):
    return expit(ab[0]+ab[1]*logit(np.clip(p,1e-6,1-1e-6)))
def split(df,k,pairfold=None):
    tr=~df.fold.isin([k,(k+1)%5]);va=df.fold==(k+1)%5;te=df.fold==k
    if pairfold is not None:
        hold=df.pair.map(lambda s:fold('pair'+str(s))==pairfold)
        tr=tr&~hold;va=va&~hold;te=te&hold
    return *(t.to_numpy() for t in (tr,va,te)),
def scale(X,tr):
    return StandardScaler().fit(X[tr])
def annotate(r,L):
    b=visible(r,L)['blocks'];a=np.array([z['a'] for z in b]);m=len(a)
    v=np.abs(np.diff(a)).mean() if m>=3 else None
    return dict(id=r['id'],sid=r['sid'],fold=fold(r['sid']),y=r['y'],skip=r.get('skip',False),
        pair=r.get('pair'),diff=r['diff'],hard=r['hard'],group=r.get('group'),avail=len(r['blocks']),length=m,
        volatility='short' if v is None else 'stable' if v==0 else 'moderate' if v<=.5 else 'volatile',
        order=len(set((z['y'],z['a']) for z in b[:-1]))>=2,
        strict_clean=r.get('strict_clean',False))
def fit(rows,L='ALL',models=ALL,pair=False):
    df=pd.DataFrame([annotate(r,L) for r in rows])
    assert df.id.is_unique
    y=df.y.values.astype(int); n=len(y)
    # Identical validation/test sets across all models and hyperparameters.
    setups={}
    for k,pf in itertools.product(range(5),range(5) if pair else [None]):
        tr,va,te=split(df,k,pf)
        if not te.any(): continue
        assert tr.any() and va.any()
        assert not set(df.sid[tr])&set(df.sid[va|te])
        if pair:assert not set(df.pair[te])&set(df.pair[va|tr])
        val=df.loc[va,'sid']
        w=1./val.map(val.value_counts()).to_numpy()
        setups[k,pf]=(tr,va,te,w/w.sum())
    best={i:{} for i in setups}
    for i,(tr,va,te,w) in setups.items():
        if 'B0' in models:
            p=np.full(n,y[tr].mean())
            best[i]['B0']=(w@((p[va]-y[va])**2),p,(),None)
    for m,h,X in design(rows,L,models):
        q=cfg['shuffle_repeats'] if m=='A1' else 1
        for i,(tr,va,te,w) in setups.items():
            t=np.repeat(tr,q); yt=np.repeat(y[tr],q)
            xx=scale(X,t).transform(X)
            # Categorical vocabulary fit exclusively in training, drop unknowns.
            if m not in ('B1','B2'):
                arms=np.array([r['arm'] for r in rows])
                xx=np.c_[xx,np.repeat((arms[:,None]==np.unique(arms[tr])[None,:]).astype(float),q,axis=0)]
            for C in [None] if m=='B4' else cfg['C']:
                if np.unique(yt).size<2:p=np.full(n,yt.mean())
                else:
                    est=(HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=7,min_samples_leaf=20,
                        learning_rate=.05,l2_regularization=1,early_stopping=False,random_state=cfg['seed_model'])
                        if m=='B4' else LogisticRegression(C=C,solver='lbfgs',max_iter=600,random_state=cfg['seed_model']))
                    est.fit(xx[t],yt,sample_weight=np.full(len(yt),1./q))
                    p=est.predict_proba(xx)[:,1].reshape(n,q).mean(1)
                loss=w@((p[va]-y[va])**2)
                if m not in best[i] or loss<best[i][m][0]-1e-12:
                    best[i][m]=(loss,p,h,C)
    log=[]
    for (k,pf),(tr,va,te,w) in setups.items():
        b=best[k,pf]
        select={}
        for name,choices in [('Bstatic',BASE[1:5]),('Bstar',BASE[1:]+['M0','M1'])]:
            if set(choices)<=b.keys():
                select[name]=min(choices,key=lambda m:b[m][0]); b[name]=b[select[name]]
        for m,(s,p,h,C) in b.items():
            ab=platt(p[va],y[va])
            df.loc[te,m]=p[te];df.loc[te,m+'_cal']=calibrated(p[te],ab)
            log.append(dict(fold=k,pairfold=pf,m=m,h=str(h),C=C,val_bs=s,source=select.get(m,m),
                            intercept=ab[0],slope=ab[1],train=sum(tr),val=sum(va),test=sum(te)))
    assert df[models].notna().all().all()
    return df,log
def run():
    frozen()
    rows=[json.loads(x) for x in inroot('audit/sb_rows.jsonl').read_text().splitlines()]
    logs=[]
    for sec in ('quant','verbal'):
        s=[r for r in rows if r['section']==sec]
        def runset(name,sub,L='ALL',models=ALL,pairs=False):
            if not sub:print('no rows',name);return
            print(time.strftime('%T'),sec,name,len(sub),flush=True)
            d,info=fit(sub,L,models,pairs)
            logs.extend(dict(section=sec,sample=name,**v) for v in info)
            d.to_csv(inroot(f'results/oof_predictions/{sec}_{name}.csv'),index=False)
        h=[r for r in s if r['endpoint']=='H2']
        runset('H2',h)
        for L in cfg['track1_windows'][:-1]:runset('w'+str(L),h,L,['B3','B6','M2','A2'])
        for endpoint in ('H0','H1a','H1b','H2V'):
            sub=[r for r in s if r['endpoint']==endpoint]
            runset(endpoint,sub,models=ALL if endpoint=='H2V' else BASE+['M0','M1','M2','A2'])
            if endpoint=='H2V':
                ids={r['id'] for r in sub}
                runset('H2R',[r for r in h if r['id'] in ids],models=['M2'])
        runset('pair',h,models=['B3','B6','M2','A2'],pairs=True)
    pd.DataFrame(logs).to_csv(inroot('results/fold_choices.csv'),index=False)
if __name__=='__main__':run()
