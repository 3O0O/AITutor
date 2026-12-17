"""Zero-fit within-session checks. Usage: python3 r2_profile.py /path/to/sb.git
Python 3.9, numpy. Inputs are pretest and lesson fields only. No transcript written."""
import numpy as np, collections as C, statistics, subprocess, sys, re, math, csv,io
from sb_probe import sessions, rows, rev
bank={r['question_id']:r for r in csv.DictReader(io.StringIO(subprocess.check_output(['git','-C',sys.argv[1],'show',rev+':question_bank_quant.csv']).decode()))}
src={r['source_question_id']:r for r in bank.values()}
def tok(a):
    return C.Counter(re.findall(r'[a-z]{3,}',a.lower()))
df=C.Counter(w for r in bank.values() for w in tok(r['question']))
def vec(a):
    z={w:(1+math.log(n))*math.log(55/(df[w]+1)) for w,n in tok(a).items() if w in df}
    v=sum(t*t for t in z.values())**.5 or 1
    return {k:y/v for k,y in z.items()}
def dot(a,b):return sum(v*b.get(k,0) for k,v in a.items())
gs=C.defaultdict(list)
cnt=C.Counter()
for k,d in sessions():
    if 'quant' not in k:continue
    p=sorted(d['pretest_responses'],key=lambda i:int(bank[i['question_id']]['pair']))
    form=p[0]['question_id'][0]
    profile=np.array([1-int(i['is_correct']) for i in p])
    clock=np.log1p([float(i['time_spent_seconds'] or 0) for i in p])
    plan=d['lesson_plan_including_practice_problems']['concepts']
    pp={c['practice_problems'][0]['practice_problem_id']:c for c in plan}
    a=rows(k,d)
    for r in a:
        c=pp[r['pid']];prob=c['practice_problems'][0];q=c['pretest_evidence']
        ids=[int(src[t]['pair'])-1 for t in q]
        assert all(src[t]['form']==form for t in q)
        if r['r']:
            cnt['graded']+=1;cnt['nlinks']+=len(ids);cnt['errlinks']+=sum(profile[ids])
            cnt['allerr']+=int(len(ids)>0 and all(profile[ids]));cnt['empty']+=int(not ids)
        r['ids']=ids
        v=vec(prob['practice_question_text']+' '+prob['solution'])
        r['v']=v
    gs[form,int(profile.sum())].append((a,profile,clock))
print('commit',rev,'strata',len(gs),'range',min(map(len,gs.values())),max(map(len,gs.values())),cnt)
def norm(v):
    return v/(v.sum() or 1.)
def pr(x):
    # grade-tie accuracy, robust to floating point
    return (x>1e-9)*1.+.5*(abs(x)<=1e-9)
results=C.defaultdict(list)
for (form,e),group in gs.items():
    n=len(group)
    if n<2: continue
    errs=np.stack([r[1] for r in group]);clock=np.stack([r[2] for r in group])
    pre=[bank[form+str(i+1)] for i in range(27)]
    B=[vec(t['question']) for t in pre]
    broad=np.array([norm(np.array([float(v['skill']==w['skill']) for v in pre])) for w in pre])
    for j,(a,_,_) in enumerate(group):
        V=np.stack([norm(np.bincount(r['ids'],minlength=27).astype(float)) for r in a])
        W=np.stack([norm(np.array([dot(v,r['v'])**2 for v in B])) for r in a])
        Z=errs-errs.mean(axis=0);T=clock-clock.mean(axis=0)
        generic=np.array([math.log(i['sol'])+.5*(i['fmt']=='SPR')+.25*i['diff'] for i in a])
        diff=np.array([r['diff'] for r in a]);sl=np.log([r['sol'] for r in a])
        # profile scores per sheet x observed and peer students
        mul=lambda a,b:np.einsum('ij,jk->ik',a,b)
        scores={'cited_raw':mul(V,errs.T),'cited':mul(V,Z.T),'skill':mul(mul(V,broad),Z.T),'lex':mul(W,Z.T),'time':mul(V,T.T)}
        assert all(np.isfinite(v).all() for v in scores.values())
        for label in ['all','nochat','matched','nochat_matched']:
            ids=[(l,h) for l,i in enumerate(a) for h,t in enumerate(a) if i['r'] and t['r'] and i['y']>t['y'] and ('nochat' not in label or not (i['chat'] or t['chat'])) and ('matched' not in label or (i['fmt']==t['fmt'] and i['diff']==t['diff']))]
            if not ids: continue
            l,h=map(np.array,zip(*ids))
            dat={'pairs':len(ids),'ndonor':n-1,'diff':pr(diff[l]-diff[h]).mean(),'sol':pr(sl[l]-sl[h]).mean(),'generic':pr(generic[l]-generic[h]).mean()}
            for mode,m in scores.items():
                u=m[l]-m[h];x=pr(u).mean(axis=0)
                dat[mode]=x[j];dat[mode+'_vs_peer']=x[j]-np.delete(x,j).mean()
                for weight in [.25,.5,1.]:
                    name=mode+str(weight)
                    xx=pr((generic[l]-generic[h])[:,None]+weight*u).mean(axis=0)
                    dat[name+'_uplift']=xx[j]-dat['generic'];dat[name+'_vs_peer']=xx[j]-np.delete(xx,j).mean()
                    if weight==.5:dat[name+'_vs_sol']=xx[j]-dat['sol']
            results[label].append(dat)
rng=np.random.default_rng(20261217)
for name,t in results.items():
    n=len(t);idx=rng.integers(0,n,(5000,n))
    print(name,n,'pairs',sum(d['pairs'] for d in t),'median peers',statistics.median(d['ndonor'] for d in t))
    def summary(field):
        z=100*np.array([d[field] for d in t])
        lo,hi=np.quantile(z[idx].mean(axis=1),[.025,.975])
        return '%.2f[%.2f,%.2f]'%(z.mean(),lo,hi)
    print('diff/sol/generic',*[summary(f) for f in ['diff','sol','generic']])
    print('mode | alone | alone-swap | generic+0.5*profile vs generic/peer/sol | uplift vs generic at .25 / 1')
    for mode in scores:
        print(mode,*[summary(mode+f) for f in ('','_vs_peer','0.5_uplift','0.5_vs_peer','0.5_vs_sol','0.25_uplift','1.0_uplift')])
