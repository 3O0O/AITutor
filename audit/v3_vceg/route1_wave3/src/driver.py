import modelrun,hashlib,sys,subprocess,os,json,time
from pathlib import Path as P
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
cfg=json.loads(P('stage.json').read_bytes())
assert cfg['stage']==P.cwd().name and cfg['input']==sha('inputs.json')
assert cfg['stage'][0].upper()==cfg['task']
model=json.loads(P('models.json').read_bytes())
for role in cfg['roles']:
 source=P(model[role])
 shards=sorted(source.glob('*.safetensors'))
 locked=sorted(P(f)for f in modelrun.WEIGHTS if P(f).parent==source)
 assert shards==locked and len(locked)==dict(prm=4,native=2,lrec=1,qwen=17,mistral=10,llama=4)[role]
 print('START',role,time.time(),flush=True)
 path,fd=modelrun.stage_memory(source,shards)
 try:
  subprocess.run([sys.executable,'-Bu','eval_w3.py',role,path],check=True,pass_fds=fd)
 finally:
  for i in fd:os.close(i)
 print('DONE',role,time.time(),flush=True)
assert set(x.name for x in P('outputs').iterdir())=={r+'.json'for r in cfg['roles']}
with open('run_record.json','x')as f:json.dump(dict(stage=cfg['stage'],job=os. environ['SLURM_JOB_ID'],bundle=sha('stage.sha256')),f)
