"""LongTutor selected-window predictive study. Run as python -m src.track2."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter
from collections import defaultdict
import json, re, unicodedata
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

CONFIG=json.loads(Path('config.yaml').read_text())
DATA=Path('../../third_party/LongTutor/data')
OUT=Path('results')
WINDOWS=[str(v) for v in CONFIG['track2_windows']]
SOURCE=('XES3G5M','MOOCRadar')
LABELS={'Conceptual Gap':'CG','Recall Failure':'RF','Transfer Deficit':'TD','Procedural Error':'PE'}
started=perf_counter()
def log(*xs):
    print(round(perf_counter()-started,2),*xs,flush=True)

def read(name):
    assert name in SOURCE
    base=DATA/name
    meta={}
    def rows(fname):
        p=base/fname
        meta[fname]=sha256(p.read_bytes()).hexdigest()
        return [json.loads(s) for s in p.open(encoding='utf-8') if s.strip()]
    tags={q['id']:q['info']['concepts'] for q in rows('questions.jsonl')}
    gold={r['_key'].split('||')[0]:LABELS[r['diagnosis']] for r in rows('human_an_updated.jsonl')} if name==SOURCE[0] else {}
    seq=rows('sequences_long.jsonl')
    assert len({c['uid'] for c in seq})==len(seq)
    assert set(gold)<={c['uid'] for c in seq}
    if gold: assert len(gold)==1000
    frame,taglist=prepare(seq,tags)
    frame['label']=np.repeat([gold.get(c['uid'],'') for c in seq],[len(c['sequence']) for c in seq])
    assert frame[frame.gold_target].y.eq(0).all()
    assert not (frame[~frame.terminal].groupby('u').t.max()>=frame.groupby('u').t.max()).any()
    meta.update(total=len(frame),uids=len(seq),terminal_block=int(frame.terminal.sum()),
        nblocks=int((frame['bi'].diff()!=0).sum()), repeated_within_timestamp=int(frame.duplicated(['u','t','q']).sum()),
        strictly_oof_unseen=int((~frame.terminal & frame.unseen).sum()))
    return frame,taglist,meta

def prepare(seq,tags):
    qmap={key:i for i,key in enumerate(sorted(tags))}
    sizes=np.array([len(s['sequence']) for s in seq])
    u=np.repeat(np.arange(len(seq)), sizes)
    uid=np.array([int(sha256(f"20261222|{c['uid']}".encode()).hexdigest()[:16],16) for c in seq],dtype='uint64')
    events=[e for c in seq for e in c['sequence']]
    raw=np.array([e['timestamp'] for e in events],dtype='datetime64[s]').astype('int64')
    assert (raw>0).all() and not ((np.diff(u)==0)&(np.diff(raw)<0)).any()
    q=np.array([qmap[e['question']] for e in events],dtype='int32')
    y=np.array([int(e['response']) for e in events])
    assert np.isin(y,[0,1]).all()
    # The official annotated last row is only a target for the diagnostic, never a history feature.
    gold=np.arange(len(u))==np.repeat(np.cumsum(sizes)-1,sizes)
    order=np.lexsort((q,raw,u))
    frame=pd.DataFrame(dict(u=u,q=q,t=raw,y=y, question=[e['question'] for e in events],
                     split=(uid%5)[u].astype(int),gold_target=gold)).iloc[order].reset_index(drop=True)
    frame['terminal']=frame.t.eq(frame.groupby('u').t.transform('max'))
    frame['unseen']=frame.t.eq(frame.groupby(['u','q']).t.transform('min'))
    frame['bi']=frame.groupby('u').t.rank('dense').astype('int32')-1
    return frame,[tags[k] for k in sorted(qmap)]

def difficulty(q,u,t,y,train,calendar=False):
    """Training item success rates, cross-fitted for *all* events of training students."""
    q,u,t,y,train=map(np.asarray,(q,u,t,y,train))
    pred=np.full(len(q),.5)
    intrain=np.isin(u,np.unique(u[train]))
    buckets=np.where(intrain,u%5,-1)
    nq=int(q.max()+1)
    for b in np.unique(buckets):
        src=train&(buckets!=b)
        dst=buckets==b
        if not src.any(): continue
        if not calendar:
            pred[dst]=((np.bincount(q[src],weights=y[src],minlength=nq)+20*y[src].mean())/
                       (np.bincount(q[src],minlength=nq)+20))[q[dst]]
            continue
        # Event-time joins exclude simultaneous timestamps both globally and within each question.
        idx=np.flatnonzero(src)
        def past(x,z):
            ix=idx[np.argsort(x[idx])]
            k=np.searchsorted(x[ix],z,side='left')
            return k,np.r_[0.,y[ix].cumsum()][k]
        n,s=past(t,t[dst])
        mean=np.divide(s,n,out=np.full(s.shape,.5),where=n>0)
        tx=(t-t.min())+q.astype(np.int64)*(t.max()-t.min()+1)
        nq0,sq0=past(tx,tx[dst])
        baseline=q[dst].astype(np.int64)*(t.max()-t.min()+1)
        prev,ss=past(tx,baseline)
        pred[dst]=(sq0-ss+20*mean)/(nq0-prev+20)
    return pred

def related(tags,relaxed):
    index=defaultdict(list)
    for i,vals in enumerate(tags):
        tokens=set()
        for el in vals:
            s=re.sub(r'\s+','',unicodedata.normalize('NFKC',str(el))).casefold()
            if s: tokens.add(s)
            if relaxed:
                parts=s.split('----')
                tokens.update(p for p in parts[1:] if p)
                if len(parts)==1 and len(s)>=4: tokens.add('prefix:'+s[:2])
        for k in tokens: index[k].append(i)
    mat=np.zeros((len(tags),len(tags)),bool)
    for vs in index.values():
        if len(vs)==1: mat[vs[0],vs[0]]=1
        else: mat[np.ix_(vs,vs)]=1
    return mat

def hist(frame,tags,relaxed=False):
    """Event-weighted means over the latest L *complete* timestamp blocks, global + same-KC union."""
    mat=related(tags,relaxed)
    out=np.zeros((len(frame),len(WINDOWS),4),np.float32)
    gap=np.full(len(frame),-1,dtype='int64')
    block,q,t,y=(frame[c].to_numpy() for c in ['bi','q','t','y'])
    for ix in frame.groupby('u',sort=False).indices.values():
        b=block[ix]; qs=q[ix]; ys=y[ix]; ts=t[ix]
        # Current-item question only, all target timestamps strictly later than evidence.
        eligible=(b[:,None]>b[None,:])&mat[qs[:,None],qs[None,:]]
        latest=(eligible*ts).max(axis=1)
        gap[ix]=np.where(latest>0,ts-latest,-1)
        kcount=np.pad(np.cumsum(eligible,axis=1),((0,0),(1,0)))
        khit=np.pad(np.cumsum(eligible*ys,axis=1),((0,0),(1,0)))
        row=np.arange(len(ix))
        hi=np.searchsorted(b,b)
        total=np.r_[0,ys.cumsum()]
        for j,L in enumerate(WINDOWS):
            lo=np.zeros_like(hi) if L=='ALL' else np.searchsorted(b,b-int(L))
            n=hi-lo; m=kcount[row,hi]-kcount[row,lo]
            a=np.divide(total[hi]-total[lo],n,out=np.full(len(n),.5),where=n>0)
            c=np.divide(khit[row,hi]-khit[row,lo],m,out=a.copy(),where=m>0)
            out[ix,j,:]=np.stack([a,c,np.log1p(n),np.log1p(m)],axis=1)
    return out,gap

def dynamics(frame,p0):
    """Update once per complete timestamp, including simultaneous binomial BKT evidence."""
    u,b,t,y=(frame[c].to_numpy() for c in ['u','bi','t','y'])
    shape=(u.max()+1,b.max()+1)
    k=u*shape[1]+b
    def reduce(x):
        return np.bincount(k,weights=x,minlength=np.prod(shape)).reshape(shape)
    count=reduce(np.ones(len(y)))
    hit=reduce(y)
    rate=hit/np.maximum(1,count)
    resid=reduce(y-p0)/np.maximum(1,count)
    ts=np.zeros(shape,dtype=np.int64); ts[u,b]=t
    gap=np.diff(ts,axis=1,prepend=ts[:,:1])
    gap=np.maximum(0,gap)
    sign=(rate>=.5).astype(int)
    flips=np.abs(np.diff(sign,axis=1,prepend=sign[:,:1])).cumsum(1)
    v=np.zeros(shape); streak=np.full(shape,3)
    for j in range(2,shape[1]):
        first=max(j-10,0)
        v[:,j]=(flips[:,j-1]-flips[:,first])/(j-first-1)
        if j>=3:
            s=sign[:,j-3:j].sum(1)
            streak[:,j]=np.where(s==3,0,np.where(s==0,1,3))
        if j>=4: streak[(sign[:,j-4:j-1].sum(1)==3)&(sign[:,j-1]==0),j]=2
    X={}
    for h in [1,2,4,8]:
        rho=2.**(-1/h)
        for src,label in ((rate,'ew'),(resid,'res')):
            z=np.zeros(shape)
            for j in range(1,shape[1]): z[:,j]=rho*z[:,j-1]+(1-rho)*src[:,j-1]
            X[label+str(h)]=z[u,b]
    for p in [.3,.6]:
        for transition in [.05,.2]:
            z=np.full(shape,p)
            lik=hit*np.log(.9/.2)+(count-hit)*np.log(.1/.8)
            for j in range(1,shape[1]):
                old=z[:,j-1].clip(1e-12,1-1e-12)
                post=expit(np.log(old/(1-old))+lik[:,j-1])
                z[:,j]=post+(1-post)*transition
            X[f'bkt{p}_{transition}']=z[u,b]
    for hours in [1,6,24,168,720]:
        z=np.zeros(shape)
        decay=np.exp2(-gap/(hours*3600))
        for j in range(1,shape[1]):
            z[:,j]=decay[:,j]*(z[:,j-1]+hit[:,j-1]-.5*count[:,j-1])
        # Signed, decayed evidence shrinks back to zero across long observational gaps.
        X['time'+str(hours)]=np.arcsinh(z[u,b])
    X['gap']=np.where(b>0,gap[u,b],-1)
    X['vol']=v[u,b]
    X['streak']=streak[u,b]
    return X

def test_probe(events,tags=None):
    tags=tags or {x['question']:[x['question']] for x in events}
    frame,labels=prepare([{'uid':'test','sequence':events}],tags)
    H,G=hist(frame,labels)
    X=dynamics(frame,np.full(len(frame),.5))
    return pd.concat([frame,pd.DataFrame(H.reshape(len(frame),-1)).add_prefix('f_h'),
        pd.DataFrame(dict(X,kcgap=G)).add_prefix('f_')],axis=1)

def logistic(A,y,B):
    scaler=StandardScaler()
    X=scaler.fit_transform(np.asarray(A,dtype=float,order='C'))
    Z=scaler.transform(np.asarray(B,dtype=float,order='C'))
    clf=LogisticRegression(C=1.,solver='lbfgs',max_iter=2000,tol=1e-6,random_state=20261223)
    clf.fit(X,y)
    return clf.predict_proba(Z)[:,1]

def person_mean(u,x):
    u=np.asarray(u)
    c=np.bincount(u)
    return (np.bincount(u,weights=x)[c>0]/c[c>0]).mean()

def splits(frame,mode,fold=4):
    split=(frame.split.to_numpy()-fold+4)%5
    base=(~frame.terminal).to_numpy()
    eligible=base.copy()
    if mode!='full': eligible &=frame.unseen.to_numpy()
    train=eligible&(split<3); val=eligible&(split==3); test=eligible&(split==4)
    cutoffs={}
    if mode=='calendar':
        t=frame.t.to_numpy()
        l,h=np.quantile(t[(split<3)&base],[.6,.8])
        train &= t<l
        val &= (t>=l)&(t<h)
        test &= t>=h
        cutoffs={'T1':str(np.datetime64(int(l),'s')),'T2':str(np.datetime64(int(h),'s'))}
    gold=(split==4)&frame.gold_target.to_numpy()&(frame.label.to_numpy()!='')
    assert not ((train|val|test)&frame.terminal.to_numpy()).any()
    return train,val,test,gold,cutoffs

def fit(frame,H,Kgap,mode,fold=4):
    u,q,y,t,bi=(frame[c].to_numpy() for c in ['u','q','y','t','bi'])
    tr,va,te,go,cuts=splits(frame,mode,fold)
    if not tr.any() or not va.any() or not te.any():
        return None,None,None,dict(cuts,insufficient=True)
    ix=np.flatnonzero(tr)
    val=np.flatnonzero(va)
    test=np.flatnonzero(te)
    gix=np.flatnonzero(go) if mode=='primary' else np.array([],int)
    to=np.r_[val,test,gix]
    p0=difficulty(q,u,t,y,tr,mode=='calendar')
    D=dynamics(frame,p0)
    preds={'T0':p0[to]}
    best={}
    vsize=len(val)
    def loss(p):
        return person_mean(u[val],(p[:vsize]-y[val])**2)
    def choose(key,options):
        vals={k:loss(preds[k]) for k in options}
        best[key]=min(vals,key=vals.get)
        preds[key]=preds[best[key]]
    def reg(name,A):
        preds[name]=logistic(A[ix],y[ix],A[to])
    def window(j,where,p0):
        return np.column_stack([p0[where],H[where,j]])
    for j,h in enumerate(WINDOWS):
        preds['W'+h]=logistic(window(j,ix,p0),y[ix],window(j,to,p0))
    # T1 includes all-history rates, without additional support-count covariates.
    reg('T1',np.column_stack([p0,H[:,-1,:2]]))
    choose('T2',['W'+h for h in WINDOWS])
    common=np.column_stack([p0,H[:,-1]])
    for model,options in [('T3',[(k,) for k in D if k.startswith('ew')]),
                         ('T4',[(k,) for k in D if k.startswith('bkt')]),
                         ('T5',[(k,) for k in D if k.startswith('time')]),
                         ('T6',[('res'+str(f),'res'+str(s)) for f in [1,2] for s in [4,8]])]:
        opts=[]
        for keys in options:
            key='+'.join(keys)
            reg(key,np.column_stack([common]+[D[k] for k in keys]))
            opts.append(key)
        choose(model,opts)
    choose('Bstar',['T'+str(i) for i in range(6)])
    # T7 cross-fitted fixed-window logits and their interactions with strictly prior context.
    def combine(ids,P):
        ctx=np.stack([np.log1p(bi[ids]),D['vol'][ids],H[ids,-1,3],np.log1p(np.maximum(D['gap'][ids],0))],axis=1)
        return np.column_stack([ctx,P,(ctx[:,:,None]*P[:,None,:]).reshape(len(ctx),-1)])
    z=np.empty((len(ix),len(WINDOWS)))
    for b in range(3):
        # Distinct from u%5 item-difficulty folds. No level-2 targets in their own level-1 training.
        train=tr&(u%3!=b)
        ii=np.flatnonzero(train)
        jj=(u[ix]%3==b)
        prop=difficulty(q,u,t,y,train,mode=='calendar')
        for j in range(len(WINDOWS)):
            z[jj,j]=logistic(window(j,ii,prop),y[ii],window(j,ix[jj],prop))
    inp=np.column_stack([preds['W'+w] for w in WINDOWS])
    preds['T7']=logistic(combine(ix,z),y[ix],combine(to,inp))
    # Return held-out predictions with strata. Never use diagnostic annotations for model selection.
    output=pd.DataFrame({k:p[vsize:] for k,p in preds.items() if k[0] in 'TWB'})
    ii=to[vsize:]
    output['u']=u[ii]; output['y']=y[ii]
    output['fold']=fold; output['row']=ii; output['L']=bi[ii]
    for name,g in [('gap',D['gap']),('kc_gap',Kgap)]:
        output[name]=np.where(g[ii]<0,'cold',np.array(['D0','D1','D2','D3','D4','D5'])[
              np.searchsorted([600,3600,21600,86400,604800],g[ii],side='right')])
    v=D['vol'][ii]
    output['volatility']=np.where(bi[ii]<5,'short',np.where(v<=.2,'low',np.where(v<=.5,'medium','high')))
    output['streak']=np.array(['success','failure','break','other'])[D['streak'][ii]]
    output['diagnosis']=frame.label.to_numpy()[ii]
    output.loc[:len(test)-1,'diagnosis']=''
    meta=dict(cuts,best=best,validation_brier={k:float(loss(v)) for k,v in preds.items()},
              n=[int(a.sum()) for a in [tr,va,te]],N=[int(len(np.unique(u[a]))) for a in [tr,va,te]])
    log(mode,'fold',fold,'complete',meta['n'],best)
    return output.iloc[:len(test)].copy(),output.iloc[len(test):].copy(),D,meta

MODELS=['T'+str(i) for i in range(8)]+['Bstar']
WINDOWCOLS=['W'+w for w in WINDOWS]

def boot(d,measure):
    """Within-person means and paired percentile intervals over resampled learners."""
    u,idx=np.unique(d.u.to_numpy(),return_inverse=True)
    n=np.bincount(idx)
    A=np.column_stack([np.bincount(idx,weights=a)/n for a in measure.values()])
    # Batched multinomial cluster weights implemented by direct row sampling.
    rng=np.random.default_rng(20261225)
    avg=A.mean(0)
    samples=[]
    for _ in range(50):
        i=rng.integers(0,len(u),size=(200,len(u)))
        weights=np.bincount((i+np.arange(200)[:,None]*len(u)).ravel(),minlength=200*len(u)).reshape(200,len(u))
        samples.append(weights@A/len(u))
    samples=np.concatenate(samples)
    lo,hi=np.quantile(samples,[.025,.975],axis=0)
    prob=np.minimum(1.,2*(1+np.minimum((samples<=0).sum(0),(samples>=0).sum(0)))/10001.)
    return {name:dict(n=len(d),N=len(u),value=float(avg[j]),lo=float(lo[j]),hi=float(hi[j]),
             p_boot=float(prob[j]) if len(u)>=30 else None) for j,name in enumerate(measure)}

def rows(data,source,mode,axis,group,models,diagnosis=False):
    y=data.y.to_numpy()
    metrics={}
    for model in models:
        p=data[model].to_numpy()
        if diagnosis:
            metrics[('high_p',model)]=(p>=.8).astype(float)
            continue
        metrics[('brier',model)]=(p-y)**2
        metrics[('error',model)]=((p>=.5)!=y).astype(float)
        metrics[('bias',model)]=p-y
        metrics[('gain',model)]=(data.Bstar.to_numpy()-y)**2-(p-y)**2
    if not diagnosis:
        metrics[('failed','obs')]=1-y
        metrics[('realizable','T7')]=(data.T2.to_numpy()-y)**2-(data.T7.to_numpy()-y)**2
        metrics[('oracle','T2')]=(data.T2.to_numpy()-y)**2-((data[WINDOWCOLS].to_numpy()-y[:,None])**2).min(1)
    return [dict(dataset=source,mode=mode,axis=axis,group=group,metric=name,model=model,**s)
       for (name,model),s in boot(data,metrics).items()]

def diagnostics(data,source,mode):
    total=rows(data,source,mode,'all','all',MODELS)
    for name in ['gap','kc_gap','volatility','streak']:
        for key,d in data.groupby(name):
            total+=rows(d,source,mode,name,key,MODELS)
    for cohort,sub in [('window',data),('equal_support',data[data.L>=50])]:
        if sub.empty: continue
        # In each window T2 is refit with only that many blocks. T3 and T6 use full memory.
        res=boot(sub,{(w,m):(sub[('W'+w if m=='T2' else m)].to_numpy()-sub.y.to_numpy())**2
                 for w in WINDOWS for m in ['T0','T1','T2','T3','T6','T7','Bstar']})
        for (w,m),s in res.items():
            total.append(dict(dataset=source,mode=mode,axis=cohort,group=w,metric='brier',model=m,**s))
        for w in WINDOWS:
            d=sub if w=='ALL' else sub[sub.L>=int(w)]
            total.append(dict(dataset=source,mode=mode,axis=cohort,group=w,metric='support',model='obs',
                   n=len(d),N=d.u.nunique(),value=float(sub.L.clip(upper=None if w=='ALL' else int(w)).mean())))
    return total

def summarize(d,source,mode):
    out=[]
    y=d.y.to_numpy()
    for model in MODELS:
        p=d[model].to_numpy().clip(1e-6,1-1e-6)
        z=np.log(p/(1-p))[:,None]
        fit=LogisticRegression(C=np.inf,tol=1e-7,max_iter=500).fit(z,y)
        bucket=np.minimum(9,(10*p).astype(int))
        out.append(dict(dataset=source,mode=mode,model=model,n=len(d),N=d.u.nunique(),
            event_brier=float(np.mean((p-y)**2)),event_auc=roc_auc_score(y,p),
            event_log_loss=float(-np.mean(y*np.log(p)+(1-y)*np.log1p(-p))),
            event_ece=float(np.abs(np.bincount(bucket,weights=p-y)).sum()/len(p)),
            calibration_intercept=fit.intercept_[0],calibration_slope=fit.coef_[0]))
    return out

def run_one(name):
    frame,tags,meta=read(name)
    log(name,'loaded')
    H,g=hist(frame,tags)
    log(name,'history')
    records=[]; overall=[]; gold=[]
    for mode in ['primary','full','calendar','relaxed']:
        if mode=='relaxed': H,g=hist(frame,tags,True)
        d,gg,_,info=fit(frame,H,g,mode)
        meta[mode]=info
        if d is None: continue
        if mode=='primary': gold=[gg]
        records+=diagnostics(d,name,mode)
        overall+=summarize(d,name,mode)
        d.to_csv(OUT/f'oof_predictions/t2_{name}_{mode}.csv.gz',index=False,float_format='%.10g',compression={'method':'gzip','compresslevel':1,'mtime':0})
        log(name,mode,'results saved')
        pd.DataFrame(records).to_csv(OUT/f't2_{name}.csv',index=False)
        # Rotate folds for terminal-only XES diagnostic before relaxed KC overrides strict histories.
        if mode=='primary' and name==SOURCE[0]:
            for fold in range(4):
                _,gg,_,foldmeta=fit(frame,H,g,mode,fold)
                meta['terminal_fold_'+str(fold)]=foldmeta
                gold.append(gg)
            gd=pd.concat(gold)
            assert len(gd)==1000 and gd.u.nunique()==1000 and gd.y.eq(0).all()
            gd.to_csv(OUT/'oof_predictions/t2_terminal.csv',index=False,float_format='%.10g')
            for key,diag in gd.groupby('diagnosis'):
                records+=rows(diag,name,mode,'diagnosis',key,MODELS,True)
        (OUT/f't2_{name}_manifest.json').write_text(json.dumps(meta,indent=2))
    pd.DataFrame(records).to_csv(OUT/f't2_{name}.csv',index=False)
    pd.DataFrame(overall).to_csv(OUT/f't2_{name}_event_metrics.csv',index=False)

def main():
    for n in SOURCE: run_one(n)
    from src.track2_report import make_report
    make_report()

if __name__=='__main__': main()
