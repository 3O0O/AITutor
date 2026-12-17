from pathlib import Path
import json
from datetime import datetime
program=['E1','E3','H7']
def read(p):return json.loads(Path(p).read_bytes())
def put(p,v):
 p=Path(p)
 if p.exists():assert read(p)==json.loads(json.dumps(v,allow_nan=False)),str(p)
 else:
  with p.open('x') as out:json.dump(v,out,ensure_ascii=False,indent=1,allow_nan=False)
def job(tag):return Path('logs/'+tag+'.job').read_text().strip()
def ledger():
 d={u[0]:u for u in [s.split('|') for s in Path('logs/sacct.psv').read_text().splitlines()]}
 total=0;rows={}
 for tag in program:
  k=job(tag);a=d[k]
  assert a[1]=='calteach' and a[2]=='gpu' and 'gres/gpu=1' in a[9]
  for b in (k,k+'.batch'):assert d[b][3:5]==['COMPLETED','0:0'],(b,d[b][3:5])
  total+=int(a[5])
  rows[tag]=dict(job=k,sec=int(a[5]),submit=a[6],start=a[7],end=a[8],main_and_batch='COMPLETED 0:0')
 dt=datetime.fromisoformat
 begin=min(dt(x['submit']) for x in rows.values());end=max(dt(x['end']) for x in rows.values())
 assert total<=1440
 r=dict(jobs=rows,allocation_seconds=total,h100h=total/3600,balance=6.9261-total/3600,submission_to_complete_sec=int((end-begin).total_seconds()))
 put("ledger.json",r);print(r)
if __name__=='__main__':ledger()
