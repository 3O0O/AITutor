"""Optional provenance check, only the three already released local score files. No text or roster exported."""
from pathlib import Path
import json,hashlib
p=Path(__file__).resolve().parent
hashes={}
def src(path):
 b=(p.parent/path).read_bytes()
 hashes[path]=hashlib.sha256(b).hexdigest()
 return json.loads(b)
def pk(x):return x['id'],x['arm'],x['draw']
a=src('problem_lockdown/raw/grades4.json')
b=src('problem_lockdown/follow/scores.json')
c=src('teachable_calibration/cells.json')
A={pk(v):v for v in a}; B={pk(v):v for v in b}
assert len(A)==len(a)==1488 and len(B)==len(b)==2480 and A.keys()<B.keys()
ids=sorted({v['id'] for v in a})
assert len(ids)==124
out={'TUF':{},'N0RGW':{},'provenance':hashes}
for m,y in [('800','y800'),('forced','y'),('1600','y1600')]:
 out['TUF'][m]=[[''.join((B if m=='forced' else A)[k,t,j][y] for j in range(4)) for t in 'TUF'] for k in ids]
for h,n in [('E1',32),('E3',32),('H7',30)]:
 ii=sorted(c[h]['closed'])
 assert len(ii)==n
 out['N0RGW'][h]={}
 for k,m in [('800','natural800'),('forced','closed'),('1600','natural')]:
  assert sorted(c[h][m])==ii
  out['N0RGW'][h][k]=[[c[h][m][i][t] for t in ('N0','R','G','W')]for i in ii]
dest=p/'derived_inputs.json'
if dest.exists():assert json.loads(dest.read_text())==out
else:dest.write_text(json.dumps(out,indent=1))
print('Only anonymous H/M/W records and file hashes extracted.')
