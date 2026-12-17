"""StudentBench observational dialogue audit, public HF commit fixed via sb_probe.
python3 r2_dialogue.py /path/to/sb.git
Only aggregate outputs. No prediction fitting or remote requests. 
"""
from sb_probe import *
from r2_dialogue_cue import labels,report_cues
import itertools, math, re
def read_csv(t):
    return list(csv.DictReader(io.StringIO(t)))
def table(name):
    return read_csv(sp.check_output(['git','-C',sys.argv[1],'show',rev+':'+name]).decode())
banks={}
for sec in ('quant','verbal'):
    b=table('question_bank_'+sec+'.csv')
    print(sec,len(b),'subskills',len(set(i['subskill'] for i in b)))
    for k in ('subskill','skill','difficulty','format'):
        print('pair agrees',k,sum(len(set(r[k] for r in b if r['pair']==str(j)))==1 for j in range(1,28)))
    banks['gre_'+sec]={i['question_id']:i for i in b}
def sessions():
    p=sp.Popen(['git','-C',sys.argv[1],'archive',rev,'1_main_leaderboard_data'],stdout=sp.PIPE)
    cur=None
    with tarfile.open(fileobj=p.stdout,mode='r|') as a:
        for f in a:
            if not f.isfile() or '/ai_arm_' not in f.name: continue
            name=f.name.split('/')[-1]
            if name not in ('lesson_plan_including_practice_problems.json','student_ai_tutor_interaction_trajectory.csv','student.json','pretest_responses.csv','posttest_responses.csv','practice_problems_created_during_tutoring.csv'):continue
            key='/'.join(f.name.split('/')[1:4])
            if key!=cur:
                if cur:yield cur,data
                data={};cur=key
            s=a.extractfile(f).read().decode()
            data[name.split('.')[0]]=json.loads(s) if name.endswith('.json') else list(csv.DictReader(io.StringIO(s)))
    if cur:yield cur,data
    assert p.wait()==0
def analyze(key,d,counts):
    sec,arm,student=key.split('/')
    b=banks[sec]
    traj=d['student_ai_tutor_interaction_trajectory']
    plan=d['lesson_plan_including_practice_problems']['concepts']
    pre={r['question_id']:r for r in d['pretest_responses']}
    post={r['question_id']:r for r in d['posttest_responses']}
    prem={b[q]['source_question_id']:q for q in pre}
    postp={b[q]['pair']:q for q in post}
    known=set(i['practice_problem_id'] for c in plan for i in c['practice_problems'])
    practice={i['practice_problem_id']:i for c in plan for i in c['practice_problems']}
    live={i['practice_problem_id']:i for i in d.get('practice_problems_created_during_tutoring',[])}
    practice.update(live)
    for r in traj:
        counts['events'][r['event_type']]+=1
        if r['event_type']=='practice_answer_submitted':
            pid=r['practice_problem_id']
            counts['format'][practice.get(pid,{}).get('format','na')]+=1
            counts['answers'][r['is_correct'],r['answer_attempt_number']]+=1
    for q,row in post.items():
        counts['post'][row['is_correct'],row['skipped']]+=1
    for c in plan:
        evid=c.get('pretest_evidence',[])
        counts['evidence size'][len(evid)]+=1
        for e in evid:
            counts['evidence match'][e in pre,e in prem]+=1

    bycid=C.defaultdict(list)
    pb=C.defaultdict(list)
    for ix,r in enumerate(traj):
        pid=r['practice_problem_id']
        pb[pid].append((ix,r))
        if r['event_type']=='practice_answer_submitted' and r['answer_attempt_number']=='1' and r['is_correct'] in ['True','False'] and practice.get(pid,{}).get('format','') not in ('','open'):
            bycid[r['concept_id']].append((ix,pid,r['is_correct']=='False'))
    out=[]
    freq=C.Counter(e for c in plan for e in set(c.get('pretest_evidence',[])))
    for c in plan:
        ev=list(dict.fromkeys(c.get('pretest_evidence',[])))
        e2q={e:(e if e in pre else prem.get(e)) for e in ev}
        a=bycid[c['concept_id']]
        if not a:continue
        counts['answered concepts'][len(ev)]+=1
        err=next((i for i,p in enumerate(a) if p[2]),None)
        j=err if err is not None else 0
        ix,pid,wrong=a[j]
        ans=[(x,z) for x,z in pb[pid] if z['event_type']=='practice_answer_submitted']
        ok=next((x for x,z in ans if z['is_correct']=='True' and x>=ix),None)
        end=ok if ok is not None else max(x for x,z in pb[pid])
        chat=[z for x,z in pb[pid] if ix<x<end and z['event_type']=='student_message']
        tutor=[z for x,z in pb[pid] if ix<x<end and z['event_type']=='ai_tutor_message']
        nextp=next((p for p in a[j+1:] if p[0]>end and p[1]!=pid),None)
        nchat=sum(z['event_type']=='student_message' and x<nextp[0] for x,z in pb[nextp[1]]) if nextp else None
        f={'wrong':int(wrong),'recovered':int(wrong and ok is not None), 'unresolved':int(wrong and ok is None),
           'firstwrong':int(a[0][2]),'firstok':int(not a[0][2]),'clean':int(err is None),
           'chat':int(bool(chat)),'chat2':int(len(chat)>=2),'tutor':int(bool(tutor)), 'tutor2':int(len(tutor)>=2),
           'charn':sum(len(r['content'].strip()) for r in chat),'tcharn':sum(len(r['content'].strip()) for r in tutor),
           'chatn':len(chat),'tn':len(tutor),
           'nextchat':int(bool(nextp and nchat)),'nextw':int(bool(nextp and nextp[2])),'next':int(bool(nextp)),
           'signednext':int(bool(nextp and nextp[2]))-int(bool(nextp and not nextp[2])),
           'attempt':sum(x<=end for x,z in ans),'hard':{'Easy':1,'Medium':2,'Hard':3}.get(practice[pid].get('difficulty'),0),
           'new':int(pid in live),'first':int(j==0),'nans':len(a),'errcount':sum(x[2] for x in a),'errrate':sum(x[2] for x in a)/len(a),
           'precount':sum(r['is_correct']=='1' for r in pre.values()),'arm':arm,'student':student,'n':len(ev),'cid':c['concept_id'],
           'rightall':sum(any(z['event_type']=='practice_answer_submitted' and z['is_correct']=='True' for x,z in pb[p]) for i,p,w in a),
           'chatbefore':int(any(x<ix and z['event_type']=='student_message' for x,z in pb[pid]))}
        f['strictnext']=int(bool(nextp and any(z['event_type']=='practice_problem_shown' and end<x<nextp[0] for x,z in pb[nextp[1]]) and not any(z['event_type']=='practice_problem_shown' and x<=end for x,z in pb[nextp[1]])))
        f['nexthard']={'Easy':1,'Medium':2,'Hard':3}.get(practice[nextp[1]].get('difficulty'),0) if nextp else -1
        f['chat0']=int(not chat)
        f['aionly']=int(bool(tutor) and not chat)
        f['aionly1']=int(len(tutor)==1 and not chat)
        f['short']=int(f['charn']<10)
        f['try3']=int(f['attempt']>=3)
        f['qword']=int(any(re.search(r'\b(why|how|help|explain|hint|stuck|confused|understand)\b',z['content'],re.I) for z in chat))
        f['math']=int(any(re.search(r'[0-9=+×÷]',z['content']) for z in chat))
        f['tutq']=int(any('?' in z['content'] for z in tutor))
        f['allok']=int(f['rightall']==f['nans'])
        f['freshwrong']=int(f['next'] and not f['nextchat'] and f['nextw'])
        f['textsuf']=int(f['charn']>=30)
        f['chatratio']=f['tcharn']/(f['tcharn']+f['charn']+1)
        f['studentq']=int(any('?' in r['content'] for r in chat))
        f['minutes']=sum(float(r.get('latency_ms') or 0) for r in tutor)/60000
        f.update(labels(practice[pid],tutor,traj[end+1] if len(traj)>end+1 else None,pid))
        allconcepts[sec].append(f)
        counts['wrong recovery'][(wrong,ok is not None,bool(chat),bool(tutor))]+=1
        for e,q in e2q.items():
            if not q:continue
            postq=postp[b[q]['pair']]
            counts['pre flags'][pre[q]['is_correct'],pre[q]['skipped'],freq[e]]+=1
            g=dict(f,postid=postq,y=1-int(post[postq]['is_correct']),postskip=int(post[postq]['skipped']=='True'),
                   prewrong=1-int(pre[q]['is_correct']),preskip=int(pre[q]['skipped']=='True'),
                   qdiff=int(b[postq]['difficulty']),repeat=freq[e],ptime=float(pre[q]['time_spent_seconds'] or 0),pair=b[q]['pair'])
            out.append(g)
    return out

def summarise(rows,clause=''):
    def short(a):
        if not a:return [0]
        return [len(a),len(set(r['student'] for r in a)),round(st.mean(r['y'] for r in a),4), round(st.mean(r['y']-r['peer'] for r in a),4),round(st.mean(r['precount'] for r in a),2)]
    print('schema: nrows, sessions, postfail, postfail - peer, mean pretest')
    print('overall',clause,short(rows))
    for var in ['wrong','recovered','firstwrong','unresolved','allok']:
        print(var,short([r for r in rows if r[var]]))
    rr=[r for r in rows if r['recovered']]
    for var in ['chat','chat2','tutor','tutor2','textsuf','next','allok','chatbefore','studentq','first']:
        print('recovered',var,'0/1',short([r for r in rr if not r[var]]),short([r for r in rr if r[var]]))
    for n in (0,1):
        print('recovered then new',n,short([r for r in rr if r['next'] and r['nextw']==n]),'no prior student chat',short([r for r in rr if r['next'] and r['nextw']==n and not r['nextchat']]))
def pairscan(rows,clause):
    g=C.defaultdict(list)
    for r in rows:g[r['student']].append(r)
    pairs=[(a,b) for vals in g.values() for a,b in itertools.combinations(vals,2) if a['cid']!=b['cid'] and a['postid']!=b['postid']]
    print('pairs',clause,len(pairs),'sessions with pairs',sum(len(x)>=2 for x in g.values()))
    def stat(ps):
        if not ps:return (0,)
        sess=C.defaultdict(list)
        for a,b in ps:sess[a['student']].append(a['y']-b['y']-a['peer']+b['peer'])
        vals=[st.mean(x) for x in sess.values()]
        return (len(ps),len(sess),sum(a['y']!=b['y'] for a,b in ps),
                round(st.mean(a['y']-b['y'] for a,b in ps),4), round(st.mean(vals),4),
                round(1.96*st.stdev(vals)/math.sqrt(len(vals)),4) if len(vals)>1 else '-')
    print('A>B: pairs,sess,discordant,raw_err_diff,item_adj_diff_session_mean,95half')
    for var in ['chat','tutor2','chatn','attempt','charn','tcharn','chatratio','textsuf','studentq','errrate','errcount','nextw','signednext','hard','ptime','wrong','recovered','allok']:
        ps=[(a,b) if a[var]>b[var] else (b,a) for a,b in pairs if a[var]!=b[var] and (var!='nextw' or a['next'] and b['next'])]
        print(var,stat(ps),'same qdiff',stat([(a,b) for a,b in ps if a['qdiff']==b['qdiff']]))
def benchmark(rows):
    groups=C.defaultdict(list)
    for r in rows:groups[r['student']].append(r)
    pools=[rs for rs in groups.values() if len(rs)>=2]
    def avgscore(var):
        return round(st.mean(st.mean(r['y'] for r in rs if r[var]==max(s[var] for s in rs)) for rs in pools),4)
    if pools:
        print('multi candidate sessions',len(pools),'items',sum(map(len,pools)),'rand',round(st.mean(st.mean(r['y'] for r in rs) for rs in pools),4),{var:avgscore(var) for var in ['y','qdiff','peer','errrate','chatn','tcharn','attempt','signednext','wrong','recovered','ptime']})

def matched(rs,var,strata):
    cells=C.defaultdict(lambda:[[],[]])
    for r in rs:
        if var in ('cue','postcue') and not r['keyok']: continue
        cells[tuple(r[k] for k in strata)][r[var]].append(r['y'])
    a=[(min(len(x),len(y)),st.mean(y)-st.mean(x)) for x,y in cells.values() if x and y]
    if not a:return None
    t=sum(w for w,d in a)
    return (len(a),t,round(sum(w*d for w,d in a)/t,4))
def probe(rs):
    print("within post-id x exact pre score; within post-id x pre bin x AI arm (cells,overlap mass,matched pp fraction)")
    for r in rs:r['pbin']=r['precount']//5
    for v in ('cue','postcue','chat','chat2','aionly1','studentq','qword','math','tutq','textsuf','try3','nextw','allok','firstwrong','unresolved','recovered'):
        a=rs if v!='nextw' else [r for r in rs if r['strictnext']]
        print(v,matched(a,v,['postid','precount']),matched(a,v,['postid','pbin','arm']))
def additional(rs):
    rr=[r for r in rs if r['recovered']]
    report_cues(rr,False)
    print('Total answered concepts',len(rs),'recovered',len(rr),'with tutor',sum(r['tutor'] for r in rr),'with student',sum(r['chat'] for r in rr))
    for lab,x in [('all',rr),('wrong with student message',[r for r in rr if r['chat']]),('no student message',[r for r in rr if not r['chat']])]:
        a=[r for r in x if r['strictnext']]
        b=[r for r in a if not r['nextchat']]
        print('next actual heldout event, self-key only',lab,len(a),sum(r['nextw'] for r in a),'no student msg before next',len(b),sum(r['nextw'] for r in b))
        for r in a:r['pbin']=r['precount']//5;r['y']=r['nextw']
        if lab=='all':
            for v in ('cue','postcue','chat','chat2','aionly1','studentq','qword','math','tutq','textsuf','try3','firstwrong'):
                print('within arm x next difficulty x previous difficulty x pre bin',v,matched(a,v,['arm','nexthard','hard','pbin']),matched(b,v,['arm','nexthard','hard','pbin']))
if __name__=='__main__':
    allconcepts=C.defaultdict(list)
    statsall=C.defaultdict(lambda:C.defaultdict(C.Counter))
    rowsall=C.defaultdict(list)
    for key,d in sessions():
        sec=key.split('/')[0]
        rowsall[sec].extend(analyze(key,d,statsall[sec]))
    for sec,a in statsall.items():
        print(sec);additional(allconcepts[sec])
        for k,v in a.items(): print(k, v.most_common(16))
        rr=rowsall[sec]
        # Exclude repeated citations of a pretest item in one plan.
        rr=[r for r in rr if r['repeat']==1 and r['prewrong'] and not r['preskip'] and not r['postskip']]
        ps=C.defaultdict(list)
        for r in rr:ps[r['postid'],r['precount']//5].append(r['y'])
        for r in rr:
            ys=ps[r['postid'],r['precount']//5]
            r['peer']=(sum(ys)-r['y']+2)/(len(ys)-1+4)
        for lab,rows in [('one',[r for r in rr if r['n']==1]),('multi',rr)]:
            report_cues(rows)
            summarise(rows,lab)
            benchmark(rows);pairscan(rows,lab)
            rc=[r for r in rows if r['recovered']]
            benchmark(rc);pairscan(rc,lab+' recovered');probe(rc)
