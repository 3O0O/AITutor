"""Exercise a stand-alone, readable-only relocation. Only temporary, allowlisted copies."""
import tempfile,os,sys,pathlib,subprocess,json,shutil
from pathlib import Path
p=Path(__file__).resolve().parent
m=json.loads((p/'logs/archive.json').read_text())
files=['SHA256SUMS']+[row.split('  ',1)[1] for row in (p/'SHA256SUMS').read_text().splitlines()]
with tempfile.TemporaryDirectory(dir=p,prefix='portability-') as td:
 root=Path(td)
 for q in files:
  if q=='../MERGED_ROUTE1_MASTER_PLAN.md':continue
  t=Path(q)
  assert not t.is_absolute() and '..' not in t.parts and t.suffix not in ('.zip','.bundle','.parquet')
  if t.parts[0]=='gain_validation_v4':assert str(t.relative_to(t.parts[0])) in m['regular']
  assert (p/t).resolve()==p/t
  (root/t).parent.mkdir(exist_ok=True,parents=True)
  shutil.copyfile(p/t,root/t)
 subprocess.run(['/bin/bash','reproduce.sh','--standalone'],cwd=root,check=True,env=dict(PYTHON=sys.executable,TMPDIR=td,HOME=td,PATH=os.defpath,LANG='en_US.UTF-8'))
print('Standalone allowlist relocation OK. No parent plan, sealed containers, old experiment roots or source runtime required.')
