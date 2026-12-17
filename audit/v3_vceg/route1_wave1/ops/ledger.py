"""Offline-only accounting for this wave. Costs in integral full-card equivalent seconds."""
from pathlib import Path
import sys,json,os,re
from decimal import Decimal
root=Path(__file__).resolve().parents[1]
def ledger():
 os.chdir(root)
 out=[];cancelled=[]
 assert Path('logs/116515.pending').read_text().splitlines()[0].split('|')[2:]==['0:0','0','']
 assert 'CANCELLED' in Path('logs/116515.pending').read_text()
 for f in sorted([*Path('logs').glob('*.job'),*Path('recovery/logs').glob('*.job')]):
  base=f.parent.parent
  stage=f.stem
  if stage=='teach.pending':continue
  number=f.read_text().strip().split(';')[0];assert number.isdigit()
  data=Path(base,'logs',number+'.psv').read_text().splitlines()
  p=Path(base,'results',stage,'accounting.psv').read_text().splitlines()
  def rows(x):return [r.split('|')for r in x if r.split('|')[0]in [number,number+'.batch']]
  if len(rows(data))==1:
   a,=rows(data);c,=rows(p)
   assert a[0]==c[0]==number and a[1].startswith('CANCELLED') and c[1].startswith('CANCELLED')
   assert a[4]==c[3]=='0' and not a[8] and not c[4]
   assert not Path(base,'results',stage,'outputs').exists()
   cancelled.append(dict(id=number,stage=stage,state=a[1],exit=a[2],seconds=0,batch=None))
   continue
  a,b=rows(data)
  c,d=rows(p)
  for u,v in [(a,c),(b,d)]:assert u[:3]+[u[4],u[8]]==v[:5]
  assert a[0]==number and b[0]==number+'.batch'
  assert 'gres/gpu=1' in a[8].split(',') and 0<int(a[4])<3300
  cap=json.loads(Path(base,'results',stage,'stage.json').read_bytes())
  ok=all(z[1:3]==['COMPLETED','0:0']for z in (a,b))
  assert int(a[4])<=cap.get('ceiling_seconds',cap.get('wall_s'))+30
  group='T1'if stage in ('teach','probe','remaining')else 'jury' if stage.startswith('j')else 'formal'
  out.append(dict(id=number,stage=("R1-"+stage if base.name=="recovery" else stage),group=group,partition=a[3],main=a[1:3],batch=b[1:3],seconds=int(a[4]),start=a[5],end=a[6],node=a[7],tres=a[8],ok=ok))
 assert len(set(r['id'] for r in out))==len(out)
 spent={g:sum(r['seconds'] for r in out if r['group']==g)for g in ('T1','jury','formal')}
 t=sum(spent.values())
 assert spent['T1']<=2120 and spent['jury']<=900 and t<=4320
 return dict(jobs=sorted(out,key=lambda v:v['start']),other_unallocated=cancelled,pending_cancelled={'id':116515,'seconds':0},seconds=spent,total_seconds=t,h100_h=round(t/3600,8),remaining_h=round(6.7214-t/3600,8))
if __name__=='__main__':print(json.dumps(ledger(),ensure_ascii=False,indent=2))
