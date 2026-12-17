"""Prepare and submit one separately frozen 24-item interface panel. Never has access to labels."""
from pull import *
import hashlib,shlex,datetime,fcntl,tarfile
P=ROOT.parent/'route1_preflight'
R=ROOT/'results'
MBASE='<CLUSTER_DATA_ROOT>/projects/acl-route1-models'
def val(role):
 d=json.load(open(ROOT/'inventory'/(role+'.json')))
 src={x['rfilename']:x for x in d['files']}
 a=json.loads(read('cat '+MBASE+'/'+role+'.verified.json'))
 dst=ROOT/'inventory'/(role+'.verified.json')
 if dst.exists():assert a==json.loads(dst.read_text())
 else:dst.write_text(json.dumps(a,indent=1))
 assert len(a)==len({k for k,t,n in a})
 assert set(k for k,t,n in a)=={k for k in src if k not in ['.gitattributes','LICENSE','README.md','configuration.json','params.json','consolidated.safetensors','tekken.json','SYSTEM_PROMPT.txt']}
 for k,t,n in a:
  assert n==src[k]['size']
  if src[k].get('lfs'):assert src[k]['lfs']['sha256']==t
 return sum(n for k,t,n in a if k.endswith('.safetensors'))
def account():
 spent=0
 for f in sorted((ROOT/'logs').glob('j*.job')):
  j=f.read_text().strip().split(';')[0]
  assert j.isdigit()
  _,r=poll(j)
  assert len(r)>=1
  if r[0][1].startswith('CANCELLED')and r[0][3]=='0' and not r[0][4]:continue
  if r[0][1] in ('PENDING','RUNNING','CONFIGURING','COMPLETING'):
   spent+=json.loads((R/f.stem/'stage.json').read_bytes())['wall_s']
  else:
   assert len(r)==2 and 'gres/gpu=1'in r[0][-1].split(',')
   spent+=int(r[0][3])
 return spent
def main(stage,roles,partition,minutes):
 os.chdir(ROOT)
 assert re.fullmatch(r'j[a-z0-9]+',stage) and partition in ('gpu','debug')
 assert 0<minutes<=15
 assert roles in ('qwen','mistral','prm','llama','native,lrec','prm,native,lrec','native','lrec')
 dest=R/stage;assert not dest.exists()
 subprocess.run(['shasum','-a','256','-c','protocol/judge.sha256'],stdout=subprocess.DEVNULL,check=True)
 models=json.loads((ROOT/'inventory/locations.json').read_bytes())
 cache=read('cat '+MBASE+'/shared.check')
 (ROOT/'logs'/(stage+'.cache')).write_text(cache)
 for role in roles.split(','):
  if role in ('prm','mistral'):print('upstream',role,val(role))
  else:
   req=[z.split('  ')[1]for z in (ROOT/'inventory/shared.sha256').read_text().splitlines()if models[role]+'/'in z]
   assert req and all(x+': OK'in cache.splitlines()for x in req)
 assert len(read('squeue -h -p gpu -u <CLUSTER_USER> -o "%i"').splitlines())<3
 if partition=='debug':assert not read('squeue -h -p debug -u <CLUSTER_USER> -o "%i"').strip()
 prev=account()
 assert prev+minutes*60<=900,(prev,minutes)
 print('judge reserved+elapsed',prev,'maximum addition',minutes*60)
 dest.mkdir()
 cfg=dict(models={v:models[v]for v in roles.split(',')},stage=stage,wall_s=60*minutes,prior=prev,partition=partition,source=digest(ROOT/'protocol/judge.sha256'))
 (dest/'stage.json').write_text(json.dumps(cfg,indent=1))
 for fn in ('modelrun.py','job.sh','llm/run.py','llm/exact.py','rm/run.py'):
  (dest/fn).parent.mkdir(exist_ok=True)
  shutil.copyfile(ROOT/'judge'/fn,dest/fn)
 shutil.copyfile(P/'experiment/env.sh',dest/'env.sh')
 (dest/'items').mkdir()
 for f in sorted((P/'interfaces/items').glob('*.json')):shutil.copyfile(f,dest/'items'/f.name)
 assert len(list((dest/'items').iterdir()))==24
 (dest/'stage.sha256').write_text(''.join(digest(p)+'  '+str(p.relative_to(dest))+'\n'for p in sorted(dest.rglob('*'))if p.is_file()))
 tar=ROOT/'custody'/(stage+'.tar')
 with tarfile.open(tar,'x',format=tarfile.USTAR_FORMAT)as arch:arch.add(dest,arcname=stage)
 mem='120000M'if roles in ('qwen','mistral')else '72000M'
 now=datetime.datetime.now()
 assert now.hour in (2,3) and (now.hour==2 or now.minute+minutes<30)
 cmd=f'set -e;umask 077;cd {SERVER};test ! -e {stage};tar -xf -;cd {stage};sha256sum --quiet -c stage.sha256;sbatch --parsable --no-requeue -N1 -n1 -c6 -p {partition} --qos={partition}_normal --gres=gpu:1 --mem={mem} --export=NONE --time=00:{minutes:02}:00 -o gate-%j.out -e gate-%j.err -J route1-{stage} job.sh'
 with tar.open('rb')as source:
  result=subprocess.run(SSH+[cmd],stdin=source,capture_output=True)
 if result.returncode:
  print(result.stderr.decode()[:256]);raise RuntimeError('no submission confirmed')
 job=result.stdout.decode().strip()
 assert job.split(';')[0].isdigit()
 with (ROOT/'logs'/(stage+'.job')).open('x') as out:print(job,file=out)
 print('submitted',job,stage,digest(dest/'stage.sha256'))
if __name__=='__main__':
 with open(ROOT/'logs/judge.lock','a')as l:
  fcntl.flock(l,fcntl.LOCK_EX)
  main(sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]))
