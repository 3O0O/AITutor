"""Public types and atomic local receipts. No model or evaluator imports."""
import hashlib, json, os
from pathlib import Path
ROOT=Path('<CLUSTER_DATA_ROOT>/projects/acl-main-vceg')
OUT=Path(os.getenv('WAVE1',ROOT/'option1-runs/stage1_wave1_v3b'))
HERE=Path(__file__).resolve().parent
Q,TR='Qwen2.5-7B-Instruct','TutorRL-7B'
ARMS=['L0','D0','Raw-Q']
VARS=['original','edit','sham']
MOVES=['Repair','Contrast','Elicit','Enable','Recognize']

def wire(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def digest(x):
    if not isinstance(x,bytes):x=(x if isinstance(x,str) else wire(x)).encode()
    return hashlib.sha256(x).hexdigest()
def save(name,obj):
    p=OUT/name
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_name(p.name+'.writing')
    with tmp.open('w',encoding='utf-8') as fp:
        fp.write(wire(obj)+'\n')
        fp.flush()
        os.fsync(fp.fileno())
    os.replace(tmp,p)
    fd=os.open(p.parent,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)
def read(name):return json.loads((OUT/name).read_bytes())
def batches(n):
    return [list(range(i,min(i+16,n))) for i in range(0,n,16)]
def chat(system,user):
    return [{'role':'system','content':system},{'role':'user','content':user}]
def prose(p):
    if set(p)!={'problem','turns'} or not p['turns']:raise ValueError('public prefix')
    rows=[p['problem']]
    for i,t in enumerate(p['turns'],1):
        if set(t)!={'speaker','text'} or t['speaker'] not in ('learner','tutor'):raise ValueError('speaker')
        rows.append(f"Turn {i} ({t['speaker']}): {t['text']}")
    return '\n'.join(rows)

