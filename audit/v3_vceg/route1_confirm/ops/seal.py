"""Custody checks only. This module reads no transfer files or selection scores."""
from packet import *
def allblocks():return [b for v in blocks for b in v]
def gradefile(n,b):return W/'blind'/('r%d'%n)/(b+'.tsv')
def checkgrade(n,b):
 file=gradefile(n,b)
 assert not file.is_symlink()
 pk=data(file.with_suffix('.json'))
 lines=file.read_text().splitlines()
 assert len(lines)==len(pk)==8,(n,b,len(lines))
 for i,(l,x)in enumerate(zip(lines,pk)):
  y=l.split('\t')
  assert len(y)==12 and all(v.strip() for v in y) and y[0]==x['id'],(n,b,i,'schema/id',len(y))
  assert y[1]in list('ECIU'),(n,b,i,'student')
  for j in [3,6,9]:
   assert y[j]in list('SNEU')and y[j+1]in list('DWMFU'if y[1]=='E'else'X'),(n,b,i,j,'invalid enum')
 return len(lines)
def sealfile(paths,file):
 paths=sorted(set(paths));s=''.join(digest(p)+'  '+str(p.relative_to(W))+'\n' for p in paths)
 if file.exists():assert file.read_text()==s
 else:
  with file.open('x')as f:f.write(s)
  file.chmod(0o400)
 lock(file)
def sealed_shard(n,b):
 checkgrade(n,b)
 f=gradefile(n,b);f.chmod(0o400)
 sealfile([f,f.with_suffix('.json'),W/'protocol'/('r%d_%s.json'%(n,b))],W/'protocol'/('r%d_%s.sha256'%(n,b)))
def audit(n):
 out=[]
 for b in allblocks():
  f=gradefile(n,b)
  if f.exists():
   sealed_shard(n,b);out.append(b)
 print('review',n,len(out),'complete packs',24*len(out),'reply judgments')
 return len(out)
def evidence():
 reg()
 up=[W/'reg.sha256',S/'source.sha256',W/'protocol/rubric.txt',W/'ops/seal.py']
 for n in range(4):
  p,se=secure('t'+str(n));up.extend([p/'stage.sha256',p/'results.sha256',p/'accounting.psv'])
  for b in blocks[n]:
   for name,x in material(b):assert data(W/name)==x
   for r in (1,2):
    checkgrade(r,b)
    m=W/'protocol'/('r%d_%s.sha256'%(r,b));lock(m);up.extend([m,gradefile(r,b),gradefile(r,b).with_suffix('.json'),W/'protocol'/('r%d_%s.json'%(r,b))])
 count=0
 for i in range(3):
  count+=vote_check(i);p=W/'raw'/('j%d'%i)
  up.extend([W/'protocol'/('j%d_key.json'%i),p/'inputs.json',p/'outputs/qwen.json',p/'stage.sha256',p/'results.sha256',p/'accounting.psv'])
 assert count==1152 and len(set(allblocks()))==24
 return up
def verify():
 lock(W/'protocol/predictions.sha256');q=data('protocol/receipt.json')
 assert q['pairs']==576 and q['votes']==1152 and q['labels']==[576,576] and q['future_received']==False
 paths=evidence()
 t={p.relative_to(W).as_posix() for p in paths+[W/'protocol/receipt.json']}
 assert t==set(l.split('  ',1)[1]for l in Path('protocol/predictions.sha256').read_text().splitlines())
def close():
 assert not (W/'inputs/beta').exists()
 assert [audit(i)for i in [1,2]]==[24,24]
 up=evidence()
 p=W/'protocol/receipt.json'
 dump(p,dict(schema='C192.1',stamp=str(datetime.now().astimezone()),raters='Two fresh isolated LLM readings of each response, same model family',pairs=576,votes=1152,labels=[576,576],future_received=False))
 p.chmod(0o400)
 for q in up:q.chmod(0o400)
 sealfile(up+[p],W/'protocol/predictions.sha256');verify()
 print('sealed',digest('protocol/predictions.sha256'))
if __name__=='__main__':
 if sys.argv[1]=='close':close()
 elif sys.argv[1]=='verify':verify()
 else:audit(int(sys.argv[1]))
