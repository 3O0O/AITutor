"""Hash only the local confirmation archive and its single adjacent verdict. No data discovery outside W."""
import sys,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
assert p==Path.cwd()
assert not any((p/'fixtures').iterdir())
def digest(k):
 h=hashlib.sha256()
 with k.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def content():
 files=[]
 for k in Path('.').rglob('*'):
  assert not k.is_symlink()
  if k.is_file() and k!=Path('SHA256SUMS') and k.suffix!='.pyc':files.append(k)
 if not '--precheck' in sys.argv:files.append(Path('../ROUTE1_CONFIRM_192_VERDICT.md'))
 assert not any(x.is_symlink() or '\n' in str(x) for x in files)
 return ''.join(digest(f)+'  '+f.as_posix()+'\n'for f in sorted(files))
h=content()
if '--verify' in sys.argv:assert h==Path('SHA256SUMS').read_text()
else:
 with Path('SHA256SUMS').open('x')as fp:fp.write(h)
print('SHA256SUMS',h.count('\n'),'files',digest(Path('SHA256SUMS')))

