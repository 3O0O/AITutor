"""Phase I. Read structural metadata, original problems and demos exclusively."""
from pathlib import Path
import json,hashlib,shutil,datetime,os,subprocess
from collections import Counter
W=Path(__file__).resolve().parents[1]
P=W.parent/'route1_preflight'
def get(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def opaque(k):return hashlib.sha256(('route1-opaque/'+k).encode()).hexdigest()[:14]
def dumps(d):return json.dumps(d,sort_keys=True,ensure_ascii=False,indent=1)+'\n'
def roledata():
 split=get(P/'frozen/split_changes.json')
 assert split['confirmation_groups']==149 and split['discovery_groups']==53 and split['shared']==0
 groups=get(P/'review_history/pre_group/related.json')['coarse_id']
 roles={opaque(k):dict(domain=t,component=str(groups[k]),shard='b%02d'%(j//2))for t,x in split['final'].items() for j,k in enumerate(x[16:])}
 assert len(roles)==192 and len({z['component']for z in roles.values()})==149
 return roles
def main(dest):
 os.chdir(W);subprocess.run(['shasum','-a','256','-c','reg.sha256'],stdout=subprocess.DEVNULL,check=True)
 roles=roledata();dest.mkdir(exist_ok=False,parents=True)
 path=P/'frozen/confirmation';hashes={}
 for n in range(24):
  b='b%02d'%n
  src=path/b;dst=dest/b;dst.mkdir()
  # checkpoint.json contains only SHA digests. No variant text or key is accessed.
  expected=get(src/'checkpoint.json')
  keys=sorted(k for k,z in roles.items()if z['shard']==b)
  assert Counter(roles[k]['domain']for k in keys)==Counter('RACNRACN')
  for key in ('source','demo'):
   f=src/(key+'.json');assert not f.is_symlink()and digest(f)==expected[key]
   d=get(f);assert sorted(d)==keys and all(isinstance(x,str)and x.strip()for x in d.values())
   shutil.copyfile(f,dst/f.name);hashes[b+'/'+f.name]=digest(f)
 (dest/'design.json').write_text(dumps(roles))
 hashes['design.json']=digest(dest/'design.json')
 (dest/'source.sha256').write_text(''.join(h+'  '+k+'\n'for k,h in sorted(hashes.items())))
 print('192 sources, 192 frozen demos, 24x8; 4x48; 149 components. No transfer input.',digest(dest/'source.sha256'))
if __name__=='__main__':main(W/'inputs/source')
