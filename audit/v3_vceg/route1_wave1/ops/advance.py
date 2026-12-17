"""Chain only the 3 expressly approved discovery phases, with the frozen probe decision."""
from pull import *
import datetime
os.chdir(ROOT)
sys.path.insert(0,str(ROOT.parent/'route1_preflight'/'experiment'))
from probe import throughput,audit_run
from lineage import check_stage
from package import FROZEN
def event(*a):print(datetime.datetime.now().isoformat('seconds' if False else ' ',timespec='seconds'),*a,flush=True)
def next_step(phase):
 j=(ROOT/'logs'/(phase+'.job')).read_text().strip().split(';')[0];assert j.isdecimal()
 while True:
  a,r=poll(j)
  if len(r)==2 and all(v[1]=='COMPLETED'for v in r):break
  if r and r[0][1]not in ('PENDING','RUNNING','CONFIGURING','COMPLETING','COMPLETED'):
   pull(phase);sys.exit('unexpected state')
  time.sleep(12)
 root=ROOT/'results'/phase
 if not (root/'accounting.psv').exists() or not (root/'results.sha256').exists():
  assert pull(phase)==0
 check_stage(root,phase,FROZEN,ROOT/'results/teach')
 event('audited',phase,audit_run(root,phase))
 if phase=='probe':
  data=throughput(ROOT/'results/teach',root)
  (ROOT/'logs/probe_gate.json').write_text(json.dumps(data,indent=1))
  event('probe',data)
  if not data['passed']:sys.exit('THROUGHPUT STOP')
def main():
 for i,stage in enumerate(['teach','probe','remaining']):
  f=ROOT/'logs'/(stage+'.job')
  if not f.exists():
   assert i>0 and not (ROOT/'results'/stage).exists()
   assert time.time()<datetime.datetime(2026,12,17,3,29,tzinfo=datetime.timezone(datetime.timedelta(hours=8))).timestamp()
   subprocess.run(['bash','ops/t1submit.sh',stage],check=True)
  next_step(stage)
 event('T1 complete, ready to score locally')
if __name__=='__main__':main()
