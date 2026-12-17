#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
[[ "$PWD" =~ ^${CLUSTER_DATA_ROOT:?}/projects/acl-route1-confirm192-20261217/[te][0-9]+$ && -n "$SLURM_JOB_ID" && ! -e outputs ]]
/usr/bin/sha256sum --quiet -c stage.sha256
STAGE=$(basename "$PWD")
source env.sh
unset PYTHONOPTIMIZE
export ROUTE1_APPROVED=YES
mkdir outputs
if [[ "$STAGE" == t* ]];then
    "$ROOT/.venv-vllm/bin/python" -Bu worker.py cold
    "$ROOT/.venv-vllm/bin/python" -Bu worker.py A
    "$ROOT/.venv-omni/bin/python" -Bu worker.py B
    "$ROOT/.venv-vllm/bin/python" -Bu worker.py room
else
    "$ROOT/.venv-vllm/bin/python" -Bu worker.py exam
fi
/usr/bin/python3 -IBS - "$STAGE" "$SLURM_JOB_ID" <<'RUN'
import sys,hashlib,json,pathlib
with open('run_record.json','x') as f:
 json.dump(dict(stage=sys.argv[1],job=sys.argv[2],bundle=hashlib.sha256(pathlib.Path('stage.sha256').read_bytes()).hexdigest()),f)
RUN
find outputs -type f -name '*.json' -print0 | sort -z | xargs -0 sha256sum > results.sha256
sha256sum run_record.json >> results.sha256
if [[ "$STAGE" == e0 ]]; then sha256sum probe_metrics.json >> results.sha256; fi
sha256sum --quiet -c results.sha256
echo SEALED "$STAGE"

