"""Read-only R1 development data. No imports from downloaded files, no learner execution."""
import hashlib,glob,csv,json
from collections import Counter,defaultdict
def read(path,sha):
 assert hashlib.sha256(open(path,'rb').read()).hexdigest()==sha,path
 return list(csv.DictReader(open(path,newline='')))
orig=read('prog.csv','228124c59a5b5a87dec983b43099ec31abe6ca1dcfba45e3aaddc3d83382895b')
L=['lab05','lab06','lab07','lab09']
g=defaultdict(lambda:defaultdict(dict));a=defaultdict(set)
for r in orig:
 u,l,t,n=r['student_id'],r['lab'],r['submission_timestamp'],r['test_name']
 r['mask']=json.loads(r['testcase_mask'] or '[]')
 r['delivered']=bool(r['ai_feedback_text'].strip());r['fail']=r['status']=='failed'
 assert n not in g[u,l][t]
 g[u,l][t][n]=r
 a[u,l].add(r['exp_group'])
a={k:next(iter(v)) for k,v in a.items() if k[1] in L and len(v)==1}
def arm(u,l): return a[u,l] or '?'
def size(rows):return len(rows),len(set(r['student_id'] for r in rows)),len(set((r['student_id'],r['lab'],r['submission_timestamp']) for r in rows))
R=[r for r in orig if r['lab'] in L]
print('PF rows,users,submissions',size(orig),size(R),'student-labs',len(a),'unassigned',Counter(arm(*k) for k in a))
print('nunique labels per student lab',Counter(len({r['exp_group'] for d in G.values() for r in d.values()}) for k,G in g.items() if k[1] in L))
print('all schedules',Counter(''.join(arm(u,l) if (u,l) in a else '-' for l in L) for u in sorted(set(u for u,l in a))))
print('exp_group mismatch',sum({'0':'no_feedback','1':'tc','2':'nl','':'no_feedback'}[r['exp_group']]!=r['ai_feedback_type'] for r in R))
def fields(rows):
 failed=[r for r in rows if r['fail']];issued=[r for r in rows if r['delivered']]
 print('rows/students/subs',size(rows),'failed',size(failed),'issued',size(issued),'issued among passed',sum(not r['fail'] for r in issued),'failed(full10,issued_full10)',sum(len(r['mask'])==10 for r in failed),sum(len(r['mask'])==10 for r in issued))
for h in ['0','1','2','']:
 print('arm',h,end=' ');fields([r for r in R if r['exp_group']==h])
for l in L:
 for h in ['1','2']:
  print(l,h,end=' ');fields([r for r in R if r['lab']==l and r['exp_group']==h])
print('mask across random labs',Counter((len(r['mask']),r['fail'],r['delivered']) for r in R))
print('inconsistency',sum((0 in r['mask'])!=r['fail'] for r in R if len(r['mask'])==10))
print('FAIL STATES, bounded next submission, grades by arm: all rows for a lab per timestamp, no missing filled')
def make_pair(x,y):
 fail={n for n,r in x.items() if r['fail']}
 passed=set(x)-fail
 nxt={} if y is None else y
 fail2={n for n,r in nxt.items() if r['fail']}
 common=set(x)&set(nxt)
 same=set(x)==set(nxt)
 old=fail&common;rev=(passed&fail2)
 return dict(x=x,y=nxt,currentFail=bool(fail),currentMulti=len(fail)>1,delivered=any(r['delivered'] for r in x.values()),hasNext=y is not None,same=same,lossSome=bool(rev),loss=bool(rev) and same,canLose=bool(passed) and same,mixed=same and bool(old-fail2) and bool(rev),allFixed=same and not fail2,someFixed=same and bool(old-fail2),hasSubset=same and len(fail)>1 and bool(old-fail2) and bool(old&fail2),riskSubset=same and len(fail)>1)
def summarize(rows):
 vals=Counter()
 for row in rows:
  vals.update({k:int(v) for k,v in row.items() if isinstance(v,bool)})
 print(len(rows),dict(vals))
A=[]
for (u,l),G in g.items():
 ds=[G[t] for t in sorted(G)]
 for i,x in enumerate(ds):
  b=make_pair(x,ds[i+1] if i+1<len(ds) else None)
  b.update(u=u,l=l,h=arm(u,l) if l in L else 'outside',index=i,first=(i==0))
  A.append(b)
for labs in [L,['lab05'],['lab06'],['lab07'],['lab09']]:
 print('labs',labs)
 for h in ['0','1','2','?']:
  sub=[v for v in A if v['l'] in labs and v['h']==h and v['first']]
  print(h,'first',len(sub),'currentFails',sum(v['currentFail'] for v in sub),'all Functions',sum(len(v['x'])=={'lab05':3,'lab06':2,'lab07':3,'lab09':2}[v['l']] for v in sub))
  if labs in (L,['lab05']):
   print('first fails',end=' ');summarize([v for v in sub if v['currentFail']])
def transition(rows):
 summary=Counter();users=defaultdict(set)
 for v in rows:
  if not v['currentFail']:continue
  x,y=v['x'],v['y']
  for n,r in x.items():
   if not r['fail']:continue
   def add(k,b=True):
    if b:summary[k]+=1;users[k].add(v['u'])
   add('failed')
   add('delivered',r['delivered'])
   if len(r['mask'])!=10:continue
   add('old10')
   if n not in y or len(y[n]['mask'])!=10:continue
   z=y[n]
   before,after=r['mask'],z['mask']
   add('matched10')
   add('changed',r['code_snippet']!=z['code_snippet'])
   add('solved',not z['fail'])
   P=list(zip(before,after))
   add('lost_risk',1 in before)
   add('lost',(1,0) in P)
   add('mixed',(1,0) in P and (0,1) in P)
   add('lostIfChanged',(1,0) in P and r['code_snippet']!=z['code_snippet'])
   add('multi_risk',before.count(0)>=2)
   add('partial',(0,0) in P and (0,1) in P)
   add('partialIfChanged',(0,0) in P and (0,1) in P and r['code_snippet']!=z['code_snippet'])
   add('failedAndFlat',before==after)
   add('failedAndFlatChanged',before==after and r['code_snippet']!=z['code_snippet'])
 print({k:(summary[k],len(users[k])) for k in ['failed','delivered','old10','matched10','changed','solved','lost_risk','lost','lostIfChanged','mixed','multi_risk','partial','partialIfChanged','failedAndFlat','failedAndFlatChanged']})
allF=[r for r in A if r['currentFail']]
ranF=[r for r in allF if r['l'] in L and r['h']!='?']
for label,rows in [('allF',allF),('ranF',ranF),('ranF-first', [v for v in ranF if v['first']]),('no feedback', [v for v in ranF if v['h']=='0']),('tc',[v for v in ranF if v['h']=='1']),('nl',[v for v in ranF if v['h']=='2']),('sent', [v for v in ranF if v['delivered']])]:
 print('FUNCTION',label,end=' ');summarize(rows)
 print('TEST',label,end=' ');transition(rows)
for h in ['1','2']:
 print('actual same function delivery only',h)
 sel=[]
 for v in ranF:
  if v['h']==h:
   u=dict(v);u['x']={k:r for k,r in v['x'].items() if r['delivered']};sel.append(u)
 transition(sel)
cs=read(glob.glob('CodeStream*/Submission Data.csv')[0],'d6c191712a927d68c911d83d3f50dfeacbf4ce77c4e7e3ffc2fbe50e4dcb5419')
ct=read(glob.glob('CodeStream*/Problem Data.csv')[0],'33b7643a344d688f06674aa40294bf7e1a282a1b0406ec9ab97559e4f589ec85')
N={r['problem_id']:len(json.loads(r['evaluation_test_cases'])) for r in ct}
D=defaultdict(list)
for r in cs:
 r['m']=json.loads(r['verdict_sequence_trace'])
 D[r['user_id'],r['problem_id']].append(r)
print('CS',len(cs),len(D),'test len',Counter(N.values()))
print('CS noncompiled verdicts',Counter((r['final_verdict'],len(r['m'])==N[r['problem_id']]) for r in cs))
ce='Compilation Error'
pairs=[]
for (u,i),rs in D.items():
 rs.sort(key=lambda r:int(r['attempt_number']))
 for r,s in zip(rs,rs[1:]):
  assert int(s['attempt_number'])>int(r['attempt_number'])
  if r['programming_language']==s['programming_language'] and r['source_code']!=s['source_code']:
   pairs.append((r,s))
def changes(r,s):
 import difflib
 x,y=r['source_code'].splitlines(),s['source_code'].splitlines()
 if len(x)!=len(y):return False
 z=[(a,b) for a,b in zip(x,y) if a!=b]
 if len(z)!=1:return False
 a,b=z[0]
 return sum(max(j-i,l-k) for m,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes() if m!='equal')
def reportcs(label,ps):
 print(label,len(ps),'users',len({r['user_id'] for r,s in ps}),'problems',len({r['problem_id'] for r,s in ps}),Counter(s['final_verdict'] for r,s in ps),'multi',sum(len(s['m'])>1 for r,s in ps))
p=[(r,s) for r,s in pairs if r['final_verdict']==ce and s['final_verdict']!=ce]
reportcs('compile->nonCE',p)
reportcs('compile->nonCE small',[(r,s) for r,s in p if 0<changes(r,s)<=3])
strict=[(r,s) for r,s in pairs if r['final_verdict']=='Wrong Answer' and s['final_verdict'] in ['Wrong Answer','Accepted'] and len(r['m'])==len(s['m'])==N[r['problem_id']] and set(r['m']+s['m'])<={'Accepted','Wrong Answer'}]
def edges(r,s):return {(a=='Accepted',b=='Accepted') for a,b in zip(r['m'],s['m'])}
reportcs('fullWA',strict)
reportcs('loss-risk',[(r,s) for r,s in strict if 'Accepted' in r['m']])
reportcs('loss',[(r,s) for r,s in strict if (True,False) in edges(r,s)])
reportcs('multi-risk',[(r,s) for r,s in strict if r['m'].count('Wrong Answer')>=2])
reportcs('partial',[(r,s) for r,s in strict if {(False,False),(False,True)}<=edges(r,s)])
# Wang 2609.29874 §§3,4, reproduction of candidate risk set only, no predictor fitting.
print('Wang state checks')
S=defaultdict(list)
for r in orig:
 S[r['student_id'],r['lab'],r['source_file'],r['function_name'],r['submission_timestamp']].append(r)
tracks=defaultdict(list)
for k,rs in S.items():
 assert len(set(x['code_snippet'] for x in rs))==1
 r=rs[0]
 tracks[k[:-1]].append(dict(t=k[-1],fail=any(x['fail'] for x in rs),sent=any(x['delivered'] for x in rs),nonempty=bool(r['code_snippet'].strip()),arm=r['exp_group'],mask10=len(r['mask'])==10))
C=[]
for (u,l,f,n),tr in tracks.items():
 tr.sort(key=lambda x:x['t'])
 for j,r in enumerate(tr):
  if not (r['fail'] and r['nonempty']): continue
  y=tr[j+1:j+3];zero=any(not x['fail'] for x in y)
  C.append(dict(**r,prior=j>0,student=u,lab=l,known=zero or len(y)==2,persist=(not zero and len(y)==2)))
print('states,filtered,known',len(S),sum(c['prior'] for c in C),sum(c['prior'] and c['known'] for c in C))
for prior in [True,False]:
 b=[c for c in C if c['lab'] in L and c['prior']==prior]
 print('has prior?',prior,'n',len(b),len(set(c['student'] for c in b)),'known',sum(c['known'] for c in b),len(set(c['student'] for c in b if c['known'])))
 for h in ['', '0','1','2']:
  z=[c for c in b if c['arm']==h]
  print('arm',h,'n',len(z),'known',sum(c['known'] for c in z),'persist',sum(c['persist'] for c in z),'reasons (delivered,10mask,persist)',Counter((c['sent'],c['mask10'],c['persist']) for c in z if c['known']))
print('sensitivity')
delivery={(v['u'],v['l']) for v in A if v['delivered']}
for h in ['0','1','2']:
 b=[c for c in C if c['lab'] in L and c['prior'] and c['known'] and c['arm']==h]
 ds=defaultdict(list)
 for c in b:ds[c['student']].append(int(c['persist']))
 never=[c for c in b if (c['student'],c['lab']) not in delivery]
 print('arm',h,'students',len(ds),'mean of individual averages',sum(sum(z)/len(z) for z in ds.values())/len(ds),'top 5 students persist',sorted([sum(z) for z in ds.values()],reverse=True)[:5],'never exposed in lab (n,persist)',len(never),sum(c['persist'] for c in never))
 for l in L:
  z=[c for c in b if c['lab']==l];print(l,len(z),sum(c['persist'] for c in z))
