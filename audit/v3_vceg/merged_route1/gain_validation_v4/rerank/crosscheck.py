"""Optional independent check of 19,000 compact projections against all 94,050,000 pair choices."""
import csv
import json
from pathlib import Path
import sys
import numpy as np
import pyarrow.parquet as pq
sys.path.insert(0,str(Path(__file__).resolve().parent))
from extract import D, REPL, EXT, MODELS, KEYS, verify_pins, verify, ensure

def crosscheck():
    for file in ['design.sha256','lock.sha256','validation.sha256','test.sha256']:
        verify_pins(file)
    src = json.loads((REPL/'sources.json').read_text())
    by_key = {}
    for f in ['discovery.csv','test.csv']:
        with (D/f).open() as fp:
            for row in csv.DictReader(fp):
                by_key[row['size'],row['uid']] = [int(row[k]) for k in KEYS]
    ensure(len(by_key)==1000,'incomplete')
    with (REPL/'marks.csv').open() as fp:
        ids = {(r['size'],r['prompt_sha256']):r['uid'] for r in csv.DictReader(fp)}
    from hashlib import sha256
    a,b = np.triu_indices(100,k=1)
    for m in MODELS:
        path = EXT/'inputs'/('hazy'+m+'.parquet')
        verify(path,src[path.name][1])
        table = pq.ParquetFile(path).read(columns=['instruction','answer_correct']+KEYS,use_threads=False)
        y = np.array(table.column('answer_correct').to_pylist(),dtype=np.int8)
        idx = [ids[m,sha256(p.encode()).hexdigest()] for p in table.column('instruction').to_pylist()]
        ref = np.array([by_key.pop((m,uid)) for uid in idx])
        for j,key in enumerate(KEYS):
            s = np.array(table.column(key).to_pylist())
            sa,sb = s[:,a],s[:,b]
            ballot = np.where(sa>sb,2*y[:,a],np.where(sb>sa,2*y[:,b],y[:,a]+y[:,b]))
            ensure(np.array_equal(ballot.sum(axis=1),ref[:,j]),key)
    ensure(not by_key,'not all projections matched')
    print('PASS 1000 x 19 x 4950 pair choices matched all compact projections')

if __name__=='__main__':
    crosscheck()
