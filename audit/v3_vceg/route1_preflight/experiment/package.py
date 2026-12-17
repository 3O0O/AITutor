"""Local-only payload builder. Never transfers or submits. Approval is external and not emitted here."""
from gate import *
import shutil
from lineage import check_stage,other_hash,checksum
from probe import throughput,audit_run
BASE=ROOT.parent
FROZEN=BASE/'frozen/discovery'
def bundle(stage,dest,completed=None,probe_root=None):
 assert stage in ('teach','probe','remaining')
 blocks=['b%02d'%i for i in range(8)]
 if stage!='teach':
  assert completed is not None
  check_stage(completed,'teach',FROZEN)
  teacher=audit_run(completed,'teach')
  if stage=='remaining':
   assert probe_root is not None
   verdict=throughput(completed,probe_root)
   assert verdict['passed'],verdict
   check_stage(probe_root,'probe',FROZEN,completed)
  for b in blocks:
   p=completed/'outputs'/b
   assert {q.name for q in p.iterdir()}=={'A.json','B.json','cold.json','room.json'}
   assert len(get(p/'room.json'))==64
  blocks=blocks[:1]if stage=='probe'else blocks[1:]
 dest.mkdir(mode=0o700,parents=True,exist_ok=False)
 for f in ('gate.py','worker.py','weights.json','env.sh','teacher_prompt.txt','student_prompt.txt','student_final_transfer_prompt.txt'):
  if stage!='teach'and f=='teacher_prompt.txt':continue
  shutil.copyfile(ROOT/f,dest/f)
 for b in blocks:
  p=FROZEN/b;z=dest/'in'/b;z.mkdir(parents=True)
  q=get(p/'source.json')
  check=get(p/'checkpoint.json')
  for f in (['source','demo']if stage=='teach'else ['source','alpha']):
   assert sha((p/(f+'.json')).read_bytes())==check[f]
  assert len(q)==8
  if stage=='teach':
   for a in ('source','demo'):shutil.copyfile(p/(a+'.json'),z/(a+'.json'))
  else:
   c=completed/'outputs'/b
   cold=get(c/'cold.json');rooms=get(c/'room.json')
   r={(m['k'],m['a'],m['t']):[m['x']['text'],m['y']['text']]for m in rooms}
   assert len(r)==64 and set(cold)==set(q)
   store(z/'history.json',{k:{'source':u,'prior':cold[k]['text'],'rooms':{a+str(i):r[k,a,i]for a in ARMS for i in (0,1)}}for k,u in q.items()})
   shutil.copyfile(p/'alpha.json',z/'alpha.json')
 minutes=verdict['remaining_limit']//60 if stage=='remaining' else (15 if stage=='teach'else 4)
 prior=0 if stage=='teach'else teacher['seconds'] if stage=='probe'else verdict['spent']
 assert prior+60*minutes<=2100
 store(dest/'stage.json',dict(stage=stage,blocks=blocks,ceiling_seconds=60*minutes,spent=prior,upstream=None if stage=="teach"else other_hash(completed),frozen_sha=sha(code({b:checksum(FROZEN/b/"checkpoint.json")for b in blocks})),probe_data=verdict if stage=="remaining"else None))
 body=(ROOT/'discovery.sbatch.in').read_text().replace('@LIMIT@',f'00:{minutes:02}:00')
 (dest/'discovery.sbatch').write_text(body)
 pins=[]
 for f in sorted(dest.rglob('*')):
  if f.is_file():pins.append(sha(f.read_bytes())+'  '+f.relative_to(dest).as_posix())
 (dest/'stage.sha256').write_text('\n'.join(pins)+'\n')
 return sha((dest/'stage.sha256').read_bytes())
if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['teach','probe','remaining']);parser.add_argument('dest',type=Path);parser.add_argument('--completed',type=Path)
 parser.add_argument('--probe-root',type=Path);a=parser.parse_args()
 print(bundle(a.stage,a.dest,a.completed,a.probe_root))

