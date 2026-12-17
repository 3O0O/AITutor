#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --wait ]]; then exec python3 -B watch_wave5.py; fi
if [[ ${WAVE5_HARVEST_LOCKED:-} != 1 ]]; then
  exec python3 -B - <<'LOCK'
import fcntl
import os
import subprocess
with open(".wave5-harvest.lock", "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    run = subprocess.run(["bash", "harvest_wave5.sh"], env=dict(os. environ, WAVE5_HARVEST_LOCKED="1"))
    raise SystemExit(run.returncode)
LOCK
fi
project=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
socket="$HOME/.ssh/${SSH_SOCKET:?}"
transport="ssh -F /dev/null -S $socket -o ControlMaster=no -o BatchMode=yes -o ProxyCommand=false -o ForwardAgent=no -o StrictHostKeyChecking=yes"
$transport -O check "$host" >/dev/null
part=$(mktemp "$PWD/.wave5-inventory.XXXXXX")
trap 'rm -f "$part"' EXIT
$transport "$host" "cd $project && python3 -B src/h100_benchmarks/wave5_inventory.py" >"$part"
rsync -rtm --checksum -e "$transport" --include='*/' --include='*-metrics.json' --include='dual-rm*.json' --include='/wave5-diagnostics/*/*.json' --include='/wave5-provenance/*.json' --exclude='*' "$host:$project/outputs/" outputs/
python3 -B wave5_report.py "$part"
mv "$part" wave5_inventory.json
