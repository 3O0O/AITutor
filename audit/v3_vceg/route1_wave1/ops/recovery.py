"""Single-fault recovery controller. Separate explicit commands for receipt and release.
Only a wholly new, successful original GPU probe can be used in the official decision.
The first TIMEOUT is counted in addition to every cost in the original valid chain.
"""
from pathlib import Path
import time,subprocess,os,json,datetime,tarfile,sys,math
import pull
W=pull.ROOT
BASE=W/'recovery';R=BASE/'results';T=W/'results/teach';P=W.parent/'route1_preflight/experiment'
sys.path.insert(0,str(P))
from package import bundle,FROZEN
from gate import store,get
from probe import throughput,audit_run
from lineage import check_stage,checksum
def verify_initial():
 os.chdir(W)
 for f in ['v1','recovery','stats']:
  subprocess.run(['shasum','-a','256','-c','protocol/'+f+'.sha256'],stdout=subprocess.DEVNULL,check=True)
 stop=get('logs/probe_stop.json')
 assert stop['sacct_gate']=='STOP_TIMEOUT' and stop['actual_gpu_seconds']==851 and not stop['scored']
 assert get('results/probe/stage.json')==get('recovery/results/probe/stage.json')
 assert checksum(W/'results/probe/stage.sha256')==checksum(R/'probe/stage.sha256')=='d33dcf891063e3d1590db4abeebc154e8e4cb56496a82da5cf7e53301ff78d14'
 assert audit_run(T,'teach')['seconds']==610
 assert (BASE/'logs/probe.job').read_text().strip()=='116541'
def fetch(phase):
 assert phase in ['probe','remaining']
 verify_initial()
 pull.ROOT=BASE;pull.SERVER+='/recovery'
 j=(BASE/'logs'/(phase+'.job')).read_text().strip()
 assert j.isdigit()
 while True:
  _,rows=pull.poll(j)
  if len(rows)==2 and all(x[1]not in ('RUNNING','COMPLETING','PENDING','CONFIGURING') for x in rows):break
  if rows and rows[0][1].startswith('CANCELLED') and len(rows)==1:
   assert rows[0][3]=='0' and not rows[0][4]
   (BASE/'logs'/(j+'.pending')).write_text('|'.join(rows[0]))
   raise SystemExit('withdrawn without allocation')
  time.sleep(4)
 assert pull.pull(phase)==0
 check_stage(R/phase,phase,FROZEN,T)
 if phase=='probe':
  g=evaluate()
  store(BASE/'logs/recovery_gate.json',g);print(json.dumps(g),flush=True)
 else:
  assert verified_complete()
  print('ready')
def evaluate():
 verify_initial()
 flow=throughput(T,R/'probe')
 assert flow['probe']['job']=='116541' and flow['teach']['job']=='116517'
 check_stage(R/'probe','probe',FROZEN,T)
 sec=flow['probe']['seconds']
 total=flow['spent']+241;assert total==851+sec
 limit=60*((2100-total)//60)
 return dict(old_timeout_charged=241,spent=total,registered_limit=limit,original_successful_chain=flow,passed=flow['passed'] and flow['projection']<=limit)
def release():
 g=evaluate()
 assert g==get(BASE/'logs/recovery_gate.json') and g['passed']
 # Reserve haul and local scoring time separately from billed seconds.
 deadline=datetime.datetime(2026,12,17,3,31,tzinfo=datetime.timezone(datetime.timedelta(hours=8))).timestamp()
 available=60*math.floor((deadline-time.time()-95)/60)
 sec=min(available,g['registered_limit'])
 assert sec>=g['original_successful_chain']['projection'] and sec+g['spent']<=2100,(sec,g)
 assert not (BASE/'logs/remaining.job').exists()
 p=R/'remaining'
 z=bundle('remaining',p,T,R/'probe')
 cfg=get(p/'stage.json')
 assert g['spent']==cfg['spent']+241 and sec<=cfg['ceiling_seconds']
 # Internal check is unchanged. A lower scheduler ceiling is binding even if the original bundle would allow more.
 store(p/'RELEASE.json',dict(bundle=z,stage='remaining',prior_gpu_seconds=cfg['spent'],teach_sealed=True,probe_passed=True,authorized=True,preflight='CLEARED',scope='R1 discovery only',amendment=checksum(W/'protocol/recovery.sha256'),effective_spent=g['spent'],hard_wall_s=sec))
 record=dict(prior=g['spent'],max_wall=sec,projected=g['original_successful_chain']['projection'],job_payload=z,available=available,issued_at=time.time())
 store(BASE/'logs/rolling.json',record)
 tar=BASE/'custody/remaining.tar'
 with tarfile.open(tar,'x',format=tarfile.USTAR_FORMAT)as a:a.add(p,arcname='remaining')
 cmd=f'set -e;umask 077;cd {pull.SERVER}/recovery;test ! -e remaining;tar -xf -;cd remaining;sha256sum --quiet -c stage.sha256;test $(squeue -u <CLUSTER_USER> -p gpu -h|wc -l) -lt 3;sbatch --parsable --partition=gpu --qos=gpu_queue --gres=gpu:1 --time=00:{sec//60:02}:00 discovery.sbatch'
 with tar.open('rb')as source:
  j=subprocess.check_output(pull.SSH+[cmd],stdin=source).decode().strip().split(';')[0]
 assert j.isdigit()
 with (BASE/'logs/remaining.job').open('x')as f:print(j,file=f)
 print(record,j)
def verified_complete():
 g=evaluate();assert g['passed'] and g==get(BASE/'logs/recovery_gate.json')
 budget=get(BASE/'logs/rolling.json');assert budget['prior']==g['spent']
 assert budget['projected']<=budget['max_wall']<=g['registered_limit']
 check_stage(R/'remaining','remaining',FROZEN,T)
 s=audit_run(R/'remaining','remaining')
 assert int(s['seconds'])<=budget['max_wall'] and g['spent']+s['seconds']<=2120
 return True
if __name__=='__main__':
 if sys.argv[1:] in (['fetch','probe'],['fetch','remaining']):fetch(sys.argv[2])
 elif sys.argv[1:]==['release']:release()
 elif sys.argv[1:]==['check']:assert verified_complete()
 else:raise SystemExit('fetch probe | release | fetch remaining | check')
