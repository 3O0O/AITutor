"""Final local digest inventory, no hidden inputs in scope."""
from pathlib import Path
import hashlib
w=Path(__file__).resolve().parents[1]
h=w/'SHA256SUMS'
def entries():
 for f in sorted(w.rglob('*')):
  assert not f.is_symlink()
  if f==h or not f.is_file():continue
  assert '__pycache__'not in f.parts and f.name!='.DS_Store'
  yield f,f.relative_to(w).as_posix()
 yield w.parent/'ROUTE1_WAVE1_REPORT.md','../ROUTE1_WAVE1_REPORT.md'
data=''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+n+'\n'for p,n in entries())
h.write_text(data)
print('delivery',len(data.splitlines()),hashlib.sha256(h.read_bytes()).hexdigest())
