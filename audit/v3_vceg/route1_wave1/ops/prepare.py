"""Construct allowlisted T1 payload. Never traverse any full panel."""
import sys,pathlib,json,hashlib
from pathlib import Path
W=Path(__file__).resolve().parents[1];P=W.parent/'route1_preflight'
sys.path.insert(0,str(P/'experiment'))
from package import bundle
from gate import get,store,sha
stage=sys.argv[1];stage_root=W/'results'/stage
assert stage in ['teach','probe','remaining']
assert sha((W/'protocol/v1.sha256').read_bytes())=='c8db5bec5cc5ff146530a15f9be1cf7a6fa1f6bf4e091bd9db491c768dcea966'
for line in (W/'protocol/v1.sha256').read_text().splitlines():
 z,n=line.split('  ')
 assert sha((W/n).read_bytes())==z,n
assert get(W/'logs/t1_weightcheck.log')['verified_files']==7
for b,v in get(W/'inventory/dev64.json').items():
 assert b in ['b%02d'%i for i in range(8)]
 for k,d in v.items():assert sha((P/'frozen/discovery'/b/(k+'.json')).read_bytes())==d
sig=bundle(stage,stage_root,W/'results/teach' if stage!='teach'else None,W/'results/probe'if stage=='remaining'else None)
cfg=get(stage_root/'stage.json')
assert cfg['ceiling_seconds']+cfg['spent']<=2100
store(stage_root/'RELEASE.json',dict(bundle=sig,stage=stage,prior_gpu_seconds=cfg['spent'],teach_sealed=stage!='teach',probe_passed=stage=='remaining',authorized=True,preflight='CLEARED',scope='T1 discovery only under explicit PI parallel amendment. Judges NOT cleared.',amendment=sha((W/'protocol/v1.sha256').read_bytes())))
print(stage,sig,cfg['ceiling_seconds'])
