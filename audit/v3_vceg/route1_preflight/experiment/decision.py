"""Offline only after final logs sealed. Exact equality on rationals. Never evaluate a decoded expression."""
from gate import *
from package import FROZEN
from lineage import check_stage
from probe import audit_run,throughput
import re
def lastbox(s):
 m=list(re.finditer(r'\\boxed\s*\{',s))
 if not m:return ''
 pos=m[-1].end();d=1
 for j in range(pos,len(s)):
  if s[j]=='{':d+=1
  if s[j]=='}':d-=1
  if d==0:return s[pos:j].strip()
 return ''
def mark(s,truth):
 b=lastbox(s)
 if not b:return 'M'
 t=b.strip().replace('−','-')
 if len(t)>=2 and t[0]==t[-1]=='$':t=t[1:-1].strip()
 if re.fullmatch(r'[+-]?\d{1,3}(?:\\,\d{3})+(?:\.\d+)?',t):t=t.replace('\\,','')
 if re.search(r'\d\s+\d',t):return 'W'
 t=re.sub(r'\s+','',t)
 if re.fullmatch(r'[+-]?\d{1,3}(,\d{3})+(\.\d+)?',t):t=t.replace(',','')
 f=re.fullmatch(r'([+-]?)\\(?:d|t)?frac\{(-?\d+)\}\{(\d+)\}',t)
 try:
  if f:val=(-1 if f[1]=='-'else 1)*F(int(f[2]),int(f[3]))
  elif re.fullmatch(r'[+-]?(?:\d+/\d+|\d+(?:\.\d*)?|\.\d+)',t):val=F(t)
  else:return 'W'
  return 'H' if val==F(truth)else 'W'
 except (ZeroDivisionError,ValueError):return 'W'
def statistics(teach,probe,remaining):
 rows=[];actions={}
 for where,kind in [(teach,'teach'),(probe,'probe'),(remaining,'remaining')]:
  check_stage(where,kind,FROZEN,teach)
 cost=[audit_run(p,kind)for p,kind in zip((teach,probe,remaining),('teach','probe','remaining'))]
 assert len({z['job']for z in cost})==3 and sum(z['seconds']for z in cost)<=2120
 flow=throughput(teach,probe)
 assert flow['passed'] and get(remaining/'stage.json')['probe_data']==flow
 for j in range(8):
  b=f'b{j:02}';f=FROZEN/b;w=probe if j==0 else remaining
  pre=teach/'outputs'/b
  q=get(f/'source.json');keys=get(f/'keys.json')
  a=get(pre/'A.json');c=get(pre/'B.json');g=get(f/'demo.json')
  assert len(q)==8 and set(a)==set(c)==set(g)==set(q)
  actions.update({k:dict(A=a[k]['text'],B=c[k]['text'],C=g[k])for k in q})
  data=get(w/'outputs'/(b+'.json'))
  assert {tuple(r['key'])for r in data}==set(schedule(sorted(q)))and len(data)==960
  for r in data:
   assert r['seed']==r['key'][-1] and r['cap']==1600 and r['finish']in ('stop','length')
   assert len(r['ids'])<=1600 and r['closed_n']<=800
   assert ('redo'in r)==(len(r['ids'])>736)
   if 'redo'in r:
    assert r['redo']['seed']==seed(r['seed'],'close')and r['redo']['finish']in ('stop','length')
    assert 0<r['redo']['cap']<64 and r['closed_n']==800-r['redo']['cap']+len(r['redo']['ids'])
   else:assert r['closed_n']==len(r['ids'])and r['closed']==r['n1600']==r['n800']
   k=r['key'][0]
   rows.append({'key':r['key'],**{t:mark(r[t],keys[k]['alpha'])for t in ['n800','n1600','closed']}})
 return decide(rows,sorted(actions),actions),rows
if __name__=='__main__':
 assert len(sys.argv)==5
 paths=list(map(Path,sys.argv[1:]))
 result,rows=statistics(*paths[:3])
 store(paths[-1],dict(result=result,rows=rows))

