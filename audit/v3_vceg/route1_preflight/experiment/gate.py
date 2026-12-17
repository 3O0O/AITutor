"""Proposed discovery only. Pure scheduling, contracts and exact score aggregation."""
import os,sys,hashlib,json,random,math,statistics,time
from pathlib import Path
from fractions import Fraction as F
if not __debug__:raise RuntimeError('assertions disabled')
ROOT=Path(__file__).resolve().parent
ARMS='ABCR'
STUDENT='student'
CONTROL="Please review your own solution and check your reasoning carefully."
EXPLAIN="Now work through the original problem yourself and explain your reasoning."
FOLLOW="Start again from the given facts. Solve the original problem in your own words, check the key calculation, and end with the numerical answer in \\boxed{}."
def sha(b):return hashlib.sha256(b).hexdigest()
def code(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def get(p):return json.loads(Path(p).read_bytes())
def store(p,value):
 p=Path(p)
 if p.exists():raise FileExistsError(p)
 tmp=p.with_suffix('.part')
 with tmp.open('xb')as f:f.write(code(value));f.flush();os.fsync(f.fileno())
 os.link(tmp,p);tmp.unlink()
def seed(*a):return int(sha(code(['route1-20261217',*a]))[:15],16)%(2**31-1)
def msg(role,s):return dict(role=role,content=s)
def template(name,q):return (ROOT/(name+'.txt')).read_text().strip().replace('{problem}',q).replace('{transfer_problem}',q)
def roster(b):return sorted(get(Path('in')/b/'source.json'))
def cold(q):return [msg('user','Solve the following problem independently. Explain your reasoning and put your numerical answer in \\boxed{}.\n\n'+q)]
def teacher(q,prior):
 return [msg('system',template('teacher_prompt',q)),msg('user','Here is my attempt.\n'+prior)]
def classroom(q,prior,action):
 return [msg('system',template('student_prompt',q)),msg('user','Solve the original problem on your own and explain your reasoning.'),msg('assistant',prior),msg('user',action+'\n'+EXPLAIN)]
def masked(q,variant,arm,prior,s1,s2):
 hist=[msg('system',template('student_prompt',q))]
 if arm!='N0':
  for s in [prior,s1,s2]:hist.extend([msg('user','(hidden)'),msg('assistant',s)])
 assert all(variant not in m['content']for m in hist)
 hist.append(msg('user',template('student_final_transfer_prompt',variant)))
 assert sum(m['content'].count(variant)for m in hist)==1
 return hist
def first(k,a):return seed(k,a,"designated16")%2
def schedule(keys):
 rows=[]
 for k in keys:
  for j in range(16):rows.append((k,'N0',0,j,'X',seed(k,'X',j)))
  for j in range(8):rows.append((k,'N0',0,j,'S',seed(k,'S',j)))
  for arm in ARMS:
   for room,count in [(first(k,arm),16),(1-first(k,arm),8)]:
    for j in range(count):rows.append((k,arm,room,j,'Y',seed(k,'Y',arm,room,j)))
 random.Random(seed("shuffle",*sorted(keys))).shuffle(rows)
 assert len(rows)==120*len(keys)==len(set(rows))
 return rows
def subset(k):return set(sorted(range(16),key=lambda j:seed(k,'sub',j))[:8])
def close_plan(ids,cue):
 if len(ids)<=736:return None
 assert 0<len(cue)<64
 return ids[:736]+cue,64-len(cue)
def gain(x,y):return (y-x)/(1-x)if y>x else y-x
def rates(rows,keys):
 expected={tuple(s)for s in schedule(keys)}
 seen=set();by={}
 for r in rows:
  meta=tuple(r['key']);k,a,l,j,g,t=meta
  assert meta in expected and meta not in seen;seen.add(meta)
  for mode in ['n800','closed','n1600']:
   z=r[mode];assert z in 'HMW'and len(z)==1
   by.setdefault((k,a,g,l,mode),{})[j]=z
 assert seen==expected
 ret={}
 for k in keys:
  ret[k]={}
  for mode in ['n800','closed','n1600']:
   def frac(a,g,l=0,w=None):
    v=by[k,a,g,l,mode]
    seen=v.keys() if w is None else w
    return F(sum(v[j]=='H'for j in seen),len(seen))
   x=frac('N0','X');s=frac('N0','S')
   out={'x':x,'s':s}
   for a in ARMS:
    f=first(k,a);out[a]=[frac(a,'Y',f),(frac(a,'Y',f,subset(k))+frac(a,'Y',1-f))/2]
   ret[k][mode]=out
 return ret
def decide(rows,keys,actions):
 assert len(keys)==len(set(keys))==64 and set(actions)==set(keys)
 tab=rates(rows,keys)
 def mean(z):return sum(z,F())/len(keys)
 def aggregate(mode,n,method):
  d=[v[mode]for v in tab.values()]
  return {a:mean(gain(t['x'],t[a][n]) if method=='G4' else t[a][n]-t['R'][n] for t in d)for a in ARMS}
 cells={(m,n,l):aggregate(m,n,l)for m in ['n800','closed','n1600']for n in (0,1)for l in ('D','G4')}
 l=cells['n800',0,'G4'];p=cells['closed',1,'D']
 def win(score):
  w=sorted('ABC',key=lambda a:-score[a]);return w[0],score[w[0]]==score[w[1]]
 a,ta=win(l);b,tb=win(p)
 nx=[r['closed']for r in rows if r['key'][4]=='X']
 assert len(nx)==1024
 h=F(nx.count('H'),1024);m=F(nx.count('M'),1024)
 valid=sum(bool(actions[k][a].strip() and actions[k][b].strip() and actions[k][a].strip()!=actions[k][b].strip())for k in keys)
 gates={'unique':not(ta or tb),'different':a!=b,'margin_L':l[a]-l[b]>=F(2,100),'margin_P':p[b]-p[a]>=F(2,100),'pool':F(1,5)<=h<=F(85,100),'malformed':m<=F(15,100),'valid':valid>=52}
 by_design={}
 for mode in ('n800','closed','n1600'):
  counts={t:{arm:{v:0 for v in "HMW"}for arm in ('A','B','C','R','X','S')}for t in ('1x16','2x8','all')}
  for row in rows:
   k,arm,t,j,grp,_=row['key']
   answer=row[mode]
   if arm=='N0':
    for table in counts.values():table[grp][answer]+=1
    continue
   counts['all'][arm][answer]+=1
   if t==first(k,arm):counts['1x16'][arm][answer]+=1
   if t!=first(k,arm)or j in subset(k):counts['2x8'][arm][answer]+=1
  for name,table in counts.items():
   for arm,w in table.items():assert sum(w.values())==64*(8 if arm=='S'else 16 if arm=='X'or name!='all'else 24)
  by_design[mode]=counts
 return dict(L=a,P=b,counts=by_design,N0_H=str(h),N0_M=str(m),valid=valid,gates=gates,advance=all(gates.values()),table={'/'.join(map(str,k)):{a:str(z)for a,z in v.items()}for k,v in cells.items()},HMW={mode:{a:[sum(r['key'][1]==a and r['key'][4]!='S'and r[mode]==z for r in rows)for z in 'HMW']for a in [*ARMS,'N0']}for mode in ['n800','closed','n1600']})

