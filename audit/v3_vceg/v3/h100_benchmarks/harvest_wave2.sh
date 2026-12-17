#!/bin/bash
# Pull aggregate artifacts and render an atomic, timestamped local snapshot.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
project=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
socket="$HOME/.ssh/${SSH_SOCKET:?}"
transport="ssh -F /dev/null -S $socket -o ControlMaster=no -o BatchMode=yes -o ProxyCommand=false -o ForwardAgent=no -o StrictHostKeyChecking=yes"
$transport -O check "$host" >/dev/null
part=$(mktemp "$PWD/.wave2-inventory.XXXXXX")
trap 'rm -f "$part"' EXIT
$transport "$host" "cd $project && python3 -B src/h100_benchmarks/wave2_inventory.py" >"$part"
python3 -B -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["p2"]["job"]=="112590" and r["acct"] and r["databases"]' "$part"
rsync -rtm --checksum -e "$transport" --include='*/' --include='*-metrics.json' --include='cell-rates.json' --include='*canary.json' --include='dual-rm*.json' --include='p2_dual_rm_results.json' --include='wave2-original-prefixes.json' --include='wave2-three-running.json' --exclude='*' "$host:$project/outputs/" outputs/
mv "$part" wave2_inventory.json
cp wave2_inventory.json "$part"
mv "$part" wave1_inventory.json
python3 -B wave2_report.py
