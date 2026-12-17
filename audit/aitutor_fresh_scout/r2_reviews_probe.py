"""Descriptive checks of anonymous StudentBench scores, no inference, fitting, or training.
Usage: python3 r2_reviews_probe.py /path/to/studentbench.git
Needs Python >=3.9 and a Git clone containing the pinned commit, no LFS download.
"""
from collections import Counter, defaultdict
import csv, io, itertools, json, math, random, statistics, subprocess, sys
avg=statistics.mean
commit='304c8d63c726e72b60510bba3a44454fc0726721'
git=['git','--git-dir='+sys.argv[1]]
def show(path):
    return subprocess.check_output(git+['show',commit+':'+path])
def read(t,p):
    return list(csv.DictReader(io.StringIO(show('2_human_ai_vs_ai_lesson_plan_rubric_grading_data/gre_'+t+'/'+p+'.csv').decode())))
def group(data,key):
    d=defaultdict(list)
    for i in data: d[key(i)].append(i)
    return d
def sign(v):return (v>0)-(v<0)
def corr(x,y):
    a,b=avg(x),avg(y)
    x,y=[t-a for t in x],[t-b for t in y]
    return sum(m*n for m,n in zip(x,y))/math.sqrt(sum(t*t for t in x)*sum(t*t for t in y))
def rounded(x):
    return [round(n,4) for n in x]
print('Source https://huggingface.co/datasets/handshake-ai-research/studentbench/tree/'+commit)
print('Paper https://arxiv.org/abs/2609.28470 Appendix E')
reviews=[]
for t in ['quant','verbal']:
    r=read(t,'human_grading_sessions')
    g=group(read(t,'rubric_grades'),lambda i:i['grading_id'])
    for i in r:
        grades=sorted(g[i['grading_id']],key=lambda u:int(u['question_position']))
        assert [int(k['question_position']) for k in grades]==list(range(1,9))
        a,b=('a','b') if i['lesson_plan_a_id'].startswith('live') else ('b','a')
        assert i['lesson_plan_'+a+'_id'].startswith('live') and i['lesson_plan_'+b+'_id'].startswith('comparison')
        s=1 if a=='a' else -1
        def series(v):return tuple([v[j] for j in range(8)]+[avg(v[:4]+v[7:]),avg(v[4:7]),avg(v)])
        reviews.append(dict(section=t,subject=(t,i['review_subject_id']),pair=(t,i['comparison_id']),student=i['student_id'],
                        expert=i['human_reviewer_anon_id'],live=i['lesson_plan_'+a+'_ai_model_preset_id'],alt=i['lesson_plan_'+b+'_ai_model_preset_id'],
                        liveid=i['lesson_plan_'+a+'_id'],altid=i['lesson_plan_'+b+'_id'],order=i['assessment_form_order'],side=a,
                        pre=float(i['pretest_score_points']),pref=series([s*int(k['preference_score']) for k in grades]),
                        orig=series([int(k['lesson_plan_'+a+'_rating']) for k in grades]),
                        comp=series([int(k['lesson_plan_'+b+'_rating']) for k in grades])))
pairs=group(reviews,lambda r:r['pair'])
subjects=group(reviews,lambda r:r['subject'])
print('reviews, pairs, subjects, reviewers, reviews_per_pair, max_reviews_by_one_reviewer',len(reviews),len(pairs),len(subjects),len(set(i['expert'] for i in reviews)),dict(sorted(Counter(map(len,pairs.values())).items())),max(Counter(i['expert'] for i in reviews).values()))
assert all(len({r['expert'] for r in rr})==len(rr) and len({(r['liveid'],r['altid']) for r in rr})==1 for rr in pairs.values())
assert all(len({i['liveid'] for i in rr})==1 for rr in subjects.values())
print('Each pair = one live vs one unadministered plan. Pairwise comparisons use LIVE-relative orientations.')
for t in ['quant','verbal','all']:
    for main in [False,True]:
        rr=[i for i in reviews if (t=='all' or i['section']==t) and (not main or ':main:' in i['student'])]
        print('subset, main_only, reviews, pairs, subjects, reviewers, live_a, pairs with >=2 reviews',t,main,len(rr),len({r['pair'] for r in rr}),len({r['subject'] for r in rr}),len({r['expert'] for r in rr}),sum(r['side']=='a' for r in rr),sum(v>=2 for v in Counter(r['pair'] for r in rr).values()))
print('Preference agreement. Each unordered pair of raters on one comparison is a unit. Zero = tie, sign ignores magnitude. Kappa uses pooled marginal for both raters.')
for j,key in enumerate('relevance grouping priority time alignment difficulty accuracy strategy planning5 practice3 all8'.split()):
    z=[(sign(r['pref'][j]),sign(s['pref'][j])) for rr in pairs.values() for r,s in itertools.combinations(rr,2)]
    non=[(a,b) for a,b in z if a*b]
    same=avg(a==b for a,b in z)
    chance=sum((n/(2*len(z)))**2 for n in Counter(itertools.chain.from_iterable(z)).values())
    print(key,'n,nonTieBoth,agreement3,kappa,agreementNoTie,tieShare',len(z),len(non),*rounded([same,(same-chance)/(1-chance),avg(a==b for a,b in non),avg(i['pref'][j]==0 for i in reviews)]))
print('Raw tutor ratings (unbalanced). model, reviews-including-both-sides, unique-plans, planning5, practice3, live_students_in_main')
for m in sorted({r['live'] for r in reviews}|{r['alt'] for r in reviews}):
    rx=[r for r in reviews if m in (r['live'],r['alt'])]
    z=[r['orig'] if r['live']==m else r['comp'] for r in rx]
    print(m,len(z),len({(r['section'],r['liveid'] if r['live']==m else r['altid']) for r in rx}),*rounded([avg(x[8] for x in z),avg(x[9] for x in z)]),len({r['student'] for r in rx if r['live']==m and ':main:' in r['student']}))
keys={r['student'] for r in reviews if ':main:' in r['student']}
paths=subprocess.check_output(git+['ls-tree','-r','--name-only',commit,'1_main_leaderboard_data']).decode().splitlines()
def sid(path):
    f=path.split('/')
    return f[1][4:]+':main:'+f[3]
files=[p for p in paths if p.endswith('/student_data/student.json') and sid(p) in keys]
raw=io.BytesIO(subprocess.check_output(git+['cat-file','--batch'],input=''.join(commit+':'+p+'\n' for p in files).encode()))
students={}
for path in files:
    n=int(raw.readline().split()[-1])
    s=json.loads(raw.read(n))
    assert raw.read(1)==b'\n' and s['student_id']==sid(path)
    students[s['student_id']]=s
assert set(students)==keys
cases=[]
for rr in subjects.values():
    if rr[0]['student'] not in keys:continue
    s=students[rr[0]['student']]
    assert all(r['live']==s['ai_model_preset_id'] and r['pre']==s['pretest_score_points'] and r['order']==s['assessment_form_order'] for r in rr)
    c=dict(section=rr[0]['section'],arm=rr[0]['live'],order=rr[0]['order'],pre=rr[0]['pre'],post=s['posttest_score_points'],theta=s['posttest_irt_theta'],pret=s['pretest_irt_theta'],n=len(rr))
    # Each distinct comparison weighted equally within student, with graders averaged inside comparison.
    for k in ('orig','comp','pref'):
        for j in (8,9,10):
            c[k+str(j)]=avg(avg(i[k][j] for i in z) for z in group(rr,lambda r:r['pair']).values())
    c['diff']=c['orig10']-c['comp10']
    cases.append(c)
print('Complete main links, student mean review count',len(cases),round(avg(r['n'] for r in cases),3))
# Within fixed section, model and form, subtract group mean. Remove a common linear pretest component to obtain partial r.
# For sensitivity, instead demean within arm, section, form and exact pre-score, discarding singletons.
def centered(cases,keys):
    bins=group(range(len(cases)),lambda i:tuple(cases[i][k] for k in keys))
    def center(col):
        values=[r[col] for r in cases]
        for idx in bins.values():
            v=avg(values[j] for j in idx)
            for j in idx:values[j]-=v
        return values
    return center,list(bins.values())
def residual(x,c):
    beta=sum(a*b for a,b in zip(x,c))/sum(a*a for a in c)
    return [v-beta*u for v,u in zip(x,c)]
features=['orig8','comp8','orig9','comp9','orig10','comp10','diff','pref10']
print('Student-level descriptive partial correlations. orig=executed rating, comp=unused plan, diff=rating gap, pref=live preference; 8 planning, 9 practice, 10 all criteria. Columns',features)
for t in ['quant','verbal','all']:
    d=[r for r in cases if t=='all' or r['section']==t]
    k=['section','arm','order']
    center,bins=centered(d,k)
    def rvalues(iname,oname):
        c=center(iname)
        return rounded([corr(residual(center(f),c),residual(center(oname),c)) for f in features])
    print(t,'n strata nonsingleton_n',len(d),len(bins),sum(len(i) for i in bins if len(i)>1),'rawPoints',rvalues('pre','post'))
    print(t,'IRT',rvalues('pret','theta'))
    center,bins=centered(d,k+['pre'])
    print(t,'exact Pre within strata nonsingleton_n, independent contrasts',sum(len(i) for i in bins if len(i)>1),len(d)-len(bins),'rawPoints',rounded([corr(center(f),center('post')) for f in features]))
print('No outcomes available for unadministered alternatives. No causal estimate or model validation implied.')
# Additional sensitivity. Conditional subject bootstrap within section x model x form.
# Repeated reviewers and model versions are fixed. These are descriptive sensitivity intervals.
avg=statistics.fmean
cols=['orig10','comp10','diff','pref10']
def conditional(data):
    center,bins=centered(data,['section','arm','order'])
    c=center('pre')
    y=residual(center('post'),c)
    return [corr(residual(center(f),c),y) for f in cols]
rng=random.Random(20261217)
z=group(cases,lambda r:(r['section'],r['arm'],r['order']))
boots=[conditional([s for strata in z.values() for s in rng.choices(strata,k=len(strata))]) for i in range(2000)]
print('Percentile 95% intervals for raw-point partial r, conditional on model, section, form and current reviewers. 2000 within-stratum student resamples. No multiple correction.')
for col,bs in zip(cols,zip(*boots)):
    vals=sorted(bs)
    print(col,rounded([vals[49],vals[1949]]))
high=Counter(i['expert'] for i in reviews).most_common(1)[0][0]
reduced=[]
for c,rr in zip(cases,[v for v in subjects.values() if v[0]['student'] in keys]):
    z=[r for r in rr if r['expert']!=high]
    if not z:continue
    tmp=c.copy()
    for k in ('orig','comp','pref'):
        tmp[k+'10']=avg([avg([i[k][10] for i in vs]) for vs in group(z,lambda r:r['pair']).values()])
    tmp['diff']=tmp['orig10']-tmp['comp10']
    reduced.append(tmp)
print('Excluding most prolific reviewer, n and raw-point r',len(reduced),cols,rounded(conditional(reduced)))
for front in [{'opus-5-high','opus-4.8-xhigh','gpt-5.5-pro-med','gpt-5.5-high','opus-4.8-off'}]:
    print('Descriptive top five by published Fig. 3A',sorted(front))
    rr=[i for i in reviews if i['live'] in front and i['alt'] in front]
    sub=[i for i in cases if i['arm'] in front]
    z=[(sign(a['pref'][10]),sign(b['pref'][10])) for rows in group(rr,lambda r:r['pair']).values() for a,b in itertools.combinations(rows,2)]
    print('head-to-head reviews, pairs, rater pairs, agreement3',len(rr),len({r['pair'] for r in rr}),len(z),round(avg([a==b for a,b in z]),4))
    print('main top five live, any alternative, n and raw-point r',len(sub),cols,rounded(conditional(sub)))
    non=[(a,b) for a,b in z if a*b]
    chance=sum((n/(2*len(z)))**2 for n in Counter(itertools.chain.from_iterable(z)).values())
    print('head-to-head, pooled kappa, nonTieBoth count and agreement',round((avg([a==b for a,b in z])-chance)/(1-chance),4),len(non),round(avg([a==b for a,b in non]),4))
    def preference_split(rset):
        counts=Counter()
        for rows in group(rset,lambda r:r['pair']).values():
            counts[('1','2','3+')[min(len(rows),3)-1], 'unanimous_nontie' if all(x['pref'][10]>0 for x in rows) or all(x['pref'][10]<0 for x in rows) else 'other']+=1
        return dict(sorted(counts.items()))
    print('head-to-head unanimity',preference_split(rr))
    print('all comparisons unanimity',preference_split(reviews))
