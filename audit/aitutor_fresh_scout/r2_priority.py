"""Independent StudentBench plan priorities: can average AI priorities predict where tutoring adds value?
Use hash-selected AI half only to compute minute/priority reference, remaining AI, controls and humans as outcome cohorts.
Run as python3 r2_priority.py /path/to/sb.git. All scores are exploratory, no policy evaluation.
"""
import numpy as np, collections as C, hashlib
from sb_probe import sessions,rev
from r2_pairs import read,effect
plan={k:d['lesson_plan_including_practice_problems']['concepts'] for k,d in sessions()}
for sec in ['quant','verbal']:
    bank,d=read(sec)
    toq={i['source_question_id']:i['question_id'] for i in bank.values()};toq.update({i:i for i in bank})
    K=list(d);g=np.array([k.split('/')[1].split('_')[0] for k in K])
    # one-way split by session key, never look at designer outcomes
    design=np.array([t=='ai' and int(hashlib.sha256(('priority-v1/'+k).encode()).hexdigest(),16)%2==0 for k,t in zip(K,g)])
    F=np.array([d[k]['form'][0] for k in K]);P=np.stack([d[k]['pre'] for k in K]);Y=np.stack([d[k]['pos'] for k in K])
    M=1-P;D=np.stack([[int(r['difficulty']) for r in sorted([i for i in bank.values() if i['form']==f],key=lambda i:int(i['pair']))] for f in F])
    assert min(M.sum(1))>=3
    minutes=np.zeros(M.shape);priority=np.zeros(M.shape);bad=0
    for i,k in enumerate(K):
        if g[i]!='ai': continue
        for c in plan[k]:
            ev=set(c['pretest_evidence']);q=[toq[t] for t in ev if t in toq and toq[t][0]==F[i]]
            bad+=len(ev)-len(q)
            for t in q:
                j=int(bank[t]['pair'])-1
                minutes[i,j]+=float(c['allotted_minutes'])/len(ev)
                priority[i,j]=max(priority[i,j],1/c['priority_rank'])
    U=~design
    print(rev,sec,'designer',sum(design),'comparison',C.Counter(g[U]),'bad links',bad)
    for label,raw in [('minutes',minutes),('priority',priority),('difficulty',D)]:
        score=np.zeros_like(minutes)
        for f in ['P','Q']:
            t=(F==f)&design
            assert min(M[t].sum(0))>0
            score[F==f]=(raw[t]*M[t]).sum(0)/M[t].sum(0)
        def weights(i):
            # average over all orderings of ties
            z=score[i];elig=M[i].astype(bool);m=elig.sum()//3
            def top(x):
                b=np.sort(x[elig])[-m]
                tt=(x==b)&elig;gt=(x>b)&elig
                return (gt.astype(float)+tt*(m-gt.sum())/tt.sum())/m
            return top(z),top(-z)
        hi,lo=map(np.stack,zip(*(weights(i) for i in range(len(g)))))
        T=U&(g=='ai')
        def means(k):return np.round([np.sum(w[T]*k[T],1).mean() for w in [hi,lo]],3)
        print(label,'mean actual allocated min H,L',means(minutes),'inv-rank',means(priority),'nominal diff',means(D))
        out=[]
        for w in [hi,lo,hi-lo]:
            z=np.sum(w*Y,1)
            out.append(z)
            print('matched-post right pct by AI,control,human',np.round([100*z[(g==a)&U].mean() for a in ['ai','control','human']],2),'AI-control,AI-human',*[effect(z[U],(F[U]=='P').astype(int),P[U],g[U],'ai',b) for b in ['control','human']])
        if label=='minutes':ref=out[-1]
        if label=='difficulty':
            print('minutes vs difficulty: differential',effect((ref-out[-1])[U],(F[U]=='P').astype(int),P[U],g[U],'ai','control'))
