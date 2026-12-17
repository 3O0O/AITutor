"""Pre-scoring scheduling exception for small models only. Never relaunch a started allocation."""
from jury import *
import pull
def cancel_waiting():
 reg()
 assert read('squeue -p gpu -u <CLUSTER_USER> -j 116549 -h -o "%i %j %T"').strip()=='116549 w2-jrm PENDING'
 read('scancel --state=PENDING --name=w2-jrm --user=<CLUSTER_USER> 116549')
 for i in range(12):
  st,rows=poll('116549')
  if len(rows)==1 and rows[0][1].startswith("CANCELLED"):break
  time.sleep(1)
 assert len(rows)==1 and rows[0][3]=='0' and rows[0][1].startswith("CANCELLED") and 'gres/gpu'not in st and '.batch' not in st
 q=W/'custody/waiting';q.mkdir()
 (q/'accounting.psv').write_text(st)
 for path in [W/'logs/jrm.job',W/'results/jrm',W/'custody/jrm.tar']:path.rename(q/path.name)
 print(st)
def stage(name):
 reg()
 subprocess.run(['shasum','-a','256','-c','protocol/mig.sha256'],check=True,stdout=subprocess.DEVNULL)
 assert name in ['jrm','jllama']
 assert not read('squeue -h -p debug -u <CLUSTER_USER> -o "%i"').strip()
 assert len(read('squeue -h -u <CLUSTER_USER> -o "%i"').splitlines())<3
 if name=='jrm':
  assert 'CANCELLED'in (W/'custody/waiting/accounting.psv').read_text()
 roles,sec,prior=JOBS[name]
 p=W/'results'/name;p.mkdir()
 for k in ['job.sh','driver.py','formal/run.py','llm/run.py','llm/exact.py','rm/run.py','modelrun.py']:
  (p/k).parent.mkdir(parents=True,exist_ok=True)
  t=(W/'judge'/k).read_text()
  if k=='job.sh':t=t.replace('20261217/j(rm|prm|native|lrec|old|mistral|llama)','20261217/debug/j(rm|llama)')
  if k=='driver.py':t=t.replace("'MIG' not in gpu.name and gpu.total_memory >= 75","gpu.total_memory >= 36")
  (p/k).write_text(t)
  if k.endswith('.py'):compile(t,k,'exec')
 shutil.copyfile(B/'experiment/env.sh',p/'env.sh')
 f=A/'custody/truth_public.json'
 assert digest(f)=='98ab3aac61a732b51f8e45bb20827d217e627b774fac6fb859105c05800bcab0'
 shutil.copyfile(f,p/'inputs.json')
 paths=get(W/'inventory/locations.json')
 store(p/'stage.json',dict(stage=name,models={k:paths[k] for k in roles},prior=prior,wall_s=sec,items_sha256=digest(f)))
 subprocess.run(['bash','-n',str(p/'job.sh')],check=True)
 seal(p);a=pack(p)
 command=f'set -eu;umask 077;cd {SERVER};mkdir -p debug;cd debug;test ! -e {name};tar -xf -;cd {name};sha256sum --quiet -c stage.sha256;test $(squeue -h -u <CLUSTER_USER> |wc -l) -lt 3;sbatch --parsable -p debug --qos=debug_queue --gres=gpu:1 --no-requeue -N1 -n1 -c6 --mem=72000M --export=NONE --time=00:{sec//60:02}:00 -o gate-%j.out -e gate-%j.err -J w2-{name} job.sh'
 with a.open('rb')as src:j=subprocess.check_output(SSH+[command],stdin=src).decode().strip().split(';')[0]
 assert j.isdecimal()
 with (W/'logs'/(name+'.job')).open('x')as f:print(j,file=f)
 with (W/'logs'/(name+'.mig')).open('x')as f:print(j,file=f)
 print(name,j,digest(p/'stage.sha256'),flush=True)
if __name__=='__main__':
 if sys.argv[1]=='pull':
  assert (W/'logs'/(sys.argv[2]+'.mig')).exists()
  pull.SERVER=SERVER+'/debug'
  sys.exit(pull.pull(sys.argv[2],expected='debug'))
 if sys.argv[1]=='cancel':cancel_waiting()
 else:stage(sys.argv[1])
