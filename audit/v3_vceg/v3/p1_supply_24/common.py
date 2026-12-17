import os, sys, json, hashlib
from inventory import HERE, ROOT
sys.dont_write_bytecode = True
sys.path.insert(0,str(ROOT))
os. environ['PYTHONDONTWRITEBYTECODE']='1'
os. environ['TMPDIR']=str(HERE)
from audit.v3_vceg.v3.gate1_v3.run_io import encoded, sha
def read(name):
    return json.loads((HERE/name).read_bytes())
def save(name,obj):
    path=HERE/name
    data=encoded(obj)+b'\n'
    if path.exists():
        if path.read_bytes()!=data: raise RuntimeError('Conflicting frozen artifact '+name)
        return
    temp=path.with_suffix(path.suffix+'.pending')
    temp.write_bytes(data)
    temp.replace(path)
def episodes():
    raw=(HERE/'p1_cohort_24.jsonl').read_bytes()
    assert sha(raw)==read('cohort_disjointness_receipt.json')['cohort_sha256']
    return [json.loads(s) for s in raw.splitlines()]
