"""Offline Wave 2 accounting. Wall time is charged once per single-card allocation."""
from pathlib import Path
import json,datetime as dt
from decimal import Decimal
import sys
W=Path(__file__).resolve().parents[1]
def get(path):return json.loads(path.read_bytes())
def record():
 base=get(W.parent/'route1_wave1/results/ledger.json')
 assert sum(v['seconds']for v in base['jobs'])==base['total_seconds']==1951
 ids={f.read_text().strip():f.stem for f in (W/'logs').glob('*.job')}
 wait=W/'custody/waiting'
 ids[(wait/'jrm.job').read_text().strip()]='queued-jrm'
 assert len(ids)==1+len(list((W/'logs').glob('*.job')))
 rows={}
 for line in (W/'logs/final_receipts.psv').read_text().splitlines():
  r=line.split('|');jid=r[0];assert jid not in rows;rows[jid]=r
 assert set(ids)=={k for k in rows if '.'not in k}
 jobs=[];events=[]
 for job,name in sorted(ids.items()):
  j=rows[job];b=rows.get(job+'.batch')
  folder=wait if name=='queued-jrm' else W/'results'/name
  a={l.split('|')[0]:l.split('|') for l in (folder/'accounting.psv').read_text().splitlines()}
  g='jury'if 'j'in name else 'T1'
  elapsed=int(j[4])
  def compare(z):assert a[z[0]][:5]==z[:3]+[z[4],z[8]]
  compare(j)
  if b is None:
   assert elapsed==0 and not j[8] and j[1].startswith('CANCELLED') and not (folder/'outputs').exists()
   ok=False
  else:
   compare(b)
   assert 'gres/gpu=1' in j[8].split(',') and 0<elapsed<3000 and j[3]in ('gpu','debug')
   assert j[3]==('debug'if (W/'logs'/(name+'.mig')).exists()else'gpu')
   cfg=get(folder/'stage.json');cap=cfg.get('ceiling_seconds',cfg.get('wall_s')); assert cap<3000
   assert abs((dt.datetime.fromisoformat(j[6])-dt.datetime.fromisoformat(j[5])).total_seconds()-elapsed)<=1
   events.extend([(j[5],1),(j[6],-1)])
   ok=b[1:3]==j[1:3]==['COMPLETED','0:0']
   if ok:assert elapsed<=cap and (folder/'results.sha256').is_file()
  jobs.append(dict(id=job,stage=name,group=g,main=j[1:3],partition=j[3],batch=b[1:3] if b else None,
                   seconds=elapsed,ok=ok,start=j[5],end=j[6],node=j[7],tres=j[8]))
 peak=cur=0
 for t,v in sorted(events):
  cur+=v;peak=max(peak,cur)
 assert not cur and peak<=3
 spent={k:sum(j['seconds']for j in jobs if j['group']==k)for k in ('T1','jury')}
 assert spent['T1']<=2520 and spent['jury']<=1980
 total=sum(spent.values());prior=base['total_seconds']
 remaining=Decimal('6.7214')-Decimal(prior+total)/3600
 assert total<=4500 and remaining>=Decimal('4.9')
 return dict(jobs=jobs,seconds=spent,peak=peak,wave1_seconds=prior,wave2_seconds=total,combined_seconds=total+prior,
  wave2_h100h=round(total/3600,9),remaining_h100h=round(float(remaining),9))
if __name__=='__main__':print(json.dumps(record(),ensure_ascii=False,indent=2))
