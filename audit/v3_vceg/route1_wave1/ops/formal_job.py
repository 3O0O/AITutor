"""Submit exactly one previously qualified model on the public 128-family audit.
Requires precommitted runner and input hashes, never includes outcome keys in any job."""
from pull import *
from judge_job import account,val
import fcntl,datetime
import qualify
P=ROOT.parent/'route1_preflight'
def main(role,minutes):
 os.chdir(ROOT)
 assert role in ('qwen','mistral','llama')
 assert 1<=minutes<=20
 name='f'+role
 folder=ROOT/'results'/name;assert not folder.exists()
 for fn in ['truth','formal_inputs','judge','collector','eligibility']:
  subprocess.run(['shasum','-a','256','-c','protocol/'+fn+'.sha256'],stdout=subprocess.DEVNULL,check=True)
 locked=json.load(open('results/qualification.json'));assert qualify.run()==locked
 assert all(row['status']!='missing'for row in locked['jobs'])
 arms=[k for k in qualify.c.ARMS[role] if locked['systems'][k]['eligible'] is True]
 assert arms
 assert len(read('squeue -h -p gpu -u <CLUSTER_USER> -o "%i"').splitlines())<3
 balance=account()
 assert balance<=900
 for f,t in [('teach',610),('probe',241)]:
  _,r=poll((Path('logs')/(f+'.job')).read_text().strip())
  assert int(r[0][3])==t
 used=0
 for f in Path('logs').glob('f*.job'):
  n=f.read_text().strip();assert n.isdigit()
  _,r=poll(n);assert r
  used+=json.load(open('results/'+f.stem+'/stage.json'))['wall_s'] if r[0][1]in('PENDING','RUNNING','CONFIGURING','COMPLETING')else int(r[0][3])
 sec=60*minutes;prior=851+balance+used
 assert used+sec<=2520 and prior+sec<=4320
 assert time.time()+sec+100<datetime.datetime(2026,12,17,3,31,tzinfo=datetime.timezone(datetime.timedelta(hours=8))).timestamp()
 if role=='mistral':val('mistral')
 models=json.load(open('inventory/locations.json'))
 source=ROOT/'custody'/'truth_public.json'
 stage=dict(stage=name,role=role,model=models[role],items_sha256=digest(source),qualified=arms,wall_s=sec,prior=prior)
 folder.mkdir()
 (folder/'stage.json').write_text(json.dumps(stage,indent=1))
 for f in ['llm/run.py','llm/exact.py','rm/run.py','modelrun.py','formal/driver.py','formal/run.py']:
  (folder/f).parent.mkdir(exist_ok=True);shutil.copyfile(ROOT/'judge'/f,folder/f)
 for a,b in [(ROOT/'judge/formal/job.sh','job.sh'),(P/'experiment/env.sh','env.sh'),(source,'inputs.json')]:
  shutil.copyfile(a,folder/b)
 (folder/'stage.sha256').write_text(''.join(digest(f)+'  '+str(f.relative_to(folder))+'\n'for f in sorted(folder.rglob('*'))if f.is_file()))
 b=ROOT/'custody'/(name+'.tar')
 with tarfile.open(b,'x',format=tarfile.USTAR_FORMAT)as tar:tar.add(folder,arcname=name)
 cmd=f'set -e;umask 077;cd {SERVER};test ! -e {name};tar -xf -;cd {name};sha256sum --quiet -c stage.sha256;sbatch --parsable --no-requeue -N1 -n1 -c6 -p gpu --qos=gpu_queue --gres=gpu:1 --mem=120000M --export=NONE --time=00:{minutes:02}:00 -o gate-%j.out -e gate-%j.err -J route1-{name} job.sh'
 with b.open('rb')as stream:
  result=subprocess.run(SSH+[cmd],stdin=stream,capture_output=True)
 if result.returncode:
  print(result.stderr.decode()[:190]);raise RuntimeError('not submitted')
 job=result.stdout.decode().strip().split(';')[0];assert job.isdigit()
 with open('logs/'+name+'.job','x')as log:print(job,file=log)
 print('formal submitted',name,arms,job,sec,prior)
if __name__=='__main__':
 with open(ROOT/'logs/formal.lock','a')as o:
  fcntl.flock(o,fcntl.LOCK_EX)
  main(sys.argv[1],int(sys.argv[2]))
