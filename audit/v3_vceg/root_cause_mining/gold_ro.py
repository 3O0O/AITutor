# Projection of original answers only, on the three already-exposed live panels.
import json
from pathlib import Path
d=Path('option1-runs')
r=json.loads((d/'disentangle_live/summary/sources.json').read_bytes())
seen=set()
out={}
for name,ix in [('live_fast_eduardo','prior_indices'),('check_live_eduardo','check_indices'),('disentangle_live','indices')]:
    known=set(r[ix])
    assert not known&seen
    seen|=known
    e=json.loads((d/name/'sealed/exam.json').read_bytes())
    assert set(map(int,e))==known
    for i in sorted(known):
        out[i]=str(e[str(i)]['answer'])
assert len(out)==336
print(json.dumps(out))
