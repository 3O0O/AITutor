"""Post-hoc stress tests on exploratory priority interaction. Same dependencies as r2_priority.py.
Do not treat repeated re-splits as independent trials. All endpoint data have been seen."""
from r2_pairs import *
from sb_probe import sessions
import hashlib
def rankgap(x):
    # equal total weights across top and bottom third within missed questions
    n=len(x);m=n//3
    def top(x):
        b=np.sort(x)[-m]
        tt=x==b;gt=x>b
        return (gt.astype(float)+tt*(m-gt.sum())/tt.sum())/m
    return top(x)-top(-x)
def beta(y,t):
    X=np.column_stack([np.ones(t.sum()),u[t],u[t]**2,F[t]=='P',G[t]=='ai'])
    if len(set(F[t]))==1: X=np.delete(X,3,axis=1)
    w=np.linalg.solve(np.einsum('ij,ik->jk',X,X),X.T)[-1]
    return np.einsum('i,i->',w,y[t])*100
def rr(v):return np.round(v,2)
rep=set(i['student_id'] for i in csv.DictReader(io.StringIO(sp.check_output(['git','-C',repo,'show',rev+':6_population_demographics/repeat_participant_sessions.csv']).decode())))
plan={k:d['lesson_plan_including_practice_problems']['concepts'] for k,d in sessions()}
for sec in ['quant','verbal']:
    bank,d=read(sec);K=list(d)
    toq={i['source_question_id']:i['question_id'] for i in bank.values()};toq.update({i:i for i in bank})
    G=np.array([k.split('/')[1].split('_')[0] for k in K]);F=np.array([d[k]['form'][0] for k in K])
    P=np.stack([d[k]['pre'] for k in K]);Y=np.stack([d[k]['pos'] for k in K]);M=1-P;u=P.mean(1)-.5
    T=[];ok=[];bad=0
    scores={l:np.zeros_like(P,dtype=float) for l in ['inv','first','rank','minute']}
    for i,k in enumerate(K):
        anon=sec+':main:'+k.split('/')[-1]
        if G[i]=='human':
            loc=rev+':1_main_leaderboard_data/'+k
            prof=json.loads(sp.check_output(['git','-C',repo,'show',loc+'/student_data/student.json']))
            assert prof['student_id']==anon
            T.append(prof['human_tutor_id']);ok.append(anon not in rep and not prof.get('unexpected_ai_tutoring_content_delivered',False))
            if prof['human_lesson_plan_available']: plan[k]=json.loads(sp.check_output(['git','-C',repo,'show',loc+'/human_lesson_plan_data/lesson_plan.json']))['concepts']
        else:T.append(k.split('/')[1]);ok.append(anon not in rep)
        for c in plan.get(k,[]):
            ev=set(c.get('pretest_evidence',[]) or []);q=[toq[t] for t in ev if t in toq and toq[t][0]==F[i]]
            if G[i]=='human':bad+=len(ev)-len(q)
            r=c['priority_rank']
            for t in q:
                j=int(bank[t]['pair'])-1
                scores['inv'][i,j]=max(scores['inv'][i,j],1/r)
                scores['first'][i,j]=max(scores['first'][i,j],int(r==1))
                scores['rank'][i,j]=max(scores['rank'][i,j],(1+len(plan[k])-r)/len(plan[k]))
                scores['minute'][i,j]+=float(c['allotted_minutes'] or 0)/len(ev)
    T=np.array(T);ok=np.array(ok)
    print(rev,sec,'humans with linked rank, bad human links',sum((G=='human')&(scores['inv'].sum(1)>0)),bad,'clean cohort',C.Counter(G[ok]))
    def get_weights(raw,des,omit=-1):
        s=np.zeros_like(raw);w=np.zeros_like(raw)
        for f in ['P','Q']:
            t=(F==f)&des;den=M[t].sum(0)
            assert min(den)>0
            s[F==f]=(raw[t]*M[t]).sum(0)/den
        for i in range(len(G)):
            valid=(M[i]==1)&(np.arange(27)!=omit)
            if valid.sum()>=3:w[i,valid]=rankgap(s[i,valid])
        return w
    def evalw(w,eligible,full=False,details=False):
        z=(Y*w).sum(1)
        t=eligible&(G!='control')&(abs(w).sum(1)>1e-8)
        value=beta(z,t)
        if full:
            print('n',C.Counter(G[t]),'AI-H, AI-C, H-C',rr([value,beta(z,eligible&(G!='human')&(abs(w).sum(1)>1e-8)),100*float(effect(z[eligible],(F[eligible]=='P').astype(int),P[eligible],G[eligible],'human','control').split('[')[0])/100]))
            print('P,Q',rr([beta(z,t&(F==f)) for f in ['P','Q']]),'leave-one-human-tutor range',rr(np.quantile([beta(z,t&(T!=a)) for a in sorted(set(T[G=='human']))],[0,1])))
            for h in ('ai','human'):
                v=t&(G==h)&(scores['inv'].sum(1)>0)
                print('planning differences for',h,v.sum(),'inv/first/min',np.round([np.mean((scores[m][v]*w[v]).sum(1)) for m in ['inv','first','minute']],3))
            if details:
                print('leave-one-AI-model range',rr(np.quantile([beta(z,t&(T!=a)) for a in sorted(set(T[t&(G=='ai')]))],[0,1])))
                per=[]
                for a in sorted(set(T[t&(G=='ai')])):
                    per.append(beta(z,t&((G=='human')|(T==a))))
                print('model vs all H range, #negative',rr(np.quantile(per,[0,.5,1])),sum(x<0 for x in per))
        return value
    def design(k):
        return (G=='ai')&np.array([int(hashlib.sha256(('priority-v'+str(k)+'/'+s).encode()).hexdigest(),16)%2==0 for s in K])
    ref=design(1)
    for orig in (True,False):
        des=(ref if orig else ((G=='ai')&~ref))
        print('original?',orig)
        w=get_weights(scores['inv'],des)
        print('raw contrast all');evalw(w,~des,True)
        print('clean contrast');evalw(w,~des&ok,True,True)
        print('drop one pair clean min,max',rr(np.quantile([evalw(get_weights(scores['inv'],des,j),~des&ok) for j in range(27)],[0,1])))
    for key in scores:
        vals=[]
        for i in range(1,22):
            des=design(i);w=get_weights(scores[key],des)
            vals.append(evalw(w,~des&ok))
        print(key,'21 splits clean AI-human high vs low: min, quartiles,max,count negatives',rr(np.quantile(vals,[0,.25,.5,.75,1])),sum(v<0 for v in vals))
    from r2_priority_checks import checks
    checks(sec,bank,ok,T,F,P,Y,M,G,scores,ref,beta,rankgap)
