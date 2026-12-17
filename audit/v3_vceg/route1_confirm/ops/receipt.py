"""No pass/fail score reading. Dual accounting required, one allocated GPU second once."""
from exam import *
def accounting():
 js={p.stem:p.read_text().strip()for p in (W/'logs').glob('*.job')}
 assert set(js)=={f'{k}{i}'for k,ln in [('t',4),('j',3),('e',4)] for i in range(ln)}
 assert len(set(js.values()))==len(js)
 return js
def collect():
 ids=accounting()
 msg=','.join(sorted(ids.values()))
 last=read('sacct -nP -j'+msg+' -o JobIDRaw,State,ExitCode,Partition,ElapsedRaw,Start,End,NodeList,AllocTRES,MaxRSS')
 assert set(ids.values()).isdisjoint(read('squeue -h -u <CLUSTER_USER> -o "%i"').split())
 p=Path('logs/final_receipts.psv')
 if p.exists():assert p.read_text()==last
 else:p.write_text(last)
 return ledger()
def ledger():
 reg();verify();approval()
 js=accounting()
 allr={u[0]:u for u in (q.split('|')for q in Path('logs/final_receipts.psv').read_text().splitlines())}
 assert set(js.values())=={v for v in allr if '.'not in v}
 secs=Counter();jobs=[]
 for n,j in js.items():
  p,cost=secure(n)
  before={u[0]:u for u in (q.split('|')for q in Path('logs/'+j+'.psv').read_text().splitlines())}
  for v in [j,j+'.batch']:
   assert allr[v][1:3]==['COMPLETED','0:0']and allr[v][:9]==before[v][:9]
  row=allr[j];cfg=data(p/'stage.json')
  assert row[3]=='gpu'and int(row[4])==cost and 0<cost<3000 and cfg['wall_s']<3000
  assert 'gres/gpu=1'in row[8].split(',')and (datetime.fromisoformat(row[6])-datetime.fromisoformat(row[5])).total_seconds()==cost
  jobs.append(dict(stage=n,job=j,seconds=cost,begin=row[5],end=row[6],node=row[7],wall_s=cfg['wall_s'],main=row[1:3],batch=allr[j+'.batch'][1:3]))
  secs[n[0]]+=cost
 jobs.sort(key=lambda x:(x['begin'],x['job']))
 peak=max(sum(v['begin']<=t['begin']<v['end']for v in jobs)for t in jobs)
 assert peak<=3 and sum(secs.values())==reserved()<=10800
 for i in range(4):validate(i)
 wall=(datetime.fromisoformat(max(v['end']for v in jobs))-datetime.fromisoformat(jobs[0]['begin'])).total_seconds()
 s=sum(secs.values())
 return dict(jobs=jobs,by_stage=secs,peak=peak,elapsed_calendar_s=int(wall),seconds=s,spent_h100h=s/3600,stage_s=5990+s,prior_h100h=6.7214-5990/3600,remaining_h100h=6.7214-(5990+s)/3600)
if __name__=='__main__':
 d=collect();print('Sealed 11 dual receipts',d['seconds'],d['remaining_h100h'])
 dump('logs/ledger.json',d)
 with open('protocol/ready.sha256','x')as f:
  for k in ['protocol/predictions.sha256','protocol/release_beta.json','logs/ledger.json','logs/final_receipts.psv']+['raw/e%d/results.sha256'%i for i in range(4)]:
   print(digest(k),k,sep='  ',file=f)
