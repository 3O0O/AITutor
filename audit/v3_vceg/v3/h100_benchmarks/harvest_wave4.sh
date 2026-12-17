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
part=$(mktemp "$PWD/.wave4-inventory.XXXXXX")
trap 'rm -f "$part"' EXIT
$transport "$host" "cd $project && python3 -B src/h100_benchmarks/wave4_inventory.py" >"$part"
python3 -B -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["p2"]["job"]=="112590" and r["acct"] and r["databases"]' "$part"
rsync -rtm --checksum -e "$transport" --include='*/' --include='*-metrics.json' --include='cell-rates.json' --include='*canary.json' --include='dual-rm*.json' --include='p2_dual_rm_results.json' --include='wave2-original-prefixes.json' --include='wave3-three-running.json' --include='wave3-vllm-parity.json' --include='/wave3-diagnostics/*/receipt.json' --include='/wave3-diagnostics/*/*-grammar-receipt.json' --include='/wave3-diagnostics/*/parity.json' --include='/wave3-diagnostics/*/grammar-wire-check.json' --include='/wave3-diagnostics/*/??.json' --include='/wave3-diagnostics/*/wave4-receipt.json' --include='/wave3-diagnostics/*/english-smoke.json' --include='/wave3-diagnostics/*/lt??-solver-replay.json' --include='/wave3-diagnostics/*/legacy-first-call.*' --include='/wave3-diagnostics/112863/legacy-harness/tokenizer-probe.log' --include='/wave3-diagnostics/112863/math-compiler/??.json' --exclude='*' "$host:$project/outputs/" outputs/
python3 -B - "$part" <<'CHECK'
import hashlib,json,pathlib,sys
path=pathlib.Path(sys.argv[1])
r=json.loads(path.read_bytes())
local={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in pathlib.Path(".").iterdir() if p.is_file() and p.suffix in (".py",".sh",".sbatch")}
mismatched=[k for k,v in local.items() if r["deployed_files"].get(k)!=v]
r["harness_parity"]={"checked":len(local),"mismatched":sorted(mismatched)}
path.write_text(json.dumps(r,ensure_ascii=False,indent=2))
CHECK
mv "$part" wave4_inventory.json
python3 -B wave4_report.py
