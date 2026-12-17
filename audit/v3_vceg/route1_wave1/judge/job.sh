#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
[[ "$(pwd -P)" == ${CLUSTER_DATA_ROOT:?}/projects/acl-route1-t1-20261217/j* ]]
[[ -n "$SLURM_JOB_ID" && ! -e outputs ]]
/usr/bin/sha256sum --quiet -c stage.sha256
/usr/bin/python3 -IBS - <<'PY'
import sys,json,pathlib
p=pathlib.Path
allowed={x.split('  ',1)[1]for x in p('stage.sha256').read_text().splitlines()}|{'stage.sha256'}
assert all(not t.is_symlink() and (t.is_dir()or str(t) in allowed or str(t).startswith('gate-'))for t in p('.').rglob('*'))
assert not any('key' in n or 'alpha' in n or 'beta' in n for n in allowed)
assert len(list(p('items').glob('*.json')))==24
PY
source env.sh
unset PYTHONOPTIMIZE
mkdir outputs
export PYTHONUNBUFFERED=1
export HF_HUB_DISABLE_PROGRESS_BARS=1
VENV="$ROOT/.venv-vllm/bin/python"
"$VENV" -B modelrun.py
/usr/bin/python3 -IBS - "$SLURM_JOB_ID" <<'PY'
from pathlib import Path
import hashlib,json,sys
with open('run_record.json','x')as f:
 json.dump(dict(job=sys.argv[1],stage=Path.cwd().name,bundle=hashlib.sha256(Path('stage.sha256').read_bytes()).hexdigest()),f)
PY
sha256sum outputs/*.json run_record.json >results.sha256
sha256sum --quiet -c results.sha256
