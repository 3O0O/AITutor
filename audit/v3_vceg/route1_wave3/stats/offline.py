"""Read only allowlisted siblings, generate temporary siblings under W. Never submit a job."""
import subprocess,tempfile,shutil
from common import *
assert __debug__
assert not sys.flags.optimize
os. environ['PYTHONDONTWRITEBYTECODE']='1'
def execute(args,wd,verbose=False):
 r=subprocess.run(args,cwd=wd,capture_output=True,text=True)
 if r.returncode:
  print(r.stderr[-1600:]);raise SystemExit('failed '+str(args[1:]))
 if verbose:print(r.stdout.strip())
def copy(p,q):
 assert not p.is_symlink() and p.is_file()
 q.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(p,q)
def duplicate_manifest(path,base,other):
 check(path,base)
 for x in path.read_text().splitlines():
  _,f=x.split('  ',1)
  assert (base/f).resolve().is_relative_to(W.parent)
  dest=(other/f).resolve()
  assert dest.is_relative_to(scratch)
  if not dest.exists():copy(base/f,dest)
def compare(p,q):
 assert sha(p)==sha(q),p
def verified():
 check(W/'logs/reg.sha256')
 for m in (W/'protocol').glob('*.sha256'):check(m)
 check(W/'figures/sources123.sha256',W/'figures')
 assert not get(V/'results/discovery_status.json')['authorization_for_confirmation']
 for f in (W/'figures/qa').glob('fig*/manifest.json'):
  for rel,h in get(f)['sha256'].items():assert sha(f.parent/rel)==h,(f,rel)
 assert len(list((W/'figures/qa').glob('fig*/manifest.json')))==4
def plotreplay(t,p):
 import os
 py=os. environ.get('PLOT_PYTHON','<HOME>/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3')
 u=t/'figures'
 for name in ['build123.sh','fig123.py','paperplot.py','verify123.py','fig4.py','sources123.sha256','verify4.py']:copy(W/'figures'/name,u/name)
 duplicate_manifest(u/'sources123.sha256',W/'figures',u)
 for s in ['fig123.py','fig4.py','verify123.py','verify4.py']:execute([py,'-B',s],u,True)
 for f in u.rglob('*'):
  if f.is_file():compare(f,W/'figures'/f.relative_to(u))
 print('Identical figures, PDFs, PNGs, QA variants, markers and captions.')
def replay(t):
 for f in ('ops/freeze.py','WAVE3_PREREG.md'):copy(W/f,t/f)
 for f in ['inputs','protocol','blind/r1','blind/r2','results']:(t/f).mkdir(exist_ok=True,parents=True)
 for f in ['upstream','analysis_inputs']:duplicate_manifest(W/'protocol'/(f+'.sha256'),W,t)
 execute([sys.executable,'-B','ops/freeze.py'],t)
 for f in t.rglob('*'):
  if f.is_file():compare(f,W/f.relative_to(t))
 print('Identical anonymous packets, keys and frozen judge inputs.')
 def calc(name,*args):execute([sys.executable,'-B','stats/'+name+'.py',*map(str,args)],W)
 p=t/'results'
 calc('blindcheck',t/'blind_check.json');compare(t/'blind_check.json',W/'logs/blind_closed.json')
 calc('bridge_test')
 calc('a1',p/'a1.json');calc('firstlast',p);calc('a2',p);calc('selection',p/'selection.json')
 calc('make_join',p);calc('handoff',p/'B_join.json',p/'handoff.json')
 calc('bridge',p,p/'bridge.json',p/'bridge.md');calc('negative',p)
 calc('ledger',p/'ledger.json');calc('brief',p);calc('planning',p);calc('order',p);calc('matched',p)
 for f in p.iterdir():compare(f,W/'results'/f.name)
 assert {x.name for x in p.iterdir()}=={x.name for x in (W/'results').iterdir()}
 print('Verified all '+str(len(list(p.iterdir())))+' result files against raw records and accounting.')
 from render import build
 assert build(p)==(W.parent/'MORNING_CCFA_PROGRESS_REPORT.md').read_text()
 if '--no-plots' not in sys.argv:plotreplay(t,p)
if __name__=='__main__':
 verified()
 with tempfile.TemporaryDirectory(dir=W,prefix='.verify-')as d:
  scratch=Path(d)
  replay(scratch/'route1_wave3')
