"""Strict immutable job lineage. Uses no answers in the worker."""
from gate import *
def blocks_for(stage):
 v=['b%02d'%i for i in range(8)]
 return {'teach':v,'probe':v[:1],'remaining':v[1:]}[stage]
def checksum(p):return sha(p.read_bytes())
def manifest(root,name,allowed):
 text=(root/name).read_text()
 rows=text.splitlines()
 assert len(rows)==len(allowed)
 for row in rows:
  digest,name=row.split('  ',1)
  assert name in allowed and checksum(root/name)==digest,(root,name)
  allowed.remove(name)
 assert not allowed
def other_hash(t):return {n:checksum(t/n) for n in ['stage.sha256','results.sha256']}
def check_stage(root,stage,freeze,teach=None):
 cfg=get(root/'stage.json')
 assert cfg['stage']==stage and cfg['blocks']==blocks_for(stage)
 assert cfg['upstream']==(None if stage=='teach'else other_hash(teach))
 locked={n for n in ['stage.json','discovery.sbatch','gate.py','worker.py','weights.json','env.sh','student_prompt.txt','student_final_transfer_prompt.txt']}
 if stage=='teach':locked.add('teacher_prompt.txt')
 for item in locked-{'stage.json','discovery.sbatch'}:assert checksum(ROOT/item)==checksum(root/item)
 assert cfg['ceiling_seconds']%60==0
 minutes=cfg['ceiling_seconds']//60
 assert 0<minutes<=35
 assert cfg['frozen_sha']==sha(code({b:checksum(freeze/b/'checkpoint.json')for b in cfg['blocks']}))
 assert (ROOT/'discovery.sbatch.in').read_text().replace('@LIMIT@',f'00:{minutes:02}:00')==(root/'discovery.sbatch').read_text()
 results=set()
 for b in cfg['blocks']:
  a=freeze/b
  q=get(a/'source.json')
  assert len(q)==8
  checks=get(a/'checkpoint.json')
  for tag in ['source','demo','alpha','keys']:
   assert checksum(a/(tag+'.json'))==checks[tag]
  z=root/'in'/b
  if stage=='teach':
   results.update('outputs/'+b+'/'+tag+'.json'for tag in ['room','A','B','cold'])
   for tag in ('source','demo'):
    assert checksum(z/(tag+'.json'))==checks[tag]
    locked.add('in/'+b+'/'+tag+'.json')
  else:
   results.add('outputs/'+b+'.json')
   assert checksum(z/'alpha.json')==checks['alpha']
   c=teach/'outputs'/b
   room=get(c/'room.json')
   rr={(m['k'],m['a'],m['t']):[m['x']['text'],m['y']['text']] for m in room}
   assert len(room)==len(rr)==64
   cold=get(c/'cold.json')
   assert set(cold)==set(q)
   expected={k:{'source':u,'prior':cold[k]['text'],'rooms':{a+str(i):rr[k,a,i]for a in ARMS for i in (0,1)}}for k,u in q.items()}
   assert get(z/'history.json')==expected
   locked.update(('in/'+b+'/alpha.json','in/'+b+'/history.json'))
 assert {str(t.relative_to(root))for t in (root/'in').rglob('*')if t.is_file()}=={t for t in locked if t.startswith('in/')}
 assert {str(t.relative_to(root))for t in (root/'outputs').rglob('*')if t.is_file()}==results
 manifest(root,'stage.sha256',locked)
 results.add('run_record.json')
 if stage=='probe':results.add('probe_metrics.json')
 manifest(root,'results.sha256',results)
 return cfg
