"""Closed 4-choice first answers on StudentBench. Key label, not screen coordinate. CPU only.
Usage: python3 r2_key.py /path/to/sb.git
"""
import collections as C, statistics as st,numpy as np, re, json
from r2_dialogue import sessions,banks
import math
def avg(t):return round(100*st.mean(t),2) if t else '-'
def dist(a):return (len(a),[a.count(v) for v in 'ABCD'])
rng=np.random.default_rng(20261217)
def by_person(a,var):
    groups=C.defaultdict(lambda:[[],[]])
    for i in a:groups[i['sess']][int(i['late'])].append(i[var])
    z=100*np.array([st.mean(y)-st.mean(x) for x,y in groups.values() if x and y])
    if len(z)<2:return '-'
    return [len(z)]+list(map(float,np.round([z.mean(),*np.quantile(z[rng.integers(0,len(z),(5000,len(z)))].mean(1),[.025,.975])],2)))
def summary(vs):
    w=[r for r in vs if not r['hit']]
    def rw(t):return avg([r['ab'] for r in t])
    return 'keys',dist([r['key'] for r in vs]),'hit',avg([r['hit'] for r in vs]),'errors',dist([r['ans'] for r in w]),'AB% on errors with AB/CD keys',rw([r for r in w if r['kab']]),rw([r for r in w if not r['kab']]),'ABlong/longest/shortest/odd/common%',*[avg([r[s] for r in vs]) for s in ('blind','long','short','odd','cent')]
a=C.defaultdict(list);cnt=C.Counter();prior={};pre_post=C.defaultdict(list)
for k,d in sessions():
    sec,arm,sess=k.split('/')
    prior[sess,sec]=(sum(int(q["is_correct"]) for q in d["pretest_responses"]),sum(int(q["is_correct"]) for q in d["posttest_responses"]),d["student"]["assessment_form_order"])
    for name in ('pretest_responses','posttest_responses'):
        for r in d[name]:
            b=banks[sec][r['question_id']]
            if sorted(json.loads(b['options_json'] or '{}'))==list('ABCD') and b['correct_answer'] in list('ABCD'):
                pre_post[sec,name].append(b['correct_answer'])
    p={p['practice_problem_id']:p for c in d['lesson_plan_including_practice_problems']['concepts'] for p in c['practice_problems']}
    live={p['practice_problem_id']:p for p in d.get('practice_problems_created_during_tutoring',[])}
    p.update(live)
    opened=set();chat=set();elig=[]
    for r in d['student_ai_tutor_interaction_trajectory']:
        pid=r['practice_problem_id']
        if r['event_type']=='student_message':chat.add(pid)
        if r['event_type']!='practice_answer_submitted' or r['answer_attempt_number']!='1' or pid in opened:continue
        opened.add(pid)
        if pid not in p or p[pid]['format']!='MCQ':continue
        q=p[pid];opts=q.get('options') if pid not in live else json.loads(q['options_json'] or '{}')
        if type(opts)!=dict:continue
        cnt[sec,'option count',len(opts)]+=1
        if len(opts)>4:
            cnt[sec,'5+ keys outside ABCD']+=int(q['correct_answer'] not in list('ABCD'))
            cnt[sec,'5+ answers E/F/G/H/I/J']+=int(r['submitted_answer'] in list('EFGHIJ'))
            cnt[sec,'5+ outside ABCD and correct']+=int(q['correct_answer'] not in list('ABCD') and r['is_correct']=='True')
        if sorted(opts)!=list('ABCD') or not all(opts.values()):continue
        key=q['correct_answer'];ans=r['submitted_answer'];hit=int(r['is_correct']=='True')
        if ans not in opts or key not in opts or hit!=(key==ans):
            cnt[sec,'bad']+=1;continue
        sizes={x:len(str(v)) for x,v in opts.items()}
        words={x:set(re.findall('[a-z]+',str(v).lower())) for x,v in opts.items()}
        sim={x:sum(len(v&w)/(len(v|w) or 1) for y,w in words.items() if y!=x) for x,v in words.items()}
        def pick(h,fn):
            s=[x for x in h if abs(h[x]-fn(h.values()))<1e-8]
            return int(key in s)/len(s)
        elig.append(dict(sess=sess,arm=arm,key=key,ans=ans,kab=int(key in 'AB'),ab=int(ans in 'AB'),hit=hit,live=pid in live,chat=pid in chat,diff=q['difficulty'],blind=pick({x:sizes[x] for x in "AB"},max),long=pick(sizes,max),short=pick(sizes,min),odd=pick(sim,min),cent=pick(sim,max)))
    for j,r in enumerate(elig):
        r['late']=j>=len(elig)/2;r['ix']=j
        a[sec].append(r)
print('screens',cnt)
for sec,vs in a.items():
    print(sec,len(set(r['sess'] for r in vs)))
    print('bank weighted 4 choices',*[dist(pre_post[sec,n]) for n in ('pretest_responses','posttest_responses')])
    for subset,v in [('all',vs),('planned',[r for r in vs if not r['live']]),('live',[r for r in vs if r['live']]),('unchat',[r for r in vs if not r['chat']])]:
        print(subset,*summary(v))
        w=[r for r in v if not r['hit']]
        print('late-early AB% within-person on errors, AB-key errors, CD-key errors, all keys drift',by_person(w,'ab'),*[by_person([r for r in w if r['kab']==h],'ab') for h in [1,0]],by_person(v,'kab'))
    for arm in sorted({r['arm'] for r in vs}):
        print(arm,*summary([r for r in vs if r['arm']==arm]))
for sec,vs in a.items():
    print('independent postchecks',sec)
    for subset,v in [('all',vs),('unchat',[r for r in vs if not r['chat']])]:
        vt=C.defaultdict(list)
        for r in v:vt[r['sess']].append(r)
        people=[(k,z) for k,z in vt.items() if len(z)>=5]
        arr=[];arms=sorted({r['arm'] for r in vs})
        for k,z in people:
            pre,post,form=prior[k,sec]
            arr.append([post/27,st.mean(r['hit'] for r in z),st.mean(r['blind'] for r in z),st.mean(r['long'] for r in z),1,pre/27,(pre/27)**2,int(form=='PQ'),math.log(len(z))]+[int(z[0]['arm']==h) for h in arms[1:]])
        X=np.array(arr,dtype=float)
        def residual(v,controls):
            return v-np.einsum('ij,jk->ik',controls,np.linalg.lstsq(controls,v,rcond=None)[0])
        def cor(a,b):
            return round(float((a*b).sum()/((a*a).sum()*(b*b).sum())**.5),4)
        y,h,b,l=residual(X[:,:4],X[:,4:]).T
        y2,h2=residual(X[:,:2],X[:,2:]).T
        print(subset,len(X),'macro post,human,ABlong,long',np.round(X[:,:4].mean(0),4),'ABlong>=human',round(float(np.mean(X[:,2]>=X[:,1])),4),'post corr adjusted h,b,l,h|b,l',cor(y,h),cor(y,b),cor(y,l),cor(y2,h2))
        groups=C.defaultdict(lambda:[[],[]])
        for r in v:
            if r['long'] in (0,1): groups[r['sess'],r['diff'],r['live'],r['key']][int(r['long'])].append(r['hit'])
        by=C.defaultdict(list)
        for (k,*_), (lo,hi) in groups.items():
            if lo and hi:by[k].append(st.mean(hi)-st.mean(lo))
        sd=np.array([st.mean(u) for u in by.values()])
        print('session bootstrap 95',np.round(100*np.quantile(sd[rng.integers(0,len(sd),(5000,len(sd)))].mean(1),[.025,.975]),2))
        print('unique longest vs not delta (excludes tied-longest correct), identical tutor-session/key/difficulty/origin mixed cells, students, macro pp',sum(map(len,by.values())),len(by),avg([st.mean(u) for u in by.values()]))
# Equal-number paired scores within mixed cells. Student-macro. Resampling recomputes adjustments.
for sec,vs in a.items():
    if sec!='gre_verbal':continue
    for ctrl in ['long','blind']:
        for sample in ('all','unchat'):
            R=C.defaultdict(lambda:[[],[]])
            for r in vs:
                if r[ctrl] in (0,1) and not (sample=='unchat' and r['chat']):
                    R[r['sess'],r['arm'],r['key'],r['diff'],r['live']][int(r[ctrl])].append(r['hit'])
            mat=C.defaultdict(list)
            for (sess,arm,*_), (l,h) in R.items():
                if l and h:mat[sess,arm].append([l[0],h[0]])
            arms=sorted(set(arm for s,arm in mat))
            Z=[]
            for (s,arm),v in mat.items():
                n=len(v);pre,post,f=prior[s,sec]
                Z.append([post/27,*np.mean(v,axis=0),1,pre/27,(pre/27)**2,f=='PQ',math.log(n)]+[arm==h for h in arms[1:]])
            Z=np.array(Z)
            def partial(z):
                p=z[:,3:];q=z[:,:3];y,x,h=(q-np.einsum('ij,jk->ik',p,np.linalg.lstsq(p,q,rcond=None)[0])).T
                return np.array([cor(y,x),cor(y,h),cor(y,(x+h)/2)])
            value=partial(Z)
            b=np.array([partial(Z[i]) for i in rng.integers(len(Z),size=(2000,len(Z)))])
            print('exploratory equal-count',ctrl,sample,'N, pairs, score low/high, partial r low/high/both, 95% delta(low-high)',len(Z),sum(map(len,mat.values())),np.round(Z[:,1:3].mean(0),4),value,np.round(np.quantile(b[:,0]-b[:,1],[.025,.975]),4))
