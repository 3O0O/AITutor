"""Read a StudentBench bare git clone locally. No model, training or network calls.
git clone --bare --depth 1 https://huggingface.co/datasets/handshake-ai-research/studentbench sb.git
python3 sb_probe.py sb.git
"""
import csv, json, io, subprocess as sp, sys, tarfile, collections as C, statistics as st
rev='304c8d63c726e72b60510bba3a44454fc0726721'
def sessions():
    p=sp.Popen(['git','-C',sys.argv[1],'archive',rev,'1_main_leaderboard_data'],stdout=sp.PIPE)
    cur=None
    with tarfile.open(fileobj=p.stdout,mode='r|') as a:
        for f in a:
            if not f.isfile() or '/ai_arm_' not in f.name: continue
            name=f.name.split('/')[-1]
            if name not in ('lesson_plan_including_practice_problems.json','student_ai_tutor_interaction_trajectory.csv','student.json','pretest_responses.csv'):continue
            key='/'.join(f.name.split('/')[1:4])
            if key!=cur:
                if cur:yield cur,data
                data={};cur=key
            s=a.extractfile(f).read().decode()
            data[name.split('.')[0]]=json.loads(s) if name.endswith('.json') else list(csv.DictReader(io.StringIO(s)))
    if cur:yield cur,data
    assert p.wait()==0
def rows(key,d):
    traj=d['student_ai_tutor_interaction_trajectory']
    plan=d['lesson_plan_including_practice_problems']['concepts']
    a={}
    first={};chats=C.Counter();helped=set()
    for r in traj:
        pid=r['practice_problem_id'];t=r['event_type']
        if t=='practice_problem_shown':first.setdefault(r['concept_id'],pid)
        if t=='student_message' or r['actor']=='student' and 'message' in t:chats[pid]+=1
        if t=='practice_answer_submitted' and pid not in a:
            if chats[pid]:helped.add(pid)
            a[pid]=r['is_correct'] if r['answer_attempt_number']=='1' else None
    out=[]
    for c in plan:
        p=c['practice_problems'][0];pid=p['practice_problem_id'];h=a.get(pid)
        y=int(h=='False' and p.get('format')!='open' and first.get(c['concept_id'])==pid)
        out.append(dict(y=y,r=int(h in ['True','False'] and first.get(c['concept_id'])==pid and p.get('format')!='open'),diff={'Easy':1,'Medium':2,'Hard':3}.get(p.get('difficulty'),0),length=len(str(p.get('practice_question_text',''))),sol=len(str(p.get('solution',''))),time=c.get('allotted_minutes',0),n=len(c.get('pretest_evidence',[])),rank=c['priority_rank'],chat=pid in helped,fmt=p.get('format'),pid=pid))
    return sorted(out,key=lambda x:x['rank'])
def tie(x,k):
    m=max(r[k] for r in x)
    return st.mean(r['y'] for r in x if r[k]==m)
def stats(ds):
    eligible=[(s,x) for s,x in ds if len(x)>=2]; xs=[x for s,x in eligible];v=sum(xs,[])
    print('sessions/all concepts',len(ds),sum(len(x) for s,x in ds),'eligible (>=2)/concepts/graded/flag/any/all graded/all flagged/no prior student msg flagged',len(xs),len(v),sum(i['r'] for i in v),sum(i['y'] for i in v),sum(any(i['y'] for i in x) for x in xs),sum(all(i['r'] for i in x) for x in xs),sum(all(i['y'] for i in x) for x in xs),sum(i['y'] and not i['chat'] for i in v))
    print('format',C.Counter(i['fmt'] for i in v),'diff',C.Counter(i['diff'] for i in v))
    for cond,xx in [('all',xs),('complete',[x for x in xs if all(i['r'] for i in x)]),('nochat',[x for x in xs if not any(i['chat'] for i in x)]),('sametype',[x for x in xs if len(set(i['fmt'] for i in x))==1]),('samediff',[x for x in xs if len(set(i['diff'] for i in x))==1])]:
        if not xx:continue
        print(cond,len(xx),{k:round(st.mean(tie(x,k) for x in xx),4) for k in ('diff','length','sol','time','n','rank')},'first,rand,oracle',*[round(st.mean(a),4) for a in [[x[0]['y'] for x in xx],[st.mean(i['y'] for i in x) for x in xx],[max(i['y'] for i in x) for x in xx]]])
    for y in (1,0):
        for s,x in eligible:
            if all(i['r'] and not i['chat'] for i in x) and x[0]['y']==y and x[0]['diff']==max(i['diff'] for i in x) and sum(i['y'] for i in x)==1:
                print('example',s,[(i['pid'].split(':')[-1],i['diff'],i['y']) for i in x]);break
if __name__=='__main__':
    ds=[(k,rows(k,d)) for k,d in sessions()]
    for mode in ['gre_quant','gre_verbal']:
        print(mode);stats([(s,x) for s,x in ds if mode in s])
