"""Within-person priority disagreements. Usage: python3 r2_disagreement.py repo.git /path/to/quant_reviewed_lesson_plans.json
The Quant file is an LFS object, downloaded directly from the pinned HF release."""
from r2_pairs import *
import hashlib
rng=np.random.default_rng(20261217)
for sec in ['quant','verbal']:
    bank,d=read(sec); sid={sec+':main:'+k.split('/')[-1]:v for k,v in d.items()}
    def load(f):return sp.check_output(['git','-C',repo,'show',rev+':2_human_ai_vs_ai_lesson_plan_rubric_grading_data/gre_'+sec+'/'+f])
    plans=load('reviewed_lesson_plans.json')
    if plans.startswith(b'version '):
        q=open(sys.argv[2],'rb').read();assert hashlib.sha256(q).hexdigest().encode() in plans;plans=q
    plans={r['lesson_plan_id']:r['plan_as_stored']['concepts'] for r in json.loads(plans)['plans']}
    pairs=C.defaultdict(set);toid={i['source_question_id']:i for i in bank.values()};toid.update(bank)
    for r in csv.DictReader(io.StringIO(load('human_grading_sessions.csv').decode())):
        u=r['student_id'];a,b=sorted([r['lesson_plan_a_id'],r['lesson_plan_b_id']],reverse=True)
        assert a.startswith('live') and b.startswith('comparison')
        if u in sid:pairs[u].add((a,b))
    def rank(k,f):
        z=np.zeros(27)
        for c in plans[k]:
            for i in c['pretest_evidence']:
                if i not in toid or toid[i]['form']!=f:continue
                j=int(toid[i]['pair'])-1
                z[j]=max(z[j],1/c['priority_rank'])
        return z
    print(sec,'plans',len(plans),'main beneficiaries',len(pairs),'main pairs',sum(map(len,pairs.values())))
    # baseline uses only PRE correctness on identical target item for opposite-order main participants (AI).
    exp={}
    for f in ['P','Q']:
        for r in range(5):
            h=[i['pre'] for k,i in d.items() if '/ai_arm_' in k and i['form'][0]!=f and i['pre'].sum()//5==r]
            if h:exp[f,r]=np.mean(h,axis=0)
    for what in ('all','diff','skill','diff+skill'):
        unit=[];n=0;npair=0
        for u,AB in pairs.items():
            i=sid[u];f=i['form'][0];m=i['pre']==0;y=i['pos']
            B=sorted((b for b in bank.values() if b['form']==f),key=lambda b:int(b['pair']))
            valid=m[:,None]&m[None,:]
            for k,key in [('diff','difficulty'),('skill','skill')]:
                if k in what:
                    h=np.array([b[key] for b in B])
                    valid&=h[:,None]==h[None,:]
            res=[]
            for a,b in sorted(AB):
                x=rank(a,f);v=rank(b,f);j,l=np.where(valid&(x[:,None]>x[None,:])&(v[:,None]<v[None,:]))
                if not len(j):continue
                n+=1;npair+=len(j)
                e=exp[f,i['pre'].sum()//5]
                res.append([(y[j]-y[l]).mean(),(y[j]-e[j]-y[l]+e[l]).mean()])
            if res:unit.append(np.mean(res,axis=0))
        if len(unit):
            z=100*np.array(unit);ci=np.quantile(z[rng.integers(0,len(z),(5000,len(z)))].mean(1),[.025,.975],axis=0)
            print(what,'students,comparisons,discordant item pairs, raw/adj delta, lower/upper',len(z),n,npair,np.round(z.mean(0),2),np.round(ci,2))
