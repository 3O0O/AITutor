"""Independent local bridge. Reads only whitelisted aggregate panels and anonymized scores."""
import sys,json,csv,math,collections,re
from pathlib import Path
import numpy as np
p=Path(__file__).resolve().parent
d=p/'gain_validation_v4'
allowed=json.loads((p/'logs/archive.json').read_text())['regular']
def guard(event,args):
 if event in ('subprocess.Popen','socket.connect','os.system','socket.getaddrinfo'):raise RuntimeError(event)
 if event=='open' and isinstance(args[0],str):
  f=Path(args[0]).resolve()
  if f.is_relative_to(d) and str(f.relative_to(d)) not in allowed:raise PermissionError(f)
sys.addaudithook(guard)
for folder in ['interactive','cluster_null','allocation']:sys.path.insert(0,str(d/folder))
import build,analyze,precision
def j(q):return json.loads((d/q).read_text())
def table(q):return list(csv.DictReader((d/q).read_text().splitlines()))
def g(x,y):
 dy=y-x
 return dy+np.divide(x*np.maximum(dy,0),1-x,out=np.zeros_like(dy,dtype=float),where=x<1)
def iv(v):
 v=np.array(v,float)
 rng=np.random.default_rng(7719)
 boot=v[rng.integers(len(v),size=(30000,len(v)))].mean(axis=1)
 return np.round(100*np.array([v.mean(),*np.quantile(boot,[.025,.975]),v.std(ddof=1)]),6).tolist()
r={'intervals':'mean, marginal 95% paired percentile bootstrap lower, upper, across-unit sample SD, times 100. 30000 reps seed 7719. Exploratory only.'}
rows=table('results/protocol_rows.csv')
groups=[(b['panel'],[b[m]for m in 'abcdef'])for b in table('archive/input/groups.csv')]
batch={v:i for i,(_,vs) in enumerate(groups) for v in vs}
assert len(batch)==len(rows)==336 and len(groups)==56 and {v['id']for v in rows}==batch.keys()
pairs={v['id']:(int(v['historic']),int(v['live'])) for v in rows}
assert list(map(sum,zip(*pairs.values())))==[3366,3291]
r['panels']={}
for k in ['all','316','424','721','424+721']:
 vals={i:u for i,u in pairs.items() if k=='all' or groups[batch[i]][0] in k.split('+')}
 ab=analyze.compare(vals,batch)
 ab['subsample']={str(n):analyze.budget_variance(vals,n)for n in (1,2,4,8,16)}
 assert ab==j('cluster_null/result.json')['panels'][k]
 r['panels'][k]={t:v for t,v in ab['one'].items() if 'fraction' not in t}
 if k!='424+721':
  name='N_TR' if k=='all' else k
  z=precision.summarize(name,[(i,y,x)for i,(x,y)in vals.items()],groups)
  assert z==j('allocation/results.json')[name]
  if k=='all':r['allocation']=z['without_replacement']|{'posthoc':z['posthoc_pool']}
html=build.TARGET.read_bytes()
assert html==(d/'delivery'/build.TARGET.name).read_bytes()
data=json.loads(re.search(rb'id="payload" type="application/json">(.*?)</script>',html)[1])
r['screens']={}
for s,part in data.items():
 q=[(str(i),x,y)for i,(x,y)in enumerate([(x,y) for x,y,n in part['grid']for _ in range(n)])]
 assert len(q)=={'N_TR':336,'N_C':240}[s]
 if s=='N_TR':assert collections.Counter((y,x)for _,x,y in q)==collections.Counter(pairs.values())
 rev=[(i,y,x)for i,x,y in q]
 refs=j('paired_gate/results.json')[s]
 states=[[build.point(a,t,refs.get(('reversed' if m else 'N_first') if t==12 else ('unfiltered' if t==16 and m==0 else 'skip')))for t in range(17)]for m,a in enumerate([q,rev])]
 assert states==part['states'];part['states']=states
 r['screens'][s]=[u[12]for u in states]
assert build.render(data)==html and len(data)==2
x,a,b=np.array([[int(t[c])for t in rows] for c in ('cold','historic','live')])/16
whole=(g(x,a)+g(x,b))/2
assert np.allclose(whole,[float(t['whole'])for t in rows])
gap=whole-g(x,(a+b)/2)
L,H=np.minimum(a,b),np.maximum(a,b)
formula=np.divide(x*np.maximum(0,np.minimum(x-L,H-x)),2*(1-x),out=np.zeros_like(x),where=x<1)
assert np.allclose(formula,gap)
def batches(v):
 return [np.mean([z for z,u in zip(v,rows) if batch[u['id']]==k])for k in range(56)]
r['aggregation']={'positive':int((gap>1e-12).sum()),'avg_emit_minus_score_avg':iv(batches(gap)),
 'whole_minus_mix':iv(batches(whole-np.array([float(t['iid_mix'])for t in rows]))),
 'whole_minus_balanced':iv(batches(whole-np.array([float(t['balanced'])for t in rows])))}
z=table('results/comparisons.csv')
flip=[q for q in z if float(q['raw'])*float(q['Eq4'])<0]
clear=[q for q in flip if float(q['raw_lo'])*float(q['raw_hi'])>0 and float(q['Eq4_lo'])*float(q['Eq4_hi'])>0]
assert len(flip)==sum(int(v['opposite'])for v in z)
r['legacy']={'comparisons':len(z),'flips':len(flip),'both_clear':len(clear),'which':[[v['a'],v['b']]for v in flip]}
r['toy']={'A_eq4_16':sum(math.comb(16,h)*.55**h*.45**(16-h)*float(g(.5,h/16))for h in range(17)),'B_eq4_16':.25}
local=json.loads((p/'derived_inputs.json').read_text())
def rates(rows,n):
 assert all(len(v)==n and set(v)<=set('HMW') for row in rows for v in row)
 return np.array([[u.count('H') for u in row]for row in rows],float).T/n
def hm(rows):return [[sum(v.count(h)for v in arm)for h in 'HMW']for arm in zip(*rows)]
r['TUF']={};allarm={}
for m,v in local['TUF'].items():
 t,u,f=rates(v,4)
 assert len(v)==124
 allarm[m]={'U-T':u-t,'F-T':f-t,'F-U':f-u}
 r['TUF'][m]={'HMW':hm(v),**{k:iv(arr) for k,arr in allarm[m].items()}}
for m in ['forced','1600']:
 r['TUF'][m+' minus 800']={k:iv(arr-allarm['800'][k])for k,arr in allarm[m].items()}
r['calibration']={}
for k,protocols in local['N0RGW'].items():
 r['calibration'][k]={}
 for m,vs in protocols.items():
  x,recheck,guide,worked=rates(vs,8)
  raw=np.array([recheck,guide,worked])-x
  eq=g(x,np.array([recheck,guide,worked]))
  result={'HMW':hm(vs)}
  for label,values in [('D',raw),('G4',eq),('G4-D',eq-raw)]:
   result[label]={'means_RGW':np.round(values.mean(axis=1)*100,6).tolist(),**{q:iv(values[i]-values[j])for q,i,j in [('G-R',1,0),('W-R',2,0),('G-W',1,2)]}}
  r['calibration'][k][m]=result
# Six exploratory interactions in the very same families. No reliance on marginal nominal intervals.
z=np.stack([allarm[m][k]-allarm['800'][k]for m in ['forced','1600']for k in ['U-T','F-T','F-U']],axis=1)
rng=np.random.default_rng(7719)
b=np.vstack([z[rng.integers(len(z),size=(500,len(z)))].mean(axis=1) for _ in range(60)])
r['six_interactions_bonferroni_95']=dict(zip([m+' '+k for m in ['forced-800','1600-800']for k in ['U-T','F-T','F-U']],np.round(100*np.quantile(b,[.025/6,1-.025/6],axis=0).T,6).tolist()))
# Verify Qwen public labels using only the already screened MATH IDs, never the Eduardo roster.
import runpy
pa=runpy.run_path(str(d/'stage1/public_analysis.py'))
frozen=(d/'external/roster/frozen.txt').read_text().splitlines()
pub={u['uid']:u for u in table('external/public_labels.csv')if u['panel']=='Q35_math500'}
subset=[pub[i]for i in frozen]
comp=pa['analyze'](subset)
assert json.loads(json.dumps(comp))==j('results/public_32.json')['panels']['Q35_frozen192']
hits=np.array([[q['correct'][:16].count('1'),q['correct'][16:].count('1')]for q in subset])
assert list(hits.sum(axis=0))==[2977,2967]
v,w=hits.T/16
sym=(g(v,w)+g(w,v))/2
r['q35']={'items':len(subset),'hits':hits.sum(axis=0).tolist(),'metrics':comp['metrics'],'31of32':int((hits.sum(1)==31).sum()),'share':float(sym[hits.sum(1)==31].sum()/sym.sum())}
f=p/'logs/bridge.json' 
if f.exists():assert json.loads(f.read_text())==r
else:f.write_text(json.dumps(r,indent=2))
print('OK: public Q35, 5 classroom laws, 4 allocations, 68 HTML states, 43 comparison signs, paired decodes and scoring stress tests.')
