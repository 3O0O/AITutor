"""Offline probe. Read PyMETA v2 CSVs from cwd. Python 3.9.6. Never runs submissions."""
import hashlib,sys
print('python',sys.version)
for file,h in [('dev.csv','767541f2f630b9f42bef9fd45934adf674fe6f4acee4c7b6fa21cc2a5018727e'),('test.csv','314fd14743cde7fbb029fa9585cce3da859e3d5da14963d7cfe985a543af5832'),('train.csv','66b217b6a6920decc91cdf7633945fdabf59e669cec3a35be45730fa8351c22d'),('question_groups.csv','24c1e36cd7052fe478726647b8d54d96a4d4bdfa4bd68026e07e4f03715d152e')]:
 assert hashlib.sha256(open(file,'rb').read()).hexdigest()==h,file
import csv,collections,re
csv.field_size_limit(10**7)
q={r['questionId']:r['problem_group'] for r in csv.DictReader(open('question_groups.csv'))}
events=[r for f in ['train','dev','test'] for r in csv.DictReader(open(f+'.csv'))]
def collect():
 d=collections.defaultdict(list)
 for r in events:
  if r['questionId'] in {'215','241','519','236','2923'}: continue
  r['m']=''.join(re.findall(r'"iscorrect";b:([01]);',r['testOutcome']))
  r['g']=q[r['questionId']]
  d[r['attemptId']].append(r)
 return d
d=collect()
p=[]
for k,l in d.items():
 l.sort(key=lambda r:int(r['attemptstepid']))
 for r,s in zip(l,l[1:]):
  if r['status']=='4' or s['status']=='4' or r['studentAnswer']==s['studentAnswer'] or r['all_errortype2']=='No error':continue
  p.append((r,s))
import difflib
def changes(r,s):
 x=r['studentAnswer'].splitlines(); y=s['studentAnswer'].splitlines()
 if len(x)!=len(y):return False
 z=[(a,b) for a,b in zip(x,y) if a!=b]
 if len(z)!=1:return False
 a,b=z[0]
 return sum(max(j-i,l-k) for m,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes() if m!='equal')
from collections import Counter
a=[(r,s) for r,s in p if r['status']=='2' and s['status']=='1' and 0<changes(r,s)<=3]
def y(s): return {'No error':'ok','LogicError':'logic'}.get(s['all_errortype2'],'runtime')
print('a',len(a),Counter(y(s) for r,s in a),len({r['studentAnswer'] for r,s in a}))
for k in ['g','questionId','all_errortype2']:
 yp=[];cs=[]
 for r,s in a:
  c=Counter(y(b) for t,b in a if t[k]==r[k] and t['userId']!=r['userId'])
  if not c:c=Counter({'ok':1})
  yp.append(c.most_common()[0][0]==y(s))
  cs.append(y(s) in c)
 print(k,sum(yp),sum(cs))
print('events, people, ids, groups',len(events),len({r["userId"] for r in events}),len({r["questionId"] for r in events}),len(set(q.values())))
print('slice users,groups',len({r['userId'] for r,s in a}),len({r['g'] for r,s in a}))
print('test counts',Counter(len(s['m']) for r,s in a))
print('different student within attempt',sum(len({r['userId'] for r in v})>1 for v in d.values()))
print('different question within attempt',sum(len({r['questionId'] for r in v})>1 for v in d.values()))
print('mismatch',sum(s['m'].count('0')!=int(s['R_errorcount']) for r,s in a))
cache=collections.defaultdict(list)
for r,s in a:cache[(r['questionId'],r['studentAnswer'])].append((r,s))
repeated=[v for v in cache.values() if len({r['userId'] for r,s in v})>1]
for st,key in [('next source',lambda s:s['studentAnswer']),('type',y),('joint',lambda s:(s['all_errortype2'],s['m']))]:
 amb=[v for v in repeated if len({key(s) for r,s in v})>1]
 print(st,'repeated groups,rows',len(repeated),sum(map(len,repeated)),'ambiguous groups,rows',len(amb),sum(map(len,amb)))
for r,s in a:
 if r['attemptstepid'] in ('12262','251957'):
  print('example',r['attemptstepid'],s['attemptstepid'],s['all_errortype2'],s['m'])
import warnings,unicodedata,re
def repairs(x):
 seen=set()
 def variants(x):
  yield unicodedata.normalize("NFKC",x)
  try:compile(x,'attempt','exec')
  except SyntaxError as e:ln=(e.lineno or 1)-1;col=(e.offset or 1)-1
  else:return
  t=x.splitlines()
  for i in [ln,ln-1,ln+1]:
   if i<0 or i>=len(t):continue
   row=t[i]
   def ins(w):return '\n'.join(t[:i]+[w]+t[i+1:])
   for z in [':',')',']','}',"'",'"']:
    yield ins(row.rstrip()+z)
   for n in [0,4,8,12,16]:
    yield ins(' '*n+row.lstrip())
   for j in sorted(range(max(0,col-3),min(len(row)+1,col+4)),key=lambda j:abs(col-j)):
    for z in ['',':','=',')','(',',','*',' ','[',']','"',"'"]:
     yield ins(row[:j]+z+row[j+1:])
     if z:yield ins(row[:j]+z+row[j:])
 with warnings.catch_warnings():
  warnings.simplefilter("ignore")
  for v in variants(x):
   if v in seen or v==x:continue
   seen.add(v)
   try:compile(v,'attempt','exec')
   except (SyntaxError,ValueError):continue
   yield v
def norm(v):return '\n'.join(z.rstrip() for z in v.splitlines()).strip('\n')
import itertools
cs=[]
for r,s in a:
 candidates=[norm(v) for v in itertools.islice(repairs(norm(r['studentAnswer'])),8)]
 target=norm(s['studentAnswer'])
 cs.append(candidates.index(target) if target in candidates else -1)
print('hits',Counter(cs))
for k in [1,2,4,8]:
 print('top',k,'matching next patch',sum(0<=v<k for v in cs),Counter(y(s) for (r,s),v in zip(a,cs) if 0<=v<k))
