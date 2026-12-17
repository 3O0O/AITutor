import json,hashlib
from pathlib import Path
d=Path('option1-runs')
r=json.loads((d/'disentangle_live/summary/sources.json').read_bytes())
out={}
for key,name,ix,cache,summ in [('115424C','check_live_eduardo','check_indices','guides','guide'),('115721C','disentangle_live','indices','guides_14b','guide'),('115721S','disentangle_live','s_indices','guides_7b','self_prep')]:
    known=set(r[ix])
    raw=(d/name/(cache+'.json')).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==json.loads((d/name/('summary/'+summ+'.json')).read_bytes())['cache_sha256']
    e=json.loads(raw)
    assert set(map(int,e))>=known and len(e)==len(known)+(4 if key=="115424C" else 0)
    out[key]={i:dict(slots=len(e[str(i)]['replaced_slots']),disagree='disagreement' in e[str(i)]['issues'],tokens=e[str(i)]['tokens']) for i in sorted(known)}
print(json.dumps(out))
