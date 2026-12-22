"""OOF-only evaluation. Cluster bootstrap conditional on the fitted models."""
import numpy as np, pandas as pd
from scipy.special import logit
from scipy.optimize import minimize
from sklearn.metrics import roc_auc_score
from .common import CFG,save,inroot,frozen
from .models import ALL
import itertools
rows=[]; diag=[]; stats=[]; comparisons=[]; policy=[]; shifts=[]
B=CFG['bootstrap_repeats']; seed=CFG['seed_bootstrap']
def band(x):
    return tuple(map(float,np.quantile(x,[.025,.975])))
def summary(a):
    z=np.asarray(a,float)
    if z.ndim==1:z=z[:,None]
    if len(z)==0:return np.array([[np.nan]*3]*z.shape[1]),None
    rng=np.random.default_rng(seed)
    boots=np.empty((B,z.shape[1]))
    for i in range(0,B,250):
        take=rng.integers(len(z),size=(250,len(z)),dtype=np.int32)
        # counts avoid expanding resamples by feature count
        k=np.bincount((take+np.arange(250)[:,None]*len(z)).ravel(),minlength=250*len(z))
        boots[i:i+250]=k.reshape(250,-1)@z/len(z)
    return np.vstack([z.mean(0),np.quantile(boots,[.025,.975],axis=0)]).T,boots
def pack(d,x):
    z=np.array(x,float)
    if z.ndim==1:z=z[:,None]
    return pd.DataFrame(z).groupby(d.sid.to_numpy(),sort=True).mean().to_numpy()
def eff(d,x):return summary(pack(d,x))[0][0]
def limits(d,named):
    mat=pack(d,np.array(list(named.values())).T)
    a,b=summary(mat)
    return {k:dict(mean=m,lo=l,hi=u,n=len(d),N=len(mat),
        p=(2*min((b[:,j]<=0).sum()+1,(b[:,j]>=0).sum()+1)/(B+1) if b is not None else 1.))
        for j,(k,(m,l,u)) in enumerate(zip(named,a))}
def holm(ps):
    ix=np.argsort(ps);out=np.zeros(len(ix));p=0
    for j,i in enumerate(ix):
        p=max(p,ps[i]*(len(ps)-j));out[i]=min(1,p)
    return out
def read(sec,name):
    f=inroot(f'results/oof_predictions/{sec}_{name}.csv')
    return pd.read_csv(f,dtype={'sid':str,'id':str}).sort_values('id').reset_index(drop=True)
def bs(d,m):return (d[m].to_numpy()-d.y.to_numpy())**2
def score(d,m):
    y=d.y.values;p=d[m].values
    return (p>=.5)!=y
def common(d,e):
    u=d[d.id.isin(e.id)].sort_values('id').reset_index(drop=True)
    v=e[e.id.isin(d.id)].sort_values('id').reset_index(drop=True)
    for c in ('id','sid','fold'):assert u[c].equals(v[c])
    return u,v
def measure(sec,endpoint,d,modelnames):
    y=d.y.values
    w=(1/d.sid.map(d.sid.value_counts())).to_numpy(); w=w/w.sum()
    metrics={}
    for m in modelnames:
        p=np.clip(d[m].values,1e-6,1-1e-6)
        for name,v in [('bs',bs(d,m)),('ll',-y*np.log(p)-(1-y)*np.log1p(-p)),('error',score(d,m)),('coverage',p>=.8)]:
            metrics[m,name]=v
    table=limits(d,metrics)
    for m in modelnames:
        p=np.clip(d[m].values,1e-6,1-1e-6)
        v=dict(section=sec,endpoint=endpoint,model=m,n=len(d),N=d.sid.nunique(),event_bs=bs(d,m).mean())
        for name in ('bs','ll','error','coverage'):
            cell=table[m,name];v.update({name:cell['mean'],name+'_lo':cell['lo'],name+'_hi':cell['hi']})
        u=p>=.8
        v['n_fade']=u.sum();v['N_fade']=d[u].sid.nunique()
        v['fmr'],v['fmr_lo'],v['fmr_hi']=eff(d[u],1-y[u])
        if len(set(y))>1:
            v['auroc']=roc_auc_score(y,p,sample_weight=w)
            x=logit(p)
            def obj(t):
                eta=t[0]+t[1]*x
                return w@(np.logaddexp(0,eta)-eta*y)
            if np.std(x)>1e-8:v['cal_intercept'],v['cal_slope']=minimize(obj,[0.,1.]).x
        v['ece']=sum(abs(np.sum(w*(y-p)*((10*p).astype(int)==j))) for j in range(10))
        stats.append(v)
def point(sec,panel,group,m,metric,n,N,trio):
    rows.append(dict(section=sec,panel=panel,group=group,model=m,metric=metric,n=n,N=N,
                    mean=trio[0],lo=trio[1],hi=trio[2]))
def group_metrics(sec,panel,g,d,ms,fade=False):
    if len(d)==0:return
    named={('obs','failure'):1-d.y.values}
    for m in ms:
        named[m,'bs']=bs(d,m);named[m,'error']=score(d,m)
        if fade:named[m,'coverage']=d[m].values>=.80
    if 'Bstar' in ms:named['M2','gain']=bs(d,'Bstar')-bs(d,'M2')
    for (m,name),z in limits(d,named).items():
        point(sec,panel,g,m,name,z['n'],z['N'],[z['mean'],z['lo'],z['hi']])
    if fade:
        for m in ms:
            dd=d[d[m]>=.80]
            point(sec,panel,g,m,'fmr',len(dd),dd.sid.nunique(),eff(dd,1-dd.y.values))
def compare(sec,sample,d,models):
    if not len(d):return {}
    ci=limits(d,{m:bs(d,m)-bs(d,'M2') for m in models})
    for m,z in ci.items():comparisons.append(dict(section=sec,sample=sample,baseline=m,**z))
    return ci
def curve(sec,d):
    choices=pd.read_csv(inroot('results/fold_choices.csv'))
    choices=choices[(choices.section==sec)&(choices.m=='B3')&choices['sample'].isin(['H2','w1','w2','w3','w5','w10'])]
    chosen=np.full(len(d),np.nan)
    for k in range(5):
        a=choices[choices.fold==k].sort_values('val_bs')
        w=read(sec,a.iloc[0]['sample'])
        assert w.id.equals(d.id)
        chosen[d.fold==k]=bs(w,'B3')[d.fold==k]
    point(sec,'window','ALL','fixedBest','bs',len(d),d.sid.nunique(),eff(d,chosen))
    for L in CFG['track1_windows']:
        w=read(sec,'w'+str(L)) if L!='ALL' else d
        assert w.id.equals(d.id) and w.y.equals(d.y) and w.sid.equals(d.sid)
        ms=['B3','B6','M2','A2']
        group_metrics(sec,'window',L,w,ms)
        enough=w if L=='ALL' else w[w.avail>=L]
        point(sec,'window',L,'obs','support',len(enough),enough.sid.nunique(),eff(w,w.length))
        group_metrics(sec,'equal10',L,w[w.avail>=10],ms)
        if L!='ALL':
            group_metrics(sec,'supportedWindow',L,enough,ms)
            group_metrics(sec,'matchedAll',L,d[d.avail>=L],ms)
    ds={}
    for name in ('H0','H1a','H1b','H2'):
        h=read(sec,name);ds[name]=h
        group_metrics(sec,'horizon',name,h,['Bstar','M2'],True)
        if name!='H2':measure(sec,name,h,['Bstar','M2','B5','B3'])
    a,b=common(ds['H1a'],ds['H1b'])
    assert (a.y==b.y).all() and len(b)==len(ds['H1b'])
    h=ds['H1b']; group_metrics(sec,'sensitivity','strict_clean',h[h.strict_clean],['Bstar','M2'],True)
    group_metrics(sec,'sensitivity','attempted_post',d[~d.skip.astype(bool)],['Bstar','M2'],True)
    group_metrics(sec,'sensitivity','permutable',d[d.order],['Bstar','M2','A2','A1'],True)
    both=set(h.id)&set(d.id)
    for k in ('H1a','H1b','H2'):
        v=ds[k];group_metrics(sec,'matched',k,v[v.id.isin(both)],['Bstar','M2'],True)
    r,v=common(read(sec,'H2R'),read(sec,'H2V'))
    assert (r.y==v.y).all() and len(r)==len(both)
    for name,h in [('R',r),('V',v)]: group_metrics(sec,'update',name,h,['M2'])
    up=limits(r,{'gain':bs(r,'M2')-bs(v,'M2')})['gain']
    point(sec,'update','R-V','M2','gain',len(v),v.sid.nunique(),[up['mean'],up['lo'],up['hi']])
    # Also compare the original full-R model restricted to common rows.
    u,v=common(d,v)
    point(sec,'sensitivity','allR-V','M2','gain',len(v),v.sid.nunique(),eff(u,bs(u,'M2')-bs(v,'M2')))
    for tag,c,buckets in [('regime','group',['G0','G1','G2','G3','GX']),('volatility','volatility',['short','stable','moderate','volatile'])]:
        for g in buckets:group_metrics(sec,tag,g,d[d[c]==g],['Bstar','M2','A2'],True)
    p=read(sec,'pair')
    measure(sec,'pair_holdout',p,['B3','B6','M2','A2'])
    compare(sec,'pair_holdout',p,['B3','B6','A2'])
    return up
def decisions(p,thresholds):return np.digitize(p,thresholds)
def rankrisk(d,m,q):
    # Fractional allocation at ties, same event coverage. Conditional on fixed OOF ranks.
    p=d[m].values; k=q*len(d)
    if k<=0:return np.array([np.nan]*3)
    edge=np.sort(p)[::-1][min(len(p)-1,max(0,int(np.ceil(k))-1))]
    return (p>edge).astype(float)+(p==edge)*((k-np.sum(p>edge))/np.sum(p==edge))
def riskbands(d,weights):
    # Bootstrap complete clusters, estimating event-weighted ratios.
    y=1-d.y.values
    z=pd.DataFrame(np.c_[weights*y[:,None],weights]).groupby(d.sid.values).sum().to_numpy()
    m,boots=summary(z)
    k=weights.shape[1]
    den=m[k:,0]
    est=np.divide(m[:k,0],den,out=np.full(k,np.nan),where=den>0)
    samples=np.divide(boots[:,:k],boots[:,k:],out=np.full((B,k),np.nan),where=boots[:,k:]>0)
    def ci(v):
        v=v[np.isfinite(v)]
        return band(v) if len(v) else (np.nan,np.nan)
    return [(v,*ci(samples[:,j])) for j,v in enumerate(est)],samples
def actions(sec,d):
    y=d.y.values
    overall=None
    for suffix in ('_cal',''):
        for low,high in CFG['policy']:
            ac={m:decisions(d[m+suffix].values,(low,high)) for m in ['M2','Bstatic','Bstar','B5','A2']}
            own=ac['M2']; q=(own==2).mean()
            now=suffix=='_cal' and low==.50
            names=list(ac)
            z=np.array([rankrisk(d,m+suffix,q) if q else np.zeros(len(d)) for m in names]).T
            risks,boots=riskbands(d,z)
            match={}
            for j,m in enumerate(names[1:],1):
                b=ac[m];chg=b!=own
                cols={'q':chg,'more':own<b,'less':own>b,'fail_disagree':chg*(1-y)}
                cols.update({f'{i}-{j}':(b==i)&(own==j) for i in range(3) for j in range(3)})
                cols.update({f'{s}_{x}':a==x for s,a in [('base',b),('ours',own)] for x in range(3)})
                zc=limits(d,cols)
                rec=dict(section=sec,method='cal' if suffix else 'raw',low=low,high=high,baseline=m,
                    n=len(d),N=d.sid.nunique(),changed=chg.sum(),N_changed=d[chg].sid.nunique(),event_q=chg.mean(),
                    observed_fail_disagree=(1-y[chg]).mean() if chg.any() else np.nan,
                    ours_fade_coverage=q,matched_base_risk=risks[j][0],matched_ours_risk=risks[0][0],
                    matched_gain=risks[j][0]-risks[0][0])
                for label,x in [('ours',own),('base',b)]:
                    take=x==2
                    rec[label+'_fmr'],rec[label+'_fmr_lo'],rec[label+'_fmr_hi']=eff(d[take],1-y[take])
                dif=boots[:,j]-boots[:,0]; valid=dif[np.isfinite(dif)]
                rec['matched_lo'],rec['matched_hi']=band(valid) if len(valid) else (np.nan,np.nan)
                for nm,w in zc.items():
                    for c in ('mean','lo','hi'):rec[nm+('' if c=='mean' else '_'+c)]=w[c]
                policy.append(rec)
                if now:
                    match[m]=rec
                    if m=='Bstar':
                        # Joint fractions per event, preserving the cluster bootstrap.
                        cube=np.array([cols[f'{i}-{j}'] for i in range(3) for j in range(3)]).T.astype(float)
                        agg=pd.DataFrame(np.c_[cube,np.ones(len(d))]).groupby(d.sid.values).sum().to_numpy()
                        _,draw=summary(agg)
                        for h in range(9):
                            point(sec,'matrix',f'{h//3}-{h%3}','M2','freq',len(d),d.sid.nunique(),
                                (cube[:,h].mean(),*band(draw[:,h]/draw[:,-1])))
            if now:overall=match
    for m in ('Bstar','B5','M2','A2'):
        ranks=np.column_stack([rankrisk(d,m+'_cal',j/10) for j in range(1,11)])
        risks,_=riskbands(d,ranks)
        for j,r in enumerate(risks,1):point(sec,'fade',f'{j/10:.1f}',m,'risk',len(d),d.sid.nunique(),r)
    # Exact conditional expectation of a uniform permutation including identity.
    group=d.groupby('diff')['M2']; mu=group.transform('mean').values
    ep2=d.M2.pow(2).groupby(d['diff']).transform('mean').values
    ms=ep2-2*y*mu+y*y
    lost=eff(d,ms-bs(d,'M2'))
    orig=eff(d,bs(d,'Bstar')-bs(d,'M2'))[0]
    residual=eff(d,bs(d,'Bstar')-ms)
    fraction=lost[0]/orig if orig>0 else None
    shifts.append(dict(section=sec,original_gain=orig,mismatched_gain=residual[0],lo=residual[1],hi=residual[2],
                       lost=lost[0],lost_lo=lost[1],lost_hi=lost[2],share_lost=fraction))
    a=overall['Bstar']
    checks=dict(static=overall['Bstatic']['q']>=.15,ledger=overall['B5']['q']>=.15,best=a['q']>=.10,
                changed=a['N_changed']>=50,more=a['more']>=.03,less=a['less']>=.03,
                incorrect_fade=a['matched_gain']>=.03,mismatch=fraction is not None and fraction>=.50)
    return dict(checks=checks,pass_all=all(checks.values()))
def analyse(sec):
    d=read(sec,'H2')
    measure(sec,'H2',d,ALL+['Bstar','Bstatic','M2_cal','Bstar_cal'])
    contrasts=compare(sec,'H2',d,[m for m in ALL+['Bstar','Bstatic'] if m!='M2'])
    for m,z in contrasts.items():point(sec,'ablation',m,'M2','gain',len(d),d.sid.nunique(),[z['mean'],z['lo'],z['hi']])
    g2=d[d.group=='G2']; gz=compare(sec,'G2',g2,['Bstar','A2'])
    co=compare(sec,'permutable',d[d.order],['Bstar','A2','A1'])
    compare(sec,'attempted',d[~d.skip.astype(bool)],['Bstar','A2'])
    h=holm([gz[m]['p'] for m in ('Bstar','A2')]) if gz else np.ones(2)
    fd={str(f):float(pack(a,bs(a,'Bstar')-bs(a,'M2')).mean()) for f,a in d.groupby('fold')}
    diff={m:z['mean'] for m,z in contrasts.items()}
    ll={r['model']:r['ll'] for r in stats if r['section']==sec and r['endpoint']=='H2'}
    valid1=contrasts['Bstar']['lo']>0
    valid2=valid1 and contrasts['A2']['lo']>0
    cond=dict(vs_best=valid1 and diff['Bstar']>=.01,vs_pool=valid2 and diff['A2']>=.005,
              vs_shuffle=diff['A1']>=.005,vs_ordinary=diff['M0']>0,vs_single=diff['M1']>0,
              subgroup=g2.sid.nunique()>=75 and gz['Bstar']['mean']>=.015,
              logloss=ll['M2']-ll['Bstar']<=.005,stability=sum(v>0 for v in fd.values())>=4)
    narrow=g2.sid.nunique()>=75 and gz['Bstar']['mean']>=.02 and gz['A2']['mean']>0 and max(h)<.05 and diff['Bstar']>=-.002
    up=curve(sec,d)
    pivot=up['N']>=30 and up['lo']>0 and not all(cond.values())
    gate2=actions(sec,d)
    h1=read(sec,'H1b')
    n=[int(d.sid.nunique()),int((1-d.y).sum()),int(d.order.sum()),int(len(h1))]
    gate0=dict(observed=n,minimum=[250,75,100,100],pass_observed=all(t>=minv for t,minv in zip(n,[250,75,100,100])),
        human='PENDING HUMAN AUDIT' if sec=='quant' else 'SECONDARY')
    main=all(cond.values())
    outcome='CONDITIONAL GO' if main and gate2['pass_all'] else 'PREDICTION ONLY' if main else 'NARROW' if narrow else 'PIVOT' if pivot else 'KILL TS CLAIM' if not valid2 else 'STOP'
    return dict(gate0=gate0,gate1=dict(checks=cond,passed=main,first_ci_pass=valid1,second_test_reached=valid1,
        second_ci_pass=valid2,g2_holm=h,narrow=narrow,pivot=pivot,fold_gains=fd,update=up),
        gate2=gate2,automatic_verdict=outcome,overall='DATA STOP' if not gate0['pass_observed'] else gate0['human'])
def run():
    frozen()
    v={s:analyse(s) for s in ['quant','verbal']}
    save(v,'results/track1_verdict.json')
    for name,x in [('plot1',rows),('track1_metrics',stats),('gate1_comparison',comparisons),
                   ('gate2_divergence',policy),('mismatch',shifts)]:
        pd.DataFrame(x).to_csv(inroot('results/'+name+'.csv'),index=False)
    print(v['quant'])
if __name__=='__main__':run()
