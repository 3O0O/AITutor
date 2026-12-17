"""Purely synthetic smoke test in self-cleaning fixture directory. No scientific output."""
from pathlib import Path
import sys,tempfile,shutil,json,subprocess
from tests192 import fixture
from decision192 import analyze
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(dir=root/'fixtures',prefix='synthetic-')as d:
 p=Path(d);(p/'results').mkdir();(p/'figures').mkdir()
 for f in ('fig5.py','paperplot.py','verify5.py'):shutil.copyfile(root/'figures'/f,p/'figures'/f)
 (p/'results/decision.json').write_text(json.dumps(analyze(fixture())))
 for f in ('fig5.py','verify5.py'):
  q=subprocess.run([sys.executable,'-B',f],cwd=p/'figures',capture_output=True,text=True)
  if q.returncode:raise ValueError(q.stderr[-480:])
 print('Synthetic layout and axes checks passed in disposable scratch.')
