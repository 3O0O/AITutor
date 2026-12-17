"""Bound pending Wave-1 jobs to the approved window. Never cancel a running job."""
from pull import *
import datetime
Z=datetime.timezone(datetime.timedelta(hours=8))
end=datetime.datetime(2026,12,17,3,31,tzinfo=Z).timestamp()
def guard():
 os.chdir(ROOT)
 jobs={'jmistral':'116527','jqwen':'116529','jllama':'116530'}
 for stage,n in jobs.items():assert Path('logs',stage+'.job').read_text().strip()==n
 prev=None
 while jobs:
  now=time.time()
  if now>end+60:break
  data=read('squeue -h -u <CLUSTER_USER> -j '+','.join(jobs.values())+' -o "%i|%P|%T|%M|%L|%S|%j"')
  cur=data.splitlines()
  if cur!=prev:
   print(datetime.datetime.now(Z).isoformat(timespec='seconds'),cur,flush=True)
   prev=cur
  tab={x.split('|')[0]:x.split('|')for x in cur}
  for name,n in list(jobs.items()):
   row=tab.get(n)
   if not row:
    _,r=poll(n)
    if r and r[0][1]not in ('CONFIGURING','PENDING','RUNNING','COMPLETING'):jobs.pop(name)
    continue
   assert row[-1]=='route1-'+name
   if row[2]!='PENDING':jobs.pop(name);continue
   cap=json.load(open('results/'+name+'/stage.json'))['wall_s']
   if end-now<cap+95:
    # State guard is applied again by the scheduler.
    read('scancel --state=PENDING '+n)
    print('window: pending withdrawal requested for',name,n,flush=True)
  if jobs:time.sleep(15)
if __name__=='__main__':guard()
