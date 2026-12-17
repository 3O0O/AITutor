#!/bin/bash
# Only v4 allow-listed projections, aggregate labels and anonymous H/M/W. No external inputs.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export TMPDIR="$PWD" OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
P=$(command -v "${PYTHON:-python3}")
"$P" -IB - "$@" <<'PY'
import hashlib,json,sys
from pathlib import Path
assert sys.argv[1:] in ([],['--standalone'])
h=Path('logs/archive.json')
assert h.is_file() and not h.is_symlink()
meta=json.loads(h.read_text())
root=Path.cwd()
known=set()
for line in Path('SHA256SUMS').read_text().splitlines():
 sha,name=line.split('  ',1)
 assert name not in known
 known.add(name)
 if name=='../MERGED_ROUTE1_MASTER_PLAN.md':
  if sys.argv[1:]:continue
  assert not Path(name).is_symlink()
 else:
  f=Path(name)
  assert not f.is_absolute() and '..' not in f.parts and (root/f).resolve()==root/f
  if f.parts[0]=='gain_validation_v4':assert str(f.relative_to('gain_validation_v4')) in meta['regular']
  assert f.suffix not in ('.bundle','.zip','.parquet')
 assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==sha,name
assert all(('gain_validation_v4/'+n)in known for n in meta['regular'])
assert {'logs/replay.json','logs/bridge.json','logs/planning.json','logs/archive.json','audit_bridge.py','safe_replay.py','planning.py'}<=known
print('SHA256 OK:',len(known)-bool(sys.argv[1:]),'readable files. No delivery container contents accessed.')
PY
"$P" -IB safe_replay.py
"$P" -IB audit_bridge.py
"$P" -IB planning.py
