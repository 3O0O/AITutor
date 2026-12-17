"""Optional future read-only CPU integrity check. Reads only the three allowlisted models, offline from local manifest. No model imports."""
from gate import *
def check():
 m=get(ROOT/'weights.json');assert set(m)=={'student','TutorRL','Eduardo'}
 n=0
 for item in m.values():
  path=Path(item['path'])
  assert path.is_absolute() and str(path.resolve())==item['resolved']
  for name,digest in item['configs'].items():
   assert name==Path(name).name and sha((path/name).read_bytes())==digest
  for name,v in item['files'].items():
   assert name==Path(name).name
   f=path/name
   h=hashlib.sha256()
   with f.open('rb')as stream:
    for chunk in iter(lambda:stream.read(8388608),b''):h.update(chunk)
   assert h.hexdigest()==v['sha256'] and f.stat().st_size==v['bytes']
   n+=1
 print(json.dumps(dict(verified_files=n,manifest=sha((ROOT/'weights.json').read_bytes()))))
if __name__=='__main__':check()
