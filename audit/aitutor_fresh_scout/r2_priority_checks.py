"""Called by r2_priority_stress.py; post-hoc falsification controls."""
import numpy as np
def checks(sec,bank,ok,T,F,P,Y,M,G,scores,design,beta,rankgap):
    rng=np.random.default_rng(20261217)
    B={f:sorted([i for i in bank.values() if i['form']==f],key=lambda i:int(i['pair'])) for f in ['P','Q']}
    def field(h):return np.array([[h(t) for t in B[f]] for f in F])
    diff=field(lambda i:int(i['difficulty']));skill=field(lambda i:i['skill'])
    fmt=field(lambda i:i['format']);order=field(lambda i:int(i.get('presented_order') or i['pair']))
    print('Posthoc specificity tests; each comparison = adjusted AI-human difference on within-person high minus low pp')
    for label,des in [('orig',design),('reverse',(G=='ai')&~design)]:
        des=des&ok
        # repeat participants now also excluded on the reference side
        t=(~des)&ok&(G!='control')
        v=np.zeros_like(Y,dtype=float);miss=v.copy()
        for f in ['P','Q']:
            i=(F==f)&des
            s=(scores['inv'][i]*M[i]).sum(0)/M[i].sum(0)
            v[F==f]=s;miss[F==f]=M[i].mean(0)
        def gap(crit,m,subset=None):
            w=np.zeros_like(v)
            for i in np.where(t)[0]:
                e=m[i].astype(bool)
                if subset is None:
                    if sum(e)>=3:w[i,e]=rankgap(crit[i,e])
                else:
                    # equally weight all ordered comparable pairs, plus weight on more highly ranked
                    j,k=np.where(e[:,None]&e[None,:]&(crit[i,:,None]>crit[i,None,:])&(subset[i,:,None]==subset[i,None,:]))
                    if len(j):w[i]=(np.bincount(j,minlength=27)-np.bincount(k,minlength=27))/len(j)
            return w
        def delta(w):
            a=t&(abs(w).sum(1)>1e-8)
            return round(beta((Y*w).sum(1),a),2),int((a&(G=='ai')).sum()),int((a&(G=='human')).sum())
        print(label,'primary,pre-correct placebo',delta(gap(v,M)),delta(gap(v,P)))
        print('controls negative-order,hard,high pre-error rate',*[delta(gap(c,M)) for c in (-order,diff,miss)])
        print('all ordered pairs: unrestricted/same-skill/same-format/same-difficulty/same skill+diff',*[delta(gap(v,M,z)) for z in (M,skill,fmt,diff,np.char.add(skill,diff.astype(str)))])
        # Conditional on item set and fixed reference. Resample teacher clusters and AI configurations.
        s=(Y*gap(v,M)).sum(1)
        X=np.column_stack([np.ones(len(G)),P.mean(1),P.mean(1)**2,F=='P',G=='ai'])
        def cross(h):
            xx=X[h];return np.einsum('ij,ik->jk',xx,xx),np.einsum('ij,i->j',xx,s[h])
        accum=[]
        for g in ('ai','human'):
            pairs=[cross(t&(T==a)) for a in sorted(set(T[t&(G==g)]))]
            n=len(pairs);ind=rng.integers(n,size=(5000,n))
            accum.append([np.stack(z)[ind].sum(1) for z in zip(*pairs)])
        a,b=[x+y for x,y in zip(*accum)]
        coef=np.linalg.solve(a,b[...,None])[:,-1,0]*100
        print('n clusters',*[len(set(T[t&(G==g)])) for g in ('ai','human')],'teacher+AI cluster bootstrap pct',np.round(np.quantile(coef,[.025,.5,.975]),2))
        # Predictive specificity against random priority maps. Not a randomization test of treatment assignment.
        ix=np.where(t)[0];XX=X[ix]
        cc=np.linalg.solve(np.einsum('ij,ik->jk',XX,XX),XX.T)[-1]
        def linear(i):return 100*np.einsum('i,i->',cc,i)
        obs=linear(s[ix]);print('observed',round(obs,3))
        for restrict in ['none','skill','difficulty']:
            n=2000
            pr=np.tile(np.arange(27),(n,1));classes={'none':np.zeros(27),'skill':skill[0],'difficulty':diff[0]}[restrict]
            for c in sorted(set(classes)):
                ids=np.where(classes==c)[0]
                pr[:,ids]=ids[np.argsort(rng.random((n,len(ids))),axis=1)]
            # shuffle pair labels together in both forms; exact inverse-rank ties random on placebo maps
            est=np.zeros(n)
            for j,i in enumerate(ix):
                ids=np.where(M[i])[0];k=len(ids)//3
                z=v[i,pr[:,ids]]+rng.random((n,len(ids)))*1.e-12
                y=Y[i,ids][np.argsort(z,axis=1)]
                est+=100*cc[j]*(y[:,-k:].mean(1)-y[:,:k].mean(1))
            print('map permutation',restrict,'95% range p(|placebo|>=|obs|)',np.round(np.quantile(est,[.025,.975]),2),round((1+sum(abs(est)>=abs(obs)))/(n+1),4))
