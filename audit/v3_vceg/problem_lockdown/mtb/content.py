from pathlib import Path
import copy,ast,hashlib,json,sys,os,time,gc,math
R=Path(os. environ['ROOT']);src=R/'option1-code/disentangle/mtb_scoring.py'
sys.path.append(str(R/'src/h100_benchmarks'))
from tasks import definitions
from functools import lru_cache
import torch, transformers
from transformers import AutoModelForSequenceClassification
torch.set_num_threads(int(os. environ['SLURM_CPUS_PER_TASK']))
def digest(s):return hashlib.sha256(s).hexdigest()
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
ROOT=R;H=R/'src/h100_benchmarks'
MODELS=dict(native='Qwen2.5-1.5B-pedagogical-rewardmodel',lrec='towards-reward-modeling-tutors')
nodes=[n for n in ast.parse(src.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in ('formatter','tokenizer','packets','serialize')]
assert len(nodes)==4
exec(compile(ast.Module(nodes,type_ignores=[]),'locked_formatter','exec'),globals())
cases=json.loads(Path('sealed/mtb_cases.json').read_bytes())
print('MTB',len(cases),torch.__version__,transformers.__version__,flush=True)
for name,model in MODELS.items():
 start=time.monotonic()
 m=AutoModelForSequenceClassification.from_pretrained(R/'models'/model,local_files_only=True,torch_dtype=torch.float32).eval()
 assert m.dtype==torch.float32
 tok=tokenizer(name)
 z=[]
 claims={k:[a,b] for k,a,b in [x.split(chr(9)) for x in Path("mtb/claims.tsv").read_text().splitlines()]}
 assert set(claims)=={q["id"] for q in cases}
 with torch.inference_mode():
  for q in cases:
   for pol in ['good','bad']:
    c=copy.deepcopy(q['context']); c['history'][-1]['text']=q['pair'][pol]
    for n,row in enumerate([[c0+" How would you check this step?" for c0 in claims[q["id"]]]]):
     for h,text in enumerate(row):
      x,length=serialize(tok,name,c,text)
      s=m(x).logits.item()
      assert math.isfinite(s)
      z.append(dict(id=q['id'],family=q['family'],pol=pol,phrase=n,truth=not h,score=s,tokens=length,clip=length-x.shape[1],sha=digest(x.numpy().tobytes())))
 with Path('mtb/output_'+name+'.json').open('x') as f:json.dump(dict(name=name,rows=z,src=digest(src.read_bytes()),claims=claims),f)
 print(name,len(z),time.monotonic()-start,flush=True)
 del m;gc.collect()
