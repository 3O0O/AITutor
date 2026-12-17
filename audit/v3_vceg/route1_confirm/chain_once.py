"""One local custodian. No stage-I submissions. Never unblinds or computes a score."""
import os,subprocess,sys,fcntl
from pathlib import Path
sys.dont_write_bytecode=True
os.umask(0o077)
base=Path(__file__).resolve().parent
os.chdir(base)
sys.path.insert(0,str(base/'ops'))
from seal import *
from datetime import datetime
N={'t0':'116818','t1':'116834','t2':'116835','t3':'116836','j1':'116882','j2':'116888','j0':'116907'}
def note(*args):
 print(datetime.now().astimezone().isoformat(timespec='seconds'),*args,flush=True)
def guard():
 assert sys.flags.optimize==0 and base==W
 lock('protocol/chain_once.sha256')
 reg()
 lock('protocol/analysis.sha256');lock('protocol/reader_receipt.sha256');lock('protocol/batch_note.sha256')
 assert {f.stem:f.read_text().strip() for f in (W/'logs').glob('*.job')}==N
 assert not any((W/f).exists() for f in ('protocol/receipt.json','protocol/predictions.sha256','protocol/release_beta.json','inputs/beta','raw/e0','logs/phase2.txt'))
 for n in N:lock('protocol/'+n+'.sha256')
def active():
 q=subprocess.run(['ps','-p','59801','-o','command='],capture_output=True,text=True)
 assert q.returncode in (0,1)
 if not q.stdout.strip():return False
 assert 'ops/phase1.py' in q.stdout
 return True
def process():
 f=Path('logs/chain_once.pid')
 with f.open('x')as lockfile:print(os.getpid(),file=lockfile)
 guard();note('WAIT for original phase1 controller 59801. No job submission here.')
 while active():time.sleep(8)
 note('Original listener exited. Reconciling seven fixed job IDs only.')
 guard()
 # If the finite listener reached its own polling limit, only retrieve its
 # seven existing submissions. Never replace missing, failed or late work.
 prior=None
 while True:
  acct=read('sacct -nP -j'+','.join(N.values())+' -o JobIDRaw,State,ExitCode,ElapsedRaw')
  st={r[0]:r[1:3] for r in (line.split('|') for line in acct.splitlines())}
  now=tuple((j,st.get(j),st.get(j+'.batch')) for j in N.values())
  if now!=prior:note('sacct',now);prior=now
  wait=False
  for n,j in N.items():
   pair=[st.get(j),st.get(j+'.batch')]
   if any(r is not None and r[0] not in ('PENDING','RUNNING','COMPLETING','COMPLETED','CONFIGURING')for r in pair):
    raise RuntimeError(('REVIEW ACCOUNTING',n,j,pair))
   if any(r is None or r[0]!='COMPLETED'for r in pair):wait=True;continue
   assert pair==[['COMPLETED','0:0']]*2
   if not (W/'raw'/n/'results.sha256').exists():
    assert n in ('j0','j2') and pull(n)==0
  if not wait:break
  time.sleep(30)
 guard()
 assert checkalloc()==0
 assert sum(secure(n)[1]for n in N)==reserved() and reserved()+480+60<=10800
 assert sum(vote_check(i)for i in range(3))==1152
 assert [audit(i)for i in (1,2)]==[24,24]
 note('SEVEN dual completions. Full vote and review coverage. Closing pre-release commitments.')
 for op in ('close','verify'):
  subprocess.run([sys.executable,'-B','ops/seal.py',op],check=True)
 verify();lock('protocol/reader_receipt.sha256');lock('protocol/analysis.sha256')
 assert not (W/'inputs/beta').exists() and not any(Path('logs').glob('e*.job'))
 note('SEALED',digest('protocol/predictions.sha256'),'entering exam.py run once. PID remains unchanged. No scoring.')
 os.execv(sys.executable,[sys.executable,'-Bu','ops/exam.py','run'])
if __name__=='__main__':
 process()
