"""Fetch strictly named outputs only. Verify accounting, avoid any score printout."""
from pathlib import Path
import subprocess,json,sys,os,tarfile,hashlib,shlex,re,shutil,time
ROOT=Path(__file__).resolve().parents[1]
SERVER='<CLUSTER_DATA_ROOT>/projects/acl-route1-confirm192-20261217'
SSH=['ssh','-S',os.path.expanduser('~/.ssh/<SSH_SOCKET>'),'-o','BatchMode=yes','-o','ControlMaster=no','-o','ForwardAgent=no','-o','StrictHostKeyChecking=yes','-o','ProxyCommand=false','-o','UpdateHostKeys=no','<CLUSTER_USER>@<CLUSTER_HOST>']
def read(c):
 return subprocess.check_output(SSH+[c]).decode()
def digest(p):
 h=hashlib.sha256()
 with Path(p).open('rb')as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()
def poll(j):
 s=read(f'sacct -j{j} -nP -o JobIDRaw,State,ExitCode,ElapsedRaw,AllocTRES')
 r=[l.split('|')for l in s.strip().splitlines() if l.split('|')[0]in [j,j+'.batch']]
 return s,r
def pull(stage,expected='gpu'):
 assert re.fullmatch('[a-z0-9_-]+',stage)
 j=(ROOT/'logs'/(stage+'.job')).read_text().strip().split(';')[0];assert j.isdecimal()
 home=ROOT/'raw'/stage
 acct,rs=poll(j)
 print(*rs,sep='\n',flush=True)
 if len(rs)!=2 or any(x[1] in ('PENDING','RUNNING','COMPLETING') for x in rs):return 2
 (home/'accounting.psv').write_text(acct)
 summary=read(f'sacct -j{j} -nP -o JobIDRaw,State,ExitCode,Partition,ElapsedRaw,Start,End,NodeList,AllocTRES,MaxRSS')
 (ROOT/'logs'/(j+'.psv')).write_text(summary)
 ok=all(r[1:3]==['COMPLETED','0:0']for r in rs)
 target=SERVER+'/'+stage
 # Pack only allowlisted paths known in advance; never fetch runtime caches.
 files=['gate-'+j+'.out','gate-'+j+'.err']
 if ok:
  files+=['outputs','results.sha256','run_record.json']
  if stage=='e0':files+=['probe_metrics.json']
 tar=ROOT/'custody'/(stage+'_'+j+'.tgz')
 if not tar.exists():
  part=tar.with_suffix('.partial')
  with part.open('wb')as out:
   subprocess.run(SSH+[f'cd {target} && tar -czf - '+shlex.join(files)],stdout=out,check=True)
  part.replace(tar)
 with tarfile.open(tar,'r:gz')as a:
  for m in a:
   p=Path(m.name)
   assert p.parts[0]in files and not p.is_absolute() and '..'not in p.parts
   y=home/p
   if m.isdir():y.mkdir(exist_ok=True);continue
   assert m.isfile()and (not y.exists() or digest(y)==hashlib.sha256(a.extractfile(m).read()).hexdigest())
   if not y.exists():
    with y.open('xb')as f:shutil.copyfileobj(a.extractfile(m),f)
 if not ok:return 3
 assert all('gres/gpu=1'in r[4].split(',')for r in rs[:1])
 assert rs[0][0]==j and rs[1][0]==j+'.batch'
 for row in (home/'results.sha256').read_text().splitlines():
  h,n=row.split('  ',1)
  assert n.split('/')[0]in ['outputs','run_record.json','probe_metrics.json']and '..'not in n
  assert digest(home/n)==h,n
 t=json.loads((home/'run_record.json').read_text());assert t['job']==j and t['stage']==stage and t['bundle']==digest(home/'stage.sha256')
 print('sealed',stage,j,rs[0][3],digest(home/'results.sha256'),flush=True)
 return 0
if __name__=='__main__':sys.exit(pull(sys.argv[1]))
