"""Take a minimal projection from the original archives. No downloads."""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np

D = Path(__file__).resolve().parent
ROOT = D.parent
REPL = ROOT / 'replication'
EXT = ROOT / 'external'
BANK = EXT / 'inputs' / 'math500.jsonl'
HEAD = 'Problem: '
TAIL = "\n\nPlease solve this step by step, then output your answer on a new line as 'The answer is: X'"
COLUMNS = sorted(('ArmorRM EurusPRMStage1_avg EurusPRMStage1_max EurusPRMStage1_min '
                  'EurusPRMStage2_avg EurusPRMStage2_max EurusPRMStage2_min GPM GRMGemma '
                  'GRMLlama32 GRM InternLM2Reward7B OffsetBias QRM QwenPRM_avg QwenPRM_max '
                  'QwenPRM_min Skyworks URM').split(), key=lambda k:k+'_scores')
KEYS = [k+'_scores' for k in COLUMNS]
MONITORS = ['size','uid','level','hits','duplicates']
MODELS = ['8','70']

def ensure(ok, text):
    if not ok:
        raise ValueError(text)

def verify(path, expected):
    ensure(hashlib.sha256(path.read_bytes()).hexdigest()==expected, path)

def verify_pins(name):
    for line in (D/name).read_text().splitlines()[1:]:
        digest, f = line.split('  ',1)
        verify(D / f, digest)

def freeze(name, data):
    out = D/name
    if out.exists():
        ensure(out.read_bytes()==data, 'drift: '+name)
    else:
        with out.open('xb') as f:
            f.write(data)

def project(y, scores):
    """Return twice the count of correct choices across all unordered distinct-position pairs."""
    y, scores = np.asarray(y), np.asarray(scores)
    ensure(y.ndim==1 and len(y)>=2 and np.isin(y,[0,1]).all(), 'labels')
    ensure(scores.shape==y.shape and np.isfinite(scores).all(), 'scores')
    # A correct response gets 2 per strictly lower opponent and 1 for each tied opponent.
    ordered = np.sort(scores)
    target = scores[y.astype(bool)]
    L = ordered.searchsorted(target,'left')
    R = ordered.searchsorted(target,'right')
    return int((L + R - 1).sum())

def extract(test=False):
    import pyarrow.parquet as pq
    verify_pins('design.sha256')
    if test:
        verify_pins('lock.sha256')
    verify(BANK,'35dc41080a3680858b27fa7e0533d2d547825316fc5dafe5d316f4ccc5a06132')
    src = json.loads((REPL/'sources.json').read_text())
    bank = {HEAD+r['problem']+TAIL:r for r in map(json.loads,BANK.read_bytes().splitlines())}
    ensure(len(bank)==500,'bank')
    dev = set((EXT/'roster/frozen.txt').read_text().splitlines())
    with (REPL/'marks.csv').open() as f:
        marks = {(r['size'],r['uid']):r for r in csv.DictReader(f)}
    tables = {}
    for m in MODELS:
        path = EXT/'inputs'/('hazy'+m+'.parquet')
        verify(path,src[path.name][1])
        tables[m] = pq.ParquetFile(path)
    shared = set.intersection(*[{k for k in pf.schema_arrow.names if k.endswith('_scores')}
                                for pf in tables.values()])
    ensure(set(KEYS)==shared, 'shared score columns changed')
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator='\n')
    writer.writerow(MONITORS+KEYS)
    for m,pf in tables.items():
        table = pf.read(columns=['instruction','answer_correct','samples','level']+KEYS,use_threads=False)
        prompts = table.column('instruction').to_pylist()
        ensure(len(prompts)==500 and set(prompts)==set(bank), 'prompt identity')
        indices = sorted((bank[p]['unique_id'],i) for i,p in enumerate(prompts)
                         if (bank[p]['unique_id'] in dev)!=test)
        ensure(len(indices)==(308 if test else 192),'coverage')
        sub = table.take([i for uid,i in indices])
        for (uid,_),row in zip(indices,sub.to_pylist(),strict=True):
            lab = row['answer_correct']
            stored = marks[m,uid]
            dup = 100-len(set(row['samples']))
            ensure(len(lab)==len(row['samples'])==100 and dup==int(stored['duplicates']), uid)
            ensure(''.join(str(int(y)) for y in lab)==stored['marks'], uid)
            ensure(row['level']==bank[row['instruction']]['level'], uid)
            counts = [project(lab,row[k]) for k in KEYS]
            writer.writerow([m,uid,row['level'],sum(lab),dup,*counts])
    freeze(('test' if test else 'discovery')+'.csv',buf.getvalue().encode())

if __name__=='__main__':
    ensure(sys.argv[1:] in (['discovery'],['test']),'select discovery or test')
    extract(sys.argv[1]=='test')
