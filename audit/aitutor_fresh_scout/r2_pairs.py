"""Paired official pre/post bank, all main arms. Usage: python3 r2_pairs.py /path/to/sb.git
Only aggregate exports. Fit no prediction model. Descriptive group differences are adjusted for pretest score and form.
"""
import sys,subprocess as sp,csv,io,tarfile,collections as C, re,json
import numpy as np
from sb_probe import rev
repo=sys.argv[1]
def read(section):
    bank={i['question_id']:i for i in csv.DictReader(io.StringIO(sp.check_output(['git','-C',repo,'show',rev+':question_bank_'+section+'.csv']).decode()))}
    p=sp.Popen(['git','-C',repo,'archive',rev,'1_main_leaderboard_data/gre_'+section],stdout=sp.PIPE)
    d=C.defaultdict(dict)
    with tarfile.open(fileobj=p.stdout,mode='r|') as a:
        for f in a:
            if not f.isfile() or '/student_data/' not in f.name: continue
            name=f.name.split('/')[-1];key='/'.join(f.name.split('/')[1:4])
            if name not in ('pretest_responses.csv','posttest_responses.csv','student.json'):continue
            s=a.extractfile(f).read().decode()
            if name.endswith('.json'): d[key]['form']=json.loads(s)['assessment_form_order'];continue
            r=sorted(csv.DictReader(io.StringIO(s)),key=lambda i:int(bank[i['question_id']]['pair']))
            assert [int(bank[i['question_id']]['pair']) for i in r]==list(range(1,28))
            d[key][name[:3]]=np.array([int(i['is_correct']) for i in r])
    assert p.wait()==0
    return bank,d
def overlap(x,y):
    # sorensen-dice multiset token overlap (numbers normalized), stimulus included
    def tokens(q):
        s=q.get('stimulus','')+' '+q['question']
        return C.Counter(re.findall(r'[a-z]+|#|[+*/=<>^%-]',re.sub(r'[0-9]+','#',s.lower())))
    a=tokens(x);b=tokens(y)
    return 2*sum((a&b).values())/(sum(a.values())+sum(b.values()) or 1)
def auc(h,y):
    pos,neg=h[y==0],h[y==1]
    if not len(pos)*len(neg):return np.nan
    v=pos[:,None]-neg
    return (np.sum(v>1e-9)+.5*np.sum(abs(v)<=1e-9))/v.size
def boot(x,rng):
    z=np.array(x)*100
    lo,hi=np.quantile(z[rng.integers(0,len(z),(5000,len(z)))].mean(1),[.025,.975])
    return '%.2f[%.2f,%.2f]'%(z.mean(),lo,hi)
def effect(Y,F,P,G,a,b):
    take=(G==a)|(G==b)
    u=(P.mean(1)[take]-.5);h=F[take]
    X=np.column_stack([np.ones(len(u)),u,u*u,h,(G[take]==a).astype(float)])
    # HC2 sandwich for session-level outcomes
    w=np.linalg.solve(np.einsum('ij,ik->jk',X,X),X.T)
    assert np.max(np.abs(np.einsum('ij,jk->ik',w,X)-np.eye(X.shape[1])))<1e-7
    y=Y[take];beta=np.einsum('ij,j->i',w,y);res=y-np.einsum('ij,j->i',X,beta)
    sd=np.sqrt(np.sum((w[-1]*res)**2/(1-np.einsum('ij,ji->i',X,w))))
    return '%.2f[%.2f,%.2f]'%(100*beta[-1],100*(beta[-1]-1.96*sd),100*(beta[-1]+1.96*sd))
if __name__=='__main__':
    rng=np.random.default_rng(20261217)
    for section in ('quant','verbal'):
        bank,d=read(section)
        pairs=sorted([(i,j) for i in bank.values() for j in bank.values() if i['form']=='P' and j['form']=='Q' and i['pair']==j['pair']],key=lambda p:int(p[0]['pair']))
        print(rev,section,'same-labels',[(f,sum(i[f]==j[f] for i,j in pairs),len(set(i[f] for i,j in pairs))) for f in ['skill','subskill','difficulty','format']])
        S=np.array([overlap(i,j) for i,j in pairs])
        hi,lo=np.argsort(S,kind='stable')[-9:],np.argsort(S,kind='stable')[:9]
        print('overlap',np.round(S,2),'top',hi+1,'bottom',lo+1)
        K=list(d);P=np.stack([d[k]['pre'] for k in K]);Y=np.stack([d[k]['pos'] for k in K])
        G=np.array([k.split('/')[1].split('_')[0] for k in K]);F=np.array([d[k]['form'] for k in K]);print(C.Counter(zip(G,F)));F=(F==F[0]).astype(int)
        Z=Y-P;miss=(1-P);fix=(miss*Y).sum(1)/miss.sum(1);loss=(P*(1-Y)).sum(1)/P.sum(1)
        contrast=Z[:,hi].mean(1)-Z[:,lo].mean(1)
        for a in ['ai','human','control']:
            t=G==a
            print(a,'n,pre,post,gain,matched_pre_wrong->right,pre_right->wrong (student-macro),low-gain,high-gain',t.sum(),*(round(x[t].mean()*100,2) for x in (P,Y,Z,fix,loss,Z[:,lo],Z[:,hi])))
        for label,z in [('total gain',Z.mean(1)),('pre_wrong to right',fix),('pre_right to wrong',loss),('low-overlap gain',Z[:,lo].mean(1)),('high-overlap gain',Z[:,hi].mean(1)),('high-low differential gain',contrast)]:
            print(label,'ANCOVA AI-ctrl/AI-human/human-ctrl',*[effect(z,F,P,G,a,b) for a,b in [('ai','control'),('ai','human'),('human','control')]])
        # independent official-pair positive control. Exclude self in group, benchmark against pretest marginal matched peer difficulty.
        ix=C.defaultdict(list)
        for i in np.where(G=='ai')[0]:ix[(F[i],P[i].sum())].append(i)
        out=[];other=[]
        for k,ids in ix.items():
            if len(ids)<2:continue
            for i in ids:
                peers=[l for l in ids if l!=i]
                q=miss[peers].mean(0);y=Y[i]
                if min(y.sum(),27-y.sum())==0:continue
                gen=auc(q,y);own=auc(miss[i],y);plus=auc((q+miss[i])/2,y)
                swap=np.mean([auc((q+miss[l])/2,y) for l in peers])
                # Symmetric cohort conditioning (same common q for true and peer scoring).
                common=miss[ids].mean(0);x=auc((common+miss[i])/2,y)
                swap2=np.mean([auc((common+miss[l])/2,y) for l in peers])
                # stronger exogenous reference = PRE-test miss rate on the exact target question in the other order
                sameitem=miss[(G=='ai')&(F!=F[i])&(P.sum(1)==P[i].sum())].mean(0)
                assert np.all(np.isfinite(sameitem))
                base=auc(sameitem,y);t=[]
                for weight in (.05,.1,.2,.5):
                    v=auc((1-weight)*sameitem+weight*miss[i],y)
                    u=np.mean([auc((1-weight)*sameitem+weight*miss[l],y) for l in peers])
                    t.extend([v-base,v-u])
                other.append([base]+t)
                out.append([gen,own,plus,plus-gen,plus-swap,x-auc(common,y),x-swap2])
        print('AI posttest ranking eligible, pre-peer-difficulty/own/avg/+vs-peer-diff/+vs-swap/common+vs-diff/common+vs-swap',len(out),*[boot(v,rng) for v in zip(*out)])
        print('same post item PRE benchmark, +own vs base, +own vs peers, weights .05,.1,.2,.5',*[boot(v,rng) for v in zip(*other)])
