"""Inventory the local readable release, never traverse or open either container."""
import json,hashlib,sys
from pathlib import Path
base=Path(__file__).resolve().parent
ls=['../MERGED_ROUTE1_MASTER_PLAN.md','BOUNDARY.md','EVIDENCE_MATRIX.md','reproduce.sh','archive_once.py','audit_bridge.py','extract_local.py','planning.py','safe_replay.py','derived_inputs.json','seal.py','relocate_check.py','pack_readable.py']+['logs/'+q+'.json' for q in ('archive','bridge','planning','replay','report_sources')]
ls+=['gain_validation_v4/'+q for q in json.loads((base/'logs/archive.json').read_text())['regular']]
out=''
for q in sorted(ls):
 path=base/q
 assert not path.is_symlink() and path.is_file() and path.suffix not in ('.zip','.bundle','.parquet')
 out+=hashlib.sha256(path.read_bytes()).hexdigest()+'  '+q+'\n'
f=base/'SHA256SUMS'
if f.exists() and sys.argv[1:]!=['--refresh']:assert f.read_text()==out
else:f.write_text(out)
print('sha256',len(ls),hashlib.sha256(out.encode()).hexdigest())
