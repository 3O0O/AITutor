from pull import *
from datetime import datetime
W=ROOT;os.chdir(W)
S=W/'inputs/source'
def data(p):return json.loads(Path(p).read_bytes())
def dump(p,d):
 with Path(p).open('x')as f:json.dump(d,f,sort_keys=True,ensure_ascii=False,allow_nan=False)
def lock(p,cwd=W):subprocess.run(['shasum','-a','256','-c',str(p)],cwd=cwd,check=True,stdout=subprocess.DEVNULL)
def reg():
 assert digest('reg.sha256')=='95cc0fba6df5444d554312ca4b2eb3b7c306fa85a1b627f65d80158cf1864103'
 lock('reg.sha256')
 assert digest(S/'source.sha256')=='52c2f0f999b0f45cbe87fe237217e4209b88c66ea9de440ae1e66dc2884e4463'
 lock('source.sha256',S)
def reserved():
 c=0
 for f in (W/'logs').glob('*.job'):
  j=f.read_text().strip();p=W/'raw'/f.stem
  if (p/'accounting.psv').exists():
   v=next(q.split('|')for q in (p/'accounting.psv').read_text().splitlines()if q.startswith(j+'|'))
   c+=int(v[3])
  else:c+=data(p/'stage.json')['wall_s']+60
 return c
def checkalloc():
 return len(read('squeue -h -u <CLUSTER_USER> -p gpu -o "%i"').strip().splitlines())
def begin(n,bs,seconds,extra={}):
 reg()
 assert re.fullmatch('[tje][0-9]+',n)
 if n!='t0':assert data('logs/teach_probe.json')['pass']
 if n.startswith('e'):
  lock('protocol/predictions.sha256')
  assert data('protocol/receipt.json')['pairs']==576
 prior=reserved()
 assert 0<seconds<=2940 and not seconds%60 and prior+seconds+60<=10800,(prior,seconds)
 assert checkalloc()<3
 for b in bs:assert re.fullmatch('b[0-2][0-9]',b)and int(b[1:])<24
 p=W/'raw'/n;p.mkdir()
 src=W/'src'/('judge'if n.startswith('j')else'core')
 for q in sorted(src.iterdir()):
  if n.startswith('e')and q.name=='teacher_prompt.txt':continue
  if n.startswith('t')and q.name=='student_final_transfer_prompt.txt':continue
  shutil.copyfile(q,p/q.name)
  if q.suffix=='.py':compile(q.read_bytes(),q.name,'exec')
 subprocess.run(['bash','-n',str(p/'job.sh')],check=True)
 dump(p/'stage.json',dict(stage=n,blocks=bs,wall_s=seconds,spent_or_reserved=prior,reg=digest('reg.sha256'),**extra))
 return p
def launch(p):
 n=p.name;cfg=data(p/'stage.json');seconds=cfg['wall_s']
 assert reserved()==cfg['spent_or_reserved']
 files=sorted(f for f in p.rglob('*')if f.is_file())
 assert not any(f.is_symlink() for f in files)
 for f in files:
  if not n.startswith('e'):assert 'beta'not in f.name
  assert 'alpha'not in f.name
 (p/'stage.sha256').write_text(''.join(digest(f)+'  '+str(f.relative_to(p))+'\n' for f in files))
 a=W/'custody'/(n+'.tar')
 with tarfile.open(a,'x',format=tarfile.USTAR_FORMAT)as tar:tar.add(p,arcname=n)
 files=[a,p/'stage.sha256',W/'reg.sha256']+sorted((W/'ops').glob('*.py'))
 (W/'protocol'/(n+'.sha256')).write_text(''.join(digest(f)+'  '+str(f.relative_to(W))+'\n'for f in files))
 mem=120000 if n.startswith('j')else 60000
 cmd=f'set -eu;umask 077;cd {SERVER};test ! -e {n};tar -xf -;cd {n};sha256sum --quiet -c stage.sha256;test $(squeue -u <CLUSTER_USER> -p gpu -h|wc -l) -lt 3;sbatch --parsable -N1 -n1 -c6 -p gpu --qos=gpu_queue --gres=gpu:1 --mem={mem}M --no-requeue --export=NONE --time=00:{seconds//60:02}:00 -o gate-%j.out -e gate-%j.err -J c192-{n} job.sh'
 with a.open('rb')as f:j=subprocess.check_output(SSH+[cmd],stdin=f).decode().strip().split(';')[0]
 assert j.isdecimal()
 with (W/'logs'/(n+'.job')).open('x')as f:print(j,file=f)
 print(datetime.now(),n,j,seconds,reserved(),flush=True)
def teach(i):
 ids=[[0],list(range(1,9)),list(range(9,17)),list(range(17,24))][i]
 bs=['b%02d'%b for b in ids]
 p=begin('t'+str(i),bs,[420,900,900,840][i])
 for b in bs:
  d=p/'in'/b;d.mkdir(parents=True)
  for f in ('source.json','demo.json'):shutil.copyfile(S/b/f,d/f)
 launch(p)
if __name__=='__main__':teach(int(sys.argv[1]))
