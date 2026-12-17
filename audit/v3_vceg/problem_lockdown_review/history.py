"""Local retrospective only. No model calls or access to unfiltered benchmark files."""
import random,hashlib,math
from statistics import mean
import gzip,json,collections,statistics
from collections import defaultdict,Counter
from pathlib import Path
p=Path('../problem_lockdown'); m=Path('../root_cause_mining')
def read(x):return json.loads(Path(x).read_bytes())
q=read(p/'sealed/cases.json');ids={z['idx']:z for z in q};jj=read(p/'joined.json')
rows=[json.loads(x) for x in gzip.open(m/'allowed.jsonl.gz')][:-1]
a=[x for x in rows if x['idx'] in ids]
by=defaultdict(dict)
for v in rows:
 if 'transfer' in v:by[v['panel'],v['tutor'],v['arm']][v['idx']]=v

def save(f,v):Path(f).write_text(json.dumps(v,ensure_ascii=False,allow_nan=False,indent=1)+'\n')
def sha(f):return hashlib.sha256(Path(f).read_bytes()).hexdigest()
for d,files,h in [(m,['allowed.jsonl.gz','sealed/source_answers.json','all_labels.json'],read(m/'manifest.json')['files']),(p,['sealed/cases.json','raw/students.json','joined.json','follow/scores.json','trial_stats.json','../PROBLEM_LOCKDOWN_VERDICT.md'],read(p/'manifest.json'))]:
 for f in files:assert sha(d/f)==h[f]
assert len(set(z['family'] for z in q))==len(ids)==124
lab=read(m/'all_labels.json')
cold=by['history','Cold','N'];h=by['history','TR','N'];e=by['history','E','N']
assert len(cold)==len(h)==487 and len(e)==249
live={(r['idx'],r['tutor'],r['arm']):r for r in rows if r['panel']!='history'}
n={i:v for (i,t,k),v in live.items() if t=='TR' and k=='N'}
c={i:v for (i,t,k),v in live.items() if t=='TR' and k=='C'}
en={i:v for (i,t,k),v in live.items() if t=='E' and k=='N'}
assert len(n)==336 and len(c)==240 and len(en)==36 and len(set(ids)&set(c))==84
def flag(r):return lab['|'.join(map(str,[r['panel'],r['tutor'],r['arm'],r['idx']]))]
def error(r):return flag(r)['E'] in set('AMGDL')
def prefix(i):
 z=ids[i];r=n[i];u=z['turns'];ts=r['turns']
 assert z['panel']==r['panel'] and r['end']=='natural' and error(r)
 assert r['problem']==z['problem']==cold_problem[i]
 assert ts[:len(u)]==u and ts[len(u)]['content']==z['arms']['T']
 assert [t['role'] for t in ts]==['student','teacher']*(len(ts)//2)
 return sum(t['role']=='student' for t in ts[len(u):])
cold_problem={i:h[i]['problem'] for i in ids}
tail={i:prefix(i) for i in ids}
assert all(r['problem']==ids[r['idx']]['problem'] for r in a if 'problem' in r)
assert all(r['transfer']['H']==flag(r)['H'] for r in list(n.values())+list(c.values()))
def effect(d,reps=10000):
 x=list(d);rng=random.Random(112681);s=sorted(mean0(rng.choices(x,k=len(x))) for _ in range(reps))
 return dict(n=len(x),delta=100*mean(x),ci=[100*s[int(reps*.025)],100*s[int(reps*.975)-1]],pos=sum(i>0 for i in x),neg=sum(i<0 for i in x))
def mean0(x):return sum(x)/len(x)
def S(tr,r,sub='transfer'):return tr[r][sub]
def outcomes(array):
 return dict(n=len(array),draws=16*len(array),H=sum(z['H'] for z in array),M=sum(z['M'] for z in array),W=sum(16-z['M']-z['H'] for z in array),pct=100*mean(z['H']/16 for z in array))
def compare(x,y,roster,what='transfer'):
 u=sorted(set(x)&set(y)&set(roster))
 a,b=[[S(t,i,what) for i in u] for t in [x,y]]
 return dict(arm=outcomes(a),ref=outcomes(b),effect=effect([(r['H']-s['H'])/16 for r,s in zip(a,b)]))
def catalog():
 tab={}
 for k,v in [('TR_history',h),('TR_live_N',n),('TR_live_C',c),('E_history',e),('E_live_N',en)]:
  tab[k]=compare(v,cold,ids)
  tab[k+'_all_allowed']=compare(v,cold,sorted(v))
  if v in [h,e]:tab[k+'_same']=compare(v,cold,ids,'same')
 for t,v in [('C',c),('E',en)]:
  tab[t+'_vs_live_N']=compare(v,n,ids)
 tab['E_history_vs_TR_history']=compare(e,h,ids)
 tab['C_vs_N_240']=compare(c,n,c)
 tab['C_vs_N_rest']=compare(c,n,set(c)-set(ids))
 for group in ('115316','115424','115721'):
  members=sorted(i for i in ids if ids[i]['panel']==group)
  for k,v in [('N',n),('history',h),('C',c),('E_history',e),('E_live',en)]:
   if set(members)&set(v):tab[group+k]=compare(v,cold,members)
  if group!='115316':
   tab[group+'_full_CN']=compare(c,n,[i for i in c if n[i]['panel']==group])
 flags={}
 for k,pred in [('Nerror',lambda i:error(n[i])),('Cerror',lambda i:error(c[i])),('Nonly',lambda i:error(n[i]) and not error(c[i])),('Conly',lambda i:error(c[i]) and not error(n[i])),('both',lambda i:error(c[i]) and error(n[i])),('neither',lambda i:not error(c[i]) and not error(n[i]))]:
  flags[k]=compare(c,n,[i for i in c if pred(i)])
 for v in ['N','C']:
  k=n if v=='N' else c
  sel=sorted(set(k)&set(ids))
  tab[v+'_labels']={tag:Counter(flag(k[i])[tag] for i in sel) for tag in ['Z','F','E','R']}
 D=defaultdict(Counter)
 for r in read(p/'follow/scores.json'):
  if r['arm'] in ('D','E'):
   D[r['arm']+'800'][r['id']]+=r['y800']=='H';D[r['arm']+'1600'][r['id']]+=r['y1600']=='H'
 def versus(x,ref='D800',roster=ids):
  b=sorted(set(roster)&set(x))
  return effect([x[i]['transfer']['H']/16-D[ref][ids[i]['id']]/4 for i in b])
 for label,v in [('N',n),('h',h),('cold',cold),('C',c),('E',en)]:
  tab[label+'_vs_D800']=versus(v)
 for label,sel in [('0',[i for i in ids if tail[i]==0]),('1',[i for i in ids if tail[i]==1]),('2plus',[i for i in ids if tail[i]>1])]:
  tab['tail'+label]=dict(Ncold=compare(n,cold,sel),N_E=versus(n,'E800',sel),N_T=effect([(n[i]['transfer']['H']/16-jj[ids[i]['id']]['T']['H800']/4) for i in sel]),Z=Counter(flag(n[i])['Z'] for i in sel))
 for x,name in [(n,'N'),(h,'hist')]:
  tab[name+'_other']=compare(x,cold,sorted(set(x)-set(ids)))
 tab['diff_full_prefix']=sum(h[i]['turns'][:len(ids[i]['turns'])]!=ids[i]['turns'] for i in ids)
 save('history.json',dict(tail=Counter(tail.values()),selection=flags,results=tab,
     per_case={ids[i]['id']:dict(native_remaining=tail[i],full={k:v[i]['transfer']['H'] for k,v in [('Cold',cold),('original_TR',h),('original_E',e),('N',n),('C',c),('live_E',en)] if i in v}) for i in ids}))
if __name__=='__main__':catalog()
