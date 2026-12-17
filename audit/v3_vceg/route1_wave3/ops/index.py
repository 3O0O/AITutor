"""Local only. Run once after the report, rendering checks and all analysis are final."""
from pathlib import Path
import os,hashlib,re
root=Path(__file__).resolve().parents[1]
target=root/'SHA256SUMS'
report=root.parent/'MORNING_CCFA_PROGRESS_REPORT.md'
assert report.is_file() and not any(root.glob('.verify-*'))
for path in re.findall(r'\]\(([^)]+)\)', report.read_text()):
 assert report.parent/path==target or (report.parent/path).is_file(),path
files=sorted([x for x in root.rglob('*')if x.is_file()and x!=target]+[report])
assert not any(p.is_symlink()or p.name.endswith(('.partial','.pyc')) for p in files)
with target.open('x')as f:
 for p in files:
  print(hashlib.sha256(p.read_bytes()).hexdigest(),os.path.relpath(p,root),sep='  ',file=f)
print(len(files),'artifacts')
