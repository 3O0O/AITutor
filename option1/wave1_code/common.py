"""Wire formats shared by the CPU preparation, worker and offline verifier."""
import json, os, hashlib
from pathlib import Path
ROOT = Path('<CLUSTER_DATA_ROOT>/projects/acl-main-vceg')
OUT = Path(os. environ.get('WAVE1', ROOT / 'option1-runs/stage1_wave1'))
Q, TR = 'Qwen2.5-7B-Instruct', 'TutorRL-7B'
ARMS = ['L0','D0','L1','D1']
VAR = ['original','edit','sham']

def wire(x):
    return json.dumps(x, ensure_ascii=False, separators=(',',':'), sort_keys=True, allow_nan=False)

def digest(x):
    return hashlib.sha256((x if isinstance(x, str) else wire(x)).encode()).hexdigest()

def save(name,x):
    p=OUT/name
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_suffix('.writing')
    tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    tmp.replace(p)

def read(name):
    return json.loads((OUT/name).read_text())

def chat(system,user):
    return [{'role':'system','content':system},{'role':'user','content':user}]

def chunks(indices,n=16):
    return [indices[i:i+n] for i in range(0,len(indices),n)]

def check_running():
    if (OUT/'STOP').exists():
        raise InterruptedError("checkpoint retained")

