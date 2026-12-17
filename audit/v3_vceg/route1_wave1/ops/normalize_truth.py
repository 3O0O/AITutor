"""Only the separately drawn 128-family public comparison material, no keys."""
from pathlib import Path
import sys,json,hashlib
W=Path(__file__).resolve().parents[1];P=W.parent/'route1_preflight'
sys.path[:0]=[str(P/'experiment'),str(W/'judge/formal')]
from interfaces_eval import truth_input
from run import read_items
def expected():
 p=P/'INPUTS.sha256'
 assert hashlib.sha256(p.read_bytes()).hexdigest()=='634c38a00297c4d17419bd75aa40c645484c1a1d100aec2a54f01531b40395ff'
 return {n:h for h,n in (s.split('  ',1)for s in p.read_text().splitlines())if n.startswith('truth_frozen/judge/')}
def transform():
 locks=expected()
 assert sorted(locks)==['truth_frozen/judge/p%02d.json'%v for v in range(16)]
 rows=[]
 for n,h in sorted(locks.items()):
  f=P/n;assert not f.is_symlink()and hashlib.sha256(f.read_bytes()).hexdigest()==h
  work=json.load(open(f))
  if isinstance(work,dict):work=[dict(v,id=i)for i,v in work.items()]
  assert type(work)==list and len(work)==64
  for x in work:
   k=[i for i in ['id','blind_id','uid','trial_id','comparison_id','query_id']if i in x]
   assert len(k)==1, list(x)
   rows.append(dict(id=x[k[0]],**truth_input(x)))
 assert len(set(x['id']for x in rows))==len(rows)==1024
 return rows
def freeze():
 path=W/'custody/truth_public.json';rows=transform()
 b=json.dumps(rows,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
 if path.exists():assert path.read_bytes()==b
 else:
  with path.open('xb')as f:f.write(b)
 h=hashlib.sha256(b).hexdigest()
 assert read_items(path,h)==rows
 print('public, checked',len(rows),h)
if __name__=='__main__':freeze()
