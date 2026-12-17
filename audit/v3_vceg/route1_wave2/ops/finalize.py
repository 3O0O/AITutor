"""Freeze the local report and Wave 2 folder only, excluding this list itself."""
from pathlib import Path
import hashlib,re,os
W=Path(__file__).resolve().parents[1];os.chdir(W)
p=Path('../ROUTE1_WAVE2_REPORT.md');s=Path('SHA256SUMS')
paths=sorted([t for t in Path('.').rglob('*') if t.is_file()and t!=s]+[p])
assert not any(t.is_symlink()or'.replay-'in str(t)or'.partial'in str(t)or'__pycache__'in str(t)for t in paths)
def sha(f):
 h=hashlib.sha256()
 with f.open('rb') as fp:
  for chunk in iter(lambda:fp.read(4194304),b''):h.update(chunk)
 return h.hexdigest()
s.write_text(''.join(sha(t)+'  '+str(t)+'\n'for t in paths))
for doc in [p,Path('README.md'),Path('stats/scored/REPORT.md')]:
 for loc in re.findall(r'\]\(([^)]+)\)',doc.read_text()):
  assert loc.startswith(('route1_wave','../route1_wave1','../../','../ROUTE1_WAVE2','logs/','results/','protocol/','stats/','WAVE2_AMENDMENT','discovery.json')),loc
  assert (doc.parent/loc).exists(),loc
print(len(paths),sha(s))
