"""Optional print version. Preserve the registered Figure 5, no inference or new analysis.
Raise the caps and use smaller symbols in b's four transfer rows. Keep every position, interval and label.
"""
from pathlib import Path
import sys,subprocess,tempfile,shutil
W=Path(__file__).resolve().parent
origin=W/'figures'
dest=W/'print_view'
stem='fig5_confirm_192'
def run(root):
 p=root/'figures';p.mkdir(parents=True)
 (root/'results').mkdir()
 shutil.copyfile(W/'results/decision.json',root/'results/decision.json')
 for f in ['fig5.py','paperplot.py','verify5.py']:
  code=(origin/f).read_text()
  if f=='paperplot.py':
   old="for v in (low,high): self.line(a(v),y-2.25,a(v),y+2.25,color=color,width=1)"
   assert code.count(old)==1
   code=code.replace(old,"""small = key.startswith('b_all_closed_')
            cap = 4.2 if small else 2.25
            if small: r = 1.65
            for v in (low,high): self.line(a(v),y-cap,a(v),y+cap,color=color,width=.72 if small else 1)""")
  if f=='fig5.py':
   old='Decisions use unrounded estimates.'
   assert code.count(old)==1
   code=code.replace(old,'Narrow requires a positive lower bound on the math gain and a transfer upper bound below +3 pp, both relative to A > C > B. Decisions use unrounded estimates. In b, the four transfer rows use smaller circles and taller end caps to keep the shortest intervals visible. Marker size carries no statistical weight.')
  (p/f).write_text(code)
 for f in ['fig5.py','verify5.py']:subprocess.run([sys.executable,'-B',f],cwd=p,check=True)
 for f in ('runs.csv','labels.csv','artist-marks.csv'):
  name=Path('qa')/stem/f
  assert (origin/name).read_bytes()==(p/name).read_bytes()
 if '--save' in sys.argv:shutil.copytree(root,dest)
 else:
  for t in root.rglob('*'):
   if t.is_file():assert (dest/t.relative_to(root)).read_bytes()==t.read_bytes()
 print('Print copy, identical values, endpoints, labels and axis coordinates.')
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=W/'fixtures')as d:run(Path(d))

