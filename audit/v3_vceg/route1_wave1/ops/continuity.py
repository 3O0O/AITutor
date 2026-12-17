"""Outcome-blind T1 audit. No exam text, keys, transfer items or per-arm outcome statistics."""
import sys,json,math
from pathlib import Path
W=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(W.parent/'route1_preflight/experiment'))
from gate import seed,teacher,sha,get,code,ARMS
from collections import Counter
def inspect():
 p=W/'results/teach'
 rec=get(p/'run_record.json')
 assert rec=={'stage':'teach','job':'116517','bundle':sha((p/'stage.sha256').read_bytes())}
 for g in ('stage','results'):
  for line in (p/(g+'.sha256')).read_text().splitlines():
   h,n=line.split('  ')
   assert n.split('/')[0] not in ('..','') and sha((p/n).read_bytes())==h
 cnt=Counter();kids=[];seeds=[]
 for j in range(8):
  block='b%02d'%j;src=p/'in'/block;o=p/'outputs'/block
  assert sorted(x.name for x in src.iterdir())==['demo.json','source.json']
  q=get(src/'source.json');ks=sorted(q);d=get(src/'demo.json')
  c=get(o/'cold.json');ab={a:get(o/(a+'.json'))for a in 'AB'}
  assert len(q)==8 and all(sorted(m)==ks for m in [d,c,*ab.values()]);kids+=ks
  for i,k in enumerate(ks):
   assert c[k]['seed']==seed(k,'cold') and c[k]['cap']==800
   cnt['prefixes']+=1
   for a,x in ab.items():
    b=x[k]
    assert b['batch_index']==i and b['batch_seed']==seed(a,block)
    assert b['prompt_sha']==sha(code(teacher(q[k],c[k]['text'])))
    cnt['verified_tutor_prompt_hashes']+=1
   cnt['verified_common_prefixes']+=ab['A'][k]['prompt_sha']==ab['B'][k]['prompt_sha']
  rr=get(o/'room.json')
  assert len(rr)==64 and {(r['k'],r['a'],r['t']) for r in rr}=={(k,a,t) for k in ks for a in ARMS for t in range(2)}
  for r in rr:
   cnt['classrooms']+=1
   cnt['first_turn_cap']+=r['x']['finish']=='length'
   cnt['second_turn_cap']+=r['y']['finish']=='length'
   cnt['both_turns_cap']+=all(r[t]['finish']=='length'for t in 'xy')
   cnt['either_turn_cap']+=any(r[t]['finish']=='length'for t in 'xy')
   for i,index in enumerate('xy',1):
    m=r[index]
    assert m['seed']==seed(r['k'],r['a'],r['t'],i) and m['cap']==500
    assert 0<len(m['ids'])<=500 and m['finish']in ['stop','length']
    seeds.append(m['seed']);cnt['continuations']+=1
    cnt['continuations_length_cap']+=m['finish']=='length'
    cnt['generated_classroom_tokens']+=len(m['ids'])
 assert sorted(kids)==get(W/'inventory/roster64.json')and len(set(kids))==64
 assert len(set(seeds))==1024 and cnt['verified_common_prefixes']==64
 return dict(cnt)
def curve():
 # Hypothetical new GPU allowance feasibility only, never approval or a submitted job.
 r=get(W/'logs/probe_stop.json');s=r['probe']['elapsed_block_s']
 overhead=241-s
 def proj(t):return math.ceil(overhead+t)+math.ceil((math.ceil(overhead+t)-t)+7.7*t+30)
 rows=[]
 for t in (80,90,100,110,115,120,130,140,150,160,180,202.124):
  p=math.ceil(overhead+t);last=(2100-851-p)//60*60; est=math.ceil(p-t+7.7*t+30)
  rows.append(dict(block_seconds=t,assumed_probe_seconds=p,forecast=est,last_limit=last,conditional_ok=p<=240 and last>=est,conditional_token_rate=round(637940/t,1)))
 return dict(counterfactual_only=True,observed_overhead=overhead,projected_new_budget_if_same_speed=proj(s),projected_total_including_timeout=851+proj(s),scenarios=rows)
if __name__=='__main__':print(json.dumps(dict(teach=inspect(),planning=curve()),indent=2))
