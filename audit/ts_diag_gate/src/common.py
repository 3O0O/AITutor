"""Paths, lock validation, and group assignment."""
from pathlib import Path
import hashlib, json, os
ROOT=Path(__file__).resolve().parents[1]
CFG=json.loads((ROOT/'config.yaml').read_text())
def inroot(relative):
    p=(ROOT/relative).resolve()
    if not p.is_relative_to(ROOT): raise PermissionError(p)
    return p
def frozen():
    for line in inroot('audit/freeze.sha256').read_text().splitlines():
        digest, name=line.split()
        if digest!=hashlib.sha256(inroot(name).read_bytes()).hexdigest(): raise RuntimeError('protocol modified')
    if os.environ.get('MPLCONFIGDIR')!='/tmp/mpl_ts_diag': raise RuntimeError('MPLCONFIGDIR')
def code(s,seed=CFG['seed_split']):
    return int(hashlib.sha256(f'{seed}|{s}'.encode()).hexdigest()[:16],16)
def fold(s): return code(s)%5
def save(obj,f):
    import math,numpy as np
    def clean(v):
        if isinstance(v,(tuple,list,np.ndarray)): return [clean(i) for i in v]
        if isinstance(v,dict):return {str(k):clean(t) for k,t in v.items()}
        if isinstance(v,np.generic):v=v.item()
        if isinstance(v,float) and not math.isfinite(v):return None
        return v
    inroot(f).write_text(json.dumps(clean(obj),indent=2,ensure_ascii=False,allow_nan=False)+'\n')
