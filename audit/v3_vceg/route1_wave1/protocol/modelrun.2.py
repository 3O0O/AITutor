"""Run interface trials, no scores, keys or network. BF16 always for LLMs."""
import os,sys,json,subprocess,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
def warm(f):
 with f.open('rb')as s:
  buf=bytearray(8<<20)
  while s.readinto(buf):pass
def main():
 cfg=json.loads(Path('stage.json').read_text())
 assert cfg['stage']==Path.cwd().name and os. environ.get('SLURM_JOB_ID')
 assert 0<cfg['wall_s']<=900 and cfg['prior']+cfg['wall_s']<=900
 for role,model in cfg['models'].items():
  print('BEGIN',role,time.time(),flush=True)
  if role in ('prm','llama','qwen','mistral'):
   shards=sorted(Path(model).glob('model-*.safetensors'))
   assert len(shards)=={'prm':4,'qwen':17,'llama':4,'mistral':10}[role]
   # Read once in parallel for cold filesystems. Costs are fully billed to this job.
   with ThreadPoolExecutor(5)as executor:list(executor.map(warm,shards))
  print('WEIGHTS_PAGED',role,time.time(),flush=True)
  script='llm/run.py'if role in ('llama','qwen','mistral')else 'rm/run.py'
  subprocess.run([sys.executable,'-Bu',script,role,model,'items','outputs/'+role+'.json'],check=True)
  print('DONE',role,time.time(),flush=True)
if __name__=='__main__':main()
