"""Offline from archived evidence. Never authorize, schedule or invoke a model."""
import sys,tempfile,os,shutil,subprocess,hashlib
from pathlib import Path
from unblind import W,S,lock,data,digest,dump,analyze,joined,ledger
from independent import check
from tables import tables
def execute(file,cwd):
 p=subprocess.run([sys.executable,'-B',file],cwd=cwd,capture_output=True,text=True)
 if p.returncode:raise RuntimeError(p.stderr[-800:])
 print(p.stdout.strip())
def match(a,b):assert digest(a)==digest(b),(a,b)
def run():
 if not __debug__:raise RuntimeError('assertion checks required')
 lock('protocol/ready.sha256')
 assert ledger()==data(W/'logs/ledger.json')
 for n in ['reg.sha256','protocol/predictions.sha256','protocol/analysis.sha256']:lock(n)
 for n in ['t0','t1','t2','t3','j0','j1','j2','e0','e1','e2','e3']:lock('protocol/'+n+'.sha256')
 orig=W/'results'
 with tempfile.TemporaryDirectory(prefix='rebuild-',dir=W/'fixtures')as tmp:
  root=Path(tmp);r=root/'results';r.mkdir()
  execute('tests192.py',W/'stats')
  key=data(orig/'beta_truth.json')
  assert sorted(key)==sorted(data(S/'design.json'))
  dump(r/'beta_truth.json',key);dump(r/'ledger.json',ledger())
  rows=joined(key,r)
  dump(r/'decision.json',analyze(rows));check(r)
  with (r/'tables.json').open('x')as f:
   import json
   json.dump(tables(r),f,ensure_ascii=False,indent=1,sort_keys=True)
  for f in r.iterdir():match(f,orig/f.name)
  assert set(t.name for t in r.iterdir())==set(t.name for t in orig.iterdir())
  print('Matched every numerical result, report table, prediction link and main/batch receipt.')
  if '--no-plots' not in sys.argv:
   v=root/'figures';v.mkdir()
   for s in ('paperplot.py','fig5.py','verify5.py'):shutil.copyfile(W/'figures'/s,v/s)
   execute('fig5.py',v);execute('verify5.py',v)
   for file in v.rglob('*'):
    if file.is_file():match(file,W/'figures'/file.relative_to(v))
   print('Plot, geometry and QA readback match.')
if __name__=='__main__':run()
