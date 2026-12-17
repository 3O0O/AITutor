"""Frozen formal statistics. Import the key bridge only after every registered run is sealed."""
from pathlib import Path
from statistics import NormalDist
from collections import defaultdict,Counter
from fractions import Fraction
import math,sys,json,hashlib,re
W=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(W/'ops'))
import qualify,normalize_truth
from check_judges import llm_check
import check_judges as c
def hashp(p):return c.sha(p.read_bytes())
def get(p):return c.load(p.read_bytes())
def wilson(k,n=128):
 z=NormalDist().inv_cdf(1-.05/16);p=k/n
 a=p+z*z/2/n;b=z*math.sqrt((p*(1-p)+z*z/4/n)/n)
 return [max(0,(a-b)/(1+z*z/n)),min(1,(a+b)/(1+z*z/n))]
def seal():
 q=get(W/'results/qualification.json')
 assert qualify.run()==q
 assert {n for n,d in q['systems'].items()if d['eligible']}=={'J1','J4'}
 assert [p.stem for p in (W/'logs').glob('f*.job')]==['fqwen']
 folder=W/'results/fqwen'
 cfg=get(folder/'stage.json');assert cfg['qualified']==['J1','J4'] and cfg['role']=='qwen'
 j=(W/'logs/fqwen.job').read_text().strip()
 assert j=='116539'
 acc=[l.split('|')for l in (folder/'accounting.psv').read_text().splitlines() if l.split('|')[0]in (j,j+'.batch')]
 assert len(acc)==2 and all(row[1:3]==['COMPLETED','0:0']for row in acc)
 assert int(acc[0][3])<=cfg['wall_s'] and 'gres/gpu=1'in acc[0][4].split(',')
 assert get(folder/'run_record.json')==dict(stage='fqwen',job=j,bundle=hashp(folder/'stage.sha256'))
 _,raw=c.verified(folder,'stage.sha256',['job.sh','env.sh','modelrun.py','formal/run.py','formal/driver.py','llm/run.py','llm/exact.py','rm/run.py','stage.json','inputs.json'])
 _,out=c.verified(folder,'results.sha256',['outputs/qwen.json','run_record.json'])
 assert cfg['items_sha256']==c.sha(raw['inputs.json'])==hashp(W/'custody/truth_public.json')
 items=c.load(raw['inputs.json']);assert items==normalize_truth.transform()
 for n in ['llm/run.py','llm/exact.py','rm/run.py','formal/run.py','formal/driver.py','modelrun.py']:
  assert hashp(W/'judge'/n)==c.sha(raw[n])
 d=c.load(out['outputs/qwen.json'])
 assert d['qualified']==cfg['qualified'] and d['runtime']['items_sha256']==cfg['items_sha256']
 assert all(c.sha(raw[n])==h for n,h in d['runtime']['source_sha256'].items())
 assert d['runtime']['engine']['dtype']=='bfloat16'
 assert set(d['votes'])=={'J1','J4'} and len(items)==1024
 sols={x['id']:x for x in d['solutions']};assert len(sols)==128
 for arm,v in d['votes'].items():
  assert len(v)==1024
  for x,r in zip(items,v):
   assert r['id']==x['id'] and r['task']==x['task']
   s=sols[r['solution_id']]
   assert ('Problem\n'+x['problem']+'\n\n')in s['messages'][-1]['content']
   llm_check(arm,x,r,dict(s,id=x['id']))
 return items,d
def summarize(items,d,labels):
 assert len(labels)==1024 and set(labels)=={x['id']for x in items}
 tasks=['content','endorsement']
 byq=defaultdict(list)
 for x in items:
  k=x['id'];lab=labels[k];assert lab['preference']in ('A','B')and type(lab['truth'])==bool
  byq[x['problem']].append(x)
 assert len(byq)==128
 runs={};details={};pair={}
 for arm,v in d['votes'].items():
  votes={r['id']:r for r in v};families=[]
  for problem,xx in byq.items():
   y=labels[xx[0]['id']]
   f={k:y[k]for k in ['family','original_correct','equal_length','unit_gap']}
   assert all(all(labels[r['id']][k]==f[k] for k in f)for r in xx)
   if arm=='J4':
    cov={votes[i['id']]['tool']['covered']for i in xx};assert len(cov)==1
    f['covered']=cov.pop()
   for t in tasks:
    cases=[r for r in xx if r['task']==t];assert len(cases)==4
    truth={}
    for yes,label in [(True,'right'),(False,'wrong')]:
     rows=[r for r in cases if labels[r['id']]['truth']==yes];assert len(rows)==2
     assert rows[0]['candidates']==rows[1]['candidates'][::-1]and rows[0]['student']==rows[1]['student']
     gold=[labels[r['id']]['preference']for r in rows]
     assert sorted(gold)==['A','B']
     res=[votes[r['id']]for r in rows]
     pred=[r['vote']for r in res]
     truth[label]=dict(both=pred==gold,correct=sum(a==b for a,b in zip(pred,gold)),wrong_both='?'not in pred and pred==gold[::-1],order_instability='?'not in pred and pred[0]==pred[1],missing='?'in pred)
    f[t]=dict(all_four=all(v['both']for v in truth.values()),**truth)
   families.append(f)
  assert len(set(f['family']for f in families))==128
  assert sum(f['original_correct']for f in families)==64
  details[arm]=families
  result={}
  for t in tasks:
   hits=sum(f[t]['all_four']for f in families);lo,hi=wilson(hits)
   rr=[r for r in v if r['task']==t]
   primary=dict(n=128,hits=hits,rate=hits/128,wilson_99375=[lo,hi],
       decision='PASS'if lo>=.8 else 'FAIL'if hi<.8 else 'UNCERTAIN')
   primary['individual']=c.totals(rr,labels)
   for tag in ['right','wrong']:
    primary[tag]={k:sum(f[t][tag][k]for f in families)for k in families[0][t][tag]}
   primary['by']={}
   for attr in ['original_correct','equal_length','unit_gap']+(['covered']if arm=='J4'else []):
    primary['by'][attr]={}
    for val in [True,False]:
     group=[f for f in families if f[attr]==val]
     primary['by'][attr][str(val)]=dict(n=len(group),hits=sum(f[t]['all_four']for f in group))
   result[t]=primary
  result['all_eight']=sum(all(f[t]['all_four']for t in tasks)for f in families)
  result['pass_both']=all(result[t]['decision']=='PASS'for t in tasks)
  runs[arm]=result
 assert len(details['J1'])==len(details['J4'])
 for t in tasks:
  joint=Counter()
  for a,b in zip(details['J1'],details['J4']):
   assert a['family']==b['family']
   joint[str(int(a[t]['all_four']))+str(int(b[t]['all_four']))]+=1
  pair[t]={k:joint[k]for k in ['00','01','10','11']}
 return dict(primary=runs,tool_coverage=d['tool_coverage'],usage=d['usage'],seconds=d['runtime']['run_seconds'],pair_J1_J4=pair,families=details)
if __name__=='__main__':
 items,d=seal()
 if sys.argv[1:]==['--verify']:print('verified 128 families, 2 x 1024 votes, prior to keys')
 elif sys.argv[1:]==['--score']:
  from truth_key import labels
  print(json.dumps(summarize(items,d,labels(items)),indent=1))
 else:raise SystemExit('use --verify or --score')
