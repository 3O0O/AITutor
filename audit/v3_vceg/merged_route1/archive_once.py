"""One-time allow-list. No original test rows, mixed archives or held-out inputs are opened.
The two supplied, pre-existing delivery containers are sealed via APFS metadata cloning only.
No fallback to copying bytes is allowed. Do not use as a general archiver."""
from pathlib import Path
import os,sys,json,hashlib,ctypes,stat
os.umask(0o077)
source=Path('/tmp/secsa-gain-validation')
base=Path(__file__).resolve().parent
dest=base/'gain_validation_v4'
assert sys.platform=='darwin' and not dest.exists()
dest.mkdir(mode=0o700)
def emit(f,v):
 with f.open('x') as out:json.dump(v,out,ensure_ascii=False,indent=2)
def sha(b):return hashlib.sha256(b).hexdigest()
def safe(f):
 p=source/f
 assert not (Path(f).is_absolute() or '..' in Path(f).parts) and not p.is_symlink() and p.is_file() and p.resolve().is_relative_to(source.resolve())
 return p
# Do not open or stat originals in this set; record only the signed-off historical manifest strings.
blocked={'external/inputs/eduardo.jsonl','external/inputs/eduardo.parquet','external/inputs/math500.jsonl','archive/input/counts.csv','external/roster/matches.json','selection/train_counts.csv','selection/train_audit.json','results/official_control.json'}
listed={f:h for h,f in (row.split('  ',1)for row in (source/'V4.sha256').read_text().splitlines())}
assert len(listed)==184 and blocked<=listed.keys()
meta={'blocked_from_working_copy':{f:listed[f] for f in sorted(blocked)},'opaque':{},'regular':{}}
# Archive original containers outside the readable tree of inputs; no unpack, payload hashing or data access.
lib=ctypes.CDLL('/usr/lib/libSystem.B.dylib',use_errno=True)
clone=lib.clonefile;clone.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint32];clone.restype=ctypes.c_int
(dest/'delivery').mkdir()
for f in ('delivery/secsa-gain-validation-v4.zip','delivery/repository-v4.bundle'):
 p=safe(f);q=dest/f
 if clone(os.fsencode(p),os.fsencode(q),0)!=0:raise OSError(ctypes.get_errno(),'clonefile failed')
 assert p.stat().st_ino!=q.stat().st_ino and p.stat().st_size==q.stat().st_size
 q.chmod(0)
 meta['opaque'][f]=dict(bytes=q.stat().st_size,method='clonefile(2), no member access, separate inode, 000',status='not hashed here')
copies=set(listed)-blocked
copies.update(('V4.sha256','delivery/secsa_多答对205次意味着什么.pdf','delivery/secsa_没有教学也会检出进步吗.pdf','delivery/secsa_筛题与课堂重排.html','logs/package4.log','logs/v4final.log'))
for f in sorted(copies):
 p=safe(f);q=dest/f
 assert p.stat().st_size<2**21 and p.suffix not in ['.parquet','.zip','.bundle']
 v=p.read_bytes()
 if f in listed:assert sha(v)==listed[f],f
 q.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
 with q.open('xb') as out:out.write(v)
 meta['regular'][f]=sha(v)
emit(base/'logs/archive.json',meta)
print(len(copies),len(copies&set(listed)),len(blocked),sum((dest/f).stat().st_size for f in copies),meta['opaque'])
