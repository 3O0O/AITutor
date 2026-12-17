"""Seal IDs without consulting answers, accuracies, graded outputs or generations."""
import hashlib, json, runpy, sys
from pathlib import Path
from collections import Counter
from itertools import combinations
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(HERE))
from similarity import form, near
from similarity import normalize
rule=runpy.run_path(str(ROOT/'protocol'/'confirm.py'))
PIN={'math500.jsonl':'35dc41080a3680858b27fa7e0533d2d547825316fc5dafe5d316f4ccc5a06132',
     'eduardo.parquet':'109b45cf350cb70414a294ff999d4f545b06e9df91e02ec1a0a3b30783c46ec0',
     'eduardo.jsonl':'c5de72f7f69ded12d904193ba57ff0dfb03f7da3cb5b4b111c9e61e1da68b118'}
INPUT=ROOT/'external'/'inputs'
OUT=ROOT/'external'/'roster'
def sha(b): return hashlib.sha256(b).hexdigest()
def stable(path,data):
    if path.exists():
        if path.read_bytes()!=data: raise ValueError('refusing drift: '+path.name)
    else:
        with path.open('xb') as f: f.write(data)
        path.chmod(0o444)
def load(name):
    b=(INPUT/name).read_bytes()
    if sha(b)!=PIN[name]: raise ValueError(name)
    if name.endswith('.jsonl'):
        return list(map(json.loads,b.splitlines()))
def source():
    r=load('math500.jsonl')
    if len(r)!=500 or len({x['unique_id'] for x in r})!=500: raise ValueError('ID')
    return {x['unique_id']:x for x in r}
def main():
    m=source()
    load('eduardo.parquet')
    e=load('eduardo.jsonl')
    q={u:v['problem'] for u,v in m.items()}
    old={(i,j):row[j] for i,row in enumerate(e) for j in ['problem','transfer_problem'] if row[j]}
    if len(e)!=500 or len(old)!=994: raise ValueError('coverage')
    a={u:form(t) for u,t in q.items()}
    b={ij:form(t) for ij,t in old.items()}
    cross=[];internal=[]
    def match(i,j,r,s):
        if i.strip()==j.strip(): return 'identical'
        if ''.join(normalize(i).split())==''.join(normalize(j).split()):return 'normalized'
        return near(r,s)
    for u in sorted(a):
        for k,v in b.items():
            link=match(q[u],old[k],a[u],v)
            if link:cross.append([u,k[0],k[1],link])
    for u,v in combinations(sorted(a),2):
        link=match(q[u],q[v],a[u],a[v])
        if link:internal.append([u,v,link])
    blocked1={x[0] for x in cross}
    blocked2={u for x in internal for u in x[:2]}
    eligible=sorted(q.keys()-(blocked1|blocked2))
    sel=sorted(eligible,key=rule['h'])[:192]
    if len(sel)!=192: raise ValueError('insufficient candidates')
    OUT.mkdir(exist_ok=True)
    ids=lambda l: ('\n'.join(l)+'\n').encode()
    meta=dict(source_sha256=PIN,seen_math=len(q),seen_eduardo_texts=len(old),
              unique_eduardo_texts=len(set(old.values())),cross_pairs=500*994,
              cross_reason_counts=Counter(x[-1] for x in cross),
              internal_pairs=500*499//2,internal_reason_counts=Counter(x[-1] for x in internal),
              excluded_cross=len(blocked1),excluded_internal_only=len(blocked2-blocked1),
              excluded_total=len(blocked1|blocked2),eligible=len(eligible),selected=len(sel),
              eligible_sha256=sha(ids(eligible)),frozen_sha256=sha(ids(sel)),
              levels=Counter(m[u]['level'] for u in sel),subjects=Counter(m[u]['subject'] for u in sel),
              scope='Text/template screen only. EDUARDO test, not its training set or model pretraining.',
              screen_sha256=sha((HERE/'similarity.py').read_bytes()))
    for name,buf in [('eligible.txt',ids(eligible)),('frozen.txt',ids(sel)),
                     ('matches.json',json.dumps(dict(cross=cross,internal=internal),indent=2).encode()+b'\n'),
                     ('audit.json',json.dumps(meta,indent=2).encode()+b'\n')]:
        stable(OUT/name,buf)
    print(json.dumps(meta,indent=2))
if __name__=='__main__': main()
