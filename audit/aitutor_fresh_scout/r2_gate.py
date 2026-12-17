"""Post-hoc final check. See r2_gate.md for internal go/stop rule.
python3 r2_gate.py repo.git path/to/quant_reviewed_lesson_plans.json
"""
from r2_pairs import *
import hashlib
rng=np.random.default_rng(20261217)
def git(path):return sp.check_output(['git','-C',repo,'show',rev+':'+path])
def table(path):return list(csv.DictReader(io.StringIO(git(path).decode())))
rep={r['student_id'] for r in table('6_population_demographics/repeat_participant_sessions.csv')}
repplans={r['review_subject_id'] for r in table('6_population_demographics/repeat_participant_review_subjects.csv')}
def weights(q,mask,within):
    if within is not None:
        p,l=np.where(mask[:,None]&mask[None,:]&(q[:,None]>q[None,:])&(within[:,None]==within[None,:]))
        if len(p):return (np.bincount(p,minlength=27)-np.bincount(l,minlength=27))/len(p)
        return np.zeros(27)
    n=mask.sum()//3
    def top(s):
        cut=np.sort(s[mask])[-n];gt=(s>cut)&mask;tie=(s==cut)&mask
        return (gt+tie*((n-gt.sum())/tie.sum()))/n
    return top(q)-top(-q)
def estimate(rows):
    t,g,f,u,y=zip(*rows);t=np.array(t);g=np.array(g);u=np.array(u);y=np.array(y)
    X=np.column_stack([np.ones(len(t)),g=='ai',np.array(f)=='P',u,u*u])
    def cross(h):
        x=X[h]
        return np.einsum('ij,ik->jk',x,x),np.einsum('ij,i->j',x,y[h])
    z=np.linalg.solve(*cross(g!='control'))[1]*100
    both=[]
    for a in ['ai','human']:
        cells=sorted(set(t[g==a]));n=len(cells)
        indices=rng.integers(n,size=(5000,n))
        both.append([np.stack(c)[indices].sum(1) for c in zip(*(cross((g==a)&(t==b)) for b in cells))])
    s,l=[x+y for x,y in zip(*both)]
    ci=np.quantile(np.linalg.solve(s,l[...,None])[:,1,0]*100,[.025,.975])
    print('n',*[sum(g==a) for a in ['ai','human','control']],'unadj H-L pp',*(round(float(100*y[g==a].mean()),2) for a in ['ai','human','control']),'adjusted AI-human + cluster interval',np.round([z,*ci],2))
    return z,ci[1]
for sec in ['quant','verbal']:
    bank,d=read(sec)
    path='2_human_ai_vs_ai_lesson_plan_rubric_grading_data/gre_'+sec+'/'
    p=git(path+'reviewed_lesson_plans.json')
    if p.startswith(b'version '):
        body=open(sys.argv[2],'rb').read();assert hashlib.sha256(body).hexdigest().encode() in p;p=body
    plans=C.defaultdict(list);ids={i['source_question_id']:i for i in bank.values()};ids.update(bank)
    bad=0
    for r in json.loads(p)['plans']:
        if r['lesson_plan_kind']!='comparison_only_ai_plan':continue
        key=r['source_review_subject_id']
        if key in repplans:continue
        s=np.zeros(27)
        for c in r['plan_as_stored']['concepts']:
            for v in c['pretest_evidence']:
                if v not in ids:bad+=1;continue
                j=int(ids[v]['pair'])-1;s[j]=max(s[j],1/c['priority_rank'])
        plans[key].append(s)
    skip=set();num=C.defaultdict(lambda:np.zeros(27));den=C.defaultdict(lambda:np.zeros(27))
    for r in table(path+'review_subject_pretest_responses.csv'):
        k=r['review_subject_id'];skip.add(r['student_id'])
        if k in repplans or r['is_correct']=='1':continue
        assert k in plans
        i=ids[r['source_question_id']];j=int(i['pair'])-1;f=i['form']
        num[f][j]+=np.mean([a[j] for a in plans[k]]);den[f][j]+=1
    print(sec,'ref students/plans',len(plans),sum(map(len,plans.values())),'wrong pool size min',min(a.min() for a in den.values()),'bad evidence',bad)
    assert min(a.min() for a in den.values())>0
    data=C.defaultdict(list)
    for k,i in d.items():
        sid=sec+':main:'+k.split('/')[-1];t=k.split('/')[1];g=t.split('_')[0]
        if sid in skip or sid in rep:continue
        if g=='human':
            h=json.loads(git('1_main_leaderboard_data/'+k+'/student_data/student.json'))
            if h.get('unexpected_ai_tutoring_content_delivered',False):continue
            t=h['human_tutor_id']
        f=i['form'][0];q=num[f]/den[f];pre=i['pre']==1;post=i['pos'];skill=np.array([j['skill'] for j in sorted((b for b in bank.values() if b['form']==f),key=lambda b:int(b['pair']))])
        for label,m,v in [('wrong',~pre,None),('correct',pre,None),('skill',~pre,skill)]:
            w=weights(q,m,v)
            if abs(w).sum()>1e-8:data[label].append((t,g,f,pre.mean(),sum(post*w)))
    out=[]
    for label in ['wrong','correct','skill']:
        print(label,end=' ');out.append(estimate(data[label]))
    (a,hi),(b,_),(c,_)=out
    print('go',a<=-8 and hi<0 and a-b<=-5 and c<=-3,'stop',a>-5 or abs(a-b)<3 or abs(c)<2)
