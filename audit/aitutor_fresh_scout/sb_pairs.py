"""Exploratory within-learner concordance. Same command as sb_probe.py.
Each concept is represented by its planned first exercise. Grade only logged first submissions.
No training, item fitting or network. Pair ties score 1/2, aggregate by learner-session.
"""
from sb_probe import sessions,rows,rev
import csv,io,subprocess as sp,statistics as st,math,sys,collections as C,re,itertools
bank={r['question_id']:r for r in csv.DictReader(io.StringIO(sp.check_output(['git','-C',sys.argv[1],'show',rev+':question_bank_quant.csv']).decode()))}
def extract():
 for k,d in sessions():
    if 'quant' not in k:continue
    plan=d['lesson_plan_including_practice_problems']['concepts']
    mm={c['practice_problems'][0]['practice_problem_id']:c for c in plan}
    pre={bank[i['question_id']]['source_question_id']:i for i in d['pretest_responses']}
    a=rows(k,d); seen=set()
    for t in d['student_ai_tutor_interaction_trajectory']:
        if t['event_type']=='practice_answer_submitted' and t['practice_problem_id'] not in seen:
            if t['answer_attempt_number']!='1': print('no first attempt',k,t['practice_problem_id'])
            seen.add(t['practice_problem_id'])
    for i in a:
        c=mm[i['pid']];p=c['practice_problems'][0]
        assert i['length']>0 and i['sol']>0 and i['diff']>0
        src=[pre[r] for r in c.get('pretest_evidence',[]) if r in pre]
        i['cite']=st.mean(1-int(v['is_correct']) for v in src) if src else 0
        i['slow']=st.mean(float(v['time_spent_seconds'] or 0) for v in src) if src else 0
        i['spr']=int(i['fmt']=='SPR')
        i['early']=-i['rank']
        i['rule']=math.log(i['sol'])+.5*i['spr']+.25*i['diff']
        i['key']=re.sub(r'\s+',' ',str(p['practice_question_text']).strip().lower()),str(sorted((p['options'] or {}).items()) if 'options' in p else []),p['format'],p['correct_answer']
    yield k,a
def meanse(xs):
    m=st.mean(xs);ci=1.96*st.stdev(xs)/len(xs)**.5;return '%.4f ± %.4f'%(m,ci)
ds=list(extract());dups=C.Counter(i['key'] for k,a in ds for i in a if i['r'])
print('unique stem+options+format+key',len(dups),'singleton episodes',sum(x==1 for x in dups.values()))
print('attempt label counts',C.Counter((i['fmt'],i['y']) for k,a in ds for i in a if i['r']))
for label in ['all','complete','samediff','samefmt','both','no_student_chat','unique']:
  cols=['diff','time','n','early','sol','length','spr','cite','slow','rule']
  out=[];m=0;g=0
  for k,a in ds:
    if label=='complete' and not all(i['r'] for i in a):continue
    t=[i for i in a if i['r'] and (label!='no_student_chat' or not i['chat']) and (label!='unique' or dups[i['key']]==1)]
    pairs=[(i,j) for i in t for j in t if i['y']>j['y'] and (label not in ['samediff','both'] or i['diff']==j['diff']) and (label not in ['samefmt','both'] or i['fmt']==j['fmt'])]
    if not pairs:continue
    m+=len(pairs);g+=len([1 for i,j in pairs if i['diff']<j['diff']])
    out.append({c:st.mean(float(i[c]>j[c])+0.5*(i[c]==j[c]) for i,j in pairs) for c in cols})
  print(label,len(out),m,'difficulty inversions',g,{c:round(st.mean(r[c] for r in out),4) for c in cols},'sol-diff',meanse([r['sol']-r['diff'] for r in out]))
for side in [0,1]:
 for k,a in ds:
    if any(i['chat'] or not i['r'] for i in a) or not all(i['fmt']==a[0]['fmt'] for i in a): continue
    if max(i['diff'] for i in a)==min(i['diff'] for i in a):continue
    if not any(i['y'] for i in a) or all(i['y'] for i in a):continue
    if max(a,key=lambda i:i['diff'])['y']==side and sum(i['diff']==max(j['diff'] for j in a) for i in a)==1:
        print(k,[(i['pid'].split(':')[-1],i['fmt'],i['diff'],i['sol'],i['y']) for i in a]);break
print('arm, total, with contrary outcomes, author difficulty, solution length, difference (SE-based 95% margin)')
for arm in sorted(set(k.split('/')[1] for k,x in ds)):
  t=[a for k,a in ds if k.split('/')[1]==arm];out=[]
  for a in t:
    pairs=[(i,j) for i in a for j in a if i['r'] and j['r'] and i['y']>j['y']]
    if pairs:out.append([st.mean((i[c]>j[c])+0.5*(i[c]==j[c]) for i,j in pairs) for c in ['diff','sol']])
  print(arm,len(t),len(out),*[round(st.mean(v),4) for v in zip(*out)],meanse([b-a for a,b in out]))
# Full-vector oracle: one rule per session, not one rule per pair. Identical candidate set for all.
for ks in [('diff','sol'),('diff','sol','early','time','spr','n','rule')]:
 vals=[]
 for k,a in ds:
    pairs=[(i,j) for i in a for j in a if i['r'] and j['r'] and i['y']>j['y']]
    if not pairs:continue
    vals.append([st.mean((i[c]>j[c])+0.5*(i[c]==j[c]) for i,j in pairs) for c in ks])
 print(ks,'oracle',st.mean(map(max,vals)), 'avg of rules',list(map(st.mean,zip(*vals))),'diff wins vs sol',sum(x[0]>x[1] for x in vals),'sol wins',sum(x[0]<x[1] for x in vals))
