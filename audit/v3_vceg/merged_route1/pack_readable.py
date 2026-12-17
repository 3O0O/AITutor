"""Package only our checked, readable allowlist in a relocatable folder, not the two sealed originals."""
import zipfile,hashlib,sys,json,os,subprocess,tempfile
from pathlib import Path
p=Path(__file__).resolve().parent
m=json.loads((p/'logs/archive.json').read_text())
main='../MERGED_ROUTE1_MASTER_PLAN.md'
entries={'SHA256SUMS':None}
for line in (p/'SHA256SUMS').read_text().splitlines():
 sha,q=line.split('  ',1)
 assert q not in entries
 entries[q]=sha
name='ROUTE1_READABLE.zip'
with tempfile.TemporaryDirectory(dir=p,prefix='check-package-') as td:
 root=Path(td)
 tmp=root/name
 with zipfile.ZipFile(tmp,'x',compression=zipfile.ZIP_DEFLATED) as wf:
  for q,v in entries.items():
   t=Path(q)
   assert t.suffix not in ('.zip','.bundle','.parquet') and not t.is_absolute()
   assert not (p/t).is_symlink() and (q==main or '..' not in t.parts)
   if t.parts[0]=='gain_validation_v4':assert str(t.relative_to(t.parts[0])) in m['regular']
   b=(p/t).read_bytes()
   if v:assert hashlib.sha256(b).hexdigest()==v
   rel=t.name if q==main else 'merged_route1/'+q
   member=zipfile.ZipInfo(rel,(2026,12,17,0,0,0))
   member.external_attr=(0o100700 if q=='reproduce.sh' else 0o100600)<<16
   wf.writestr(member,b,compress_type=zipfile.ZIP_DEFLATED)
 # The only ZIP opened here is the just-produced one, with validated member names.
 with zipfile.ZipFile(tmp)as f:
  assert not f.testzip() and len(f.namelist())==len(entries)
  f.extractall(root)
 dest=root/'merged_route1'
 subprocess.run(['/bin/bash','reproduce.sh'],cwd=dest,check=True,env=dict(PYTHON=sys.executable,TMPDIR=str(dest),HOME=td,PATH=os.defpath,LANG='en_US.UTF-8'))
 sha=hashlib.sha256(tmp.read_bytes()).hexdigest()
 if (p/name).exists():assert (p/name).read_bytes()==tmp.read_bytes()
 else:tmp.rename(p/name)
 out=sha+'  '+name+'\n'
 f=p/'OFFLINE_CORE.sha256'
 if f.exists():assert out==f.read_text()
 else:f.write_text(out)
 print('Verified extracted portable package:',len(entries),'members,',out)
