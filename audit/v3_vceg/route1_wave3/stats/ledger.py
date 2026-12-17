from common import *
from datetime import datetime
def parse(p):
 rows=[x.split('|')for x in p.read_text().splitlines()if x]
 a={r[0]:r[1:]for r in rows};assert len(a)==len(rows)
 return a
def analyze():
 money=get(V/'results/ledger.json');prior=money['combined_seconds']
 assert prior==money['wave1_seconds']+money['wave2_seconds']==4151
 jobs=[];group=Counter()
 complete=parse(W/'logs/final_receipts.psv')
 for s in 'aprm aq am brm bll bq bm bqr'.split():
  j=(W/'logs'/(s+'.job')).read_text().strip()
  a=parse(W/'logs'/(j+'.psv'));cfg=get(W/'raw'/s/'stage.json')
  b=parse(W/'raw'/s/'accounting.psv')
  for k in [j,j+'.batch']:
   assert a[k][:8]==complete[k][:8]
   if s=='bq':
    assert j=='116592' and a[k][:2]==(['TIMEOUT','0:0']if k==j else['CANCELLED','0:15'])
    assert not(W/'raw'/s/'results.sha256').exists()
   else:assert a[k][:2]==['COMPLETED','0:0']
   assert b[k]==a[k][:2]+[a[k][3],a[k][7]]
  rec=a[j];assert rec[2]==cfg['partition'] and 'gres/gpu=1'in rec[7].split(',')
  start,end=rec[4:6];secs=int(rec[3])
  assert (datetime.fromisoformat(end)-datetime.fromisoformat(start)).total_seconds()==secs
  assert (s=='bq'and secs==443)or 0<secs<=cfg['wall_s']<2700
  group[cfg['task']]+=secs
  jobs.append(dict(stage=s,id=j,main=rec[:2],batch=a[j+'.batch'][:2],start=start,end=end,partition=rec[2],seconds=secs,node=rec[6],included=s!='bq',gpu='H100 (timeout)' if s=='bq' else get(W/'raw'/s/'outputs'/(cfg['roles'][0]+'.json'))['record']['gpu']))
 assert len(set(x['id'] for x in jobs))==len(jobs)
 jobs.sort(key=lambda x:x['start'])
 def peak(allowed):
  return max(sum(y['start']<=x['start']<y['end'] and y['partition']in allowed for y in jobs) for x in jobs)
 n=sum(group.values())
 remaining=6.7214-(prior+n)/3600
 assert group['A']<=1440 and group['B']<=1260 and n<=2880 and remaining>=4.75
 assert peak(['gpu'])<=3 and peak(['debug'])<=1
 return dict(jobs=jobs,peak=peak(['gpu','debug']),gpu_peak=peak(['gpu']),debug_peak=peak(['debug']),base_hours=6.7214,seconds=group,wave1_seconds=money['wave1_seconds'],wave2_seconds=money['wave2_seconds'],wave3_seconds=n,combined_seconds=n+prior,wave3_h100h=round(n/3600,9),remaining_h100h=round(remaining,9))
if __name__=='__main__':
 d=analyze();save(sys.argv[1],d);print({k:v for k,v in d.items() if k!='jobs'})
