#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")/../../../.."
P=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
sock="$HOME/.ssh/${SSH_SOCKET:?}"
sshcmd="ssh -F /dev/null -S $sock -o ControlMaster=no -o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ProxyCommand=false"
$sshcmd -O check "$host"
common=(-rtv --checksum -e "$sshcmd" --exclude='.local-config*' --exclude='.git/' --exclude='.venv/' --exclude='__pycache__/' --exclude='.DS_Store' --exclude='outputs/' --exclude='logs/' --exclude='models/')
code=("${common[@]}" --exclude='data/')
if [[ ${1:-} == --harness-only ]]; then
  rsync "${code[@]}" --include='*.py' --include='*.sbatch' --include='*.sh' --exclude='*' audit/v3_vceg/v3/h100_benchmarks/ "$host:$P/src/h100_benchmarks/"
  exit 0
fi
python3 -B - <<'CHECK'
import hashlib,json
from pathlib import Path
manifest=json.loads(Path("audit/v3_vceg/v3/h100_benchmarks/source_sha256.json").read_bytes())
for name,digest in manifest.items():
    if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest:
        raise SystemExit("Source changed since Wave 1 verification: "+name)
CHECK
$sshcmd "$host" "mkdir -p $P/data/{LongTutor,MathTutorBench,mathtutorbench} $P/src/{formal_v3,gate1_v3,epistemic_v3,h100_benchmarks}"
for part in formal_v3 gate1_v3 epistemic_v3; do
  rsync "${code[@]}" audit/v3_vceg/v3/"$part"/*.py "$host:$P/src/$part/"
done
rsync "${code[@]}" audit/v3_vceg/v3/__init__.py "$host:$P/src/"
rsync "${code[@]}" --exclude='*.md' --exclude='*.log' --exclude='clear-source.zip' --exclude='wave1_inventory.json' audit/v3_vceg/v3/h100_benchmarks/ "$host:$P/src/h100_benchmarks/"
rsync "${common[@]}" third_party/LongTutor/data/ "$host:$P/data/LongTutor/"
rsync "${common[@]}" third_party/MathTutorBench/ "$host:$P/data/MathTutorBench/"
rsync "${common[@]}" audit/mathtutorbench/data/ "$host:$P/data/mathtutorbench/"
$sshcmd "$host" "mkdir -p $P/src/longtutor_scripts $P/src/audit/v3_vceg/formal"
rsync "${code[@]}" audit/v3_vceg/formal/*.py "$host:$P/src/audit/v3_vceg/formal/"
rsync "${code[@]}" audit/v3_vceg/v3/gate1_v3/protocol_v3.json "$host:$P/src/gate1_v3/"
rsync "${code[@]}" third_party/LongTutor/scripts/{gpt_memory_diagnose,compute_history_stats,eval_ai_tutor,compute_ai_tutor_eval_metrics}.py "$host:$P/src/longtutor_scripts/"
$sshcmd "$host" "mkdir -p $P/src/p1_public_adapter $P/src/audit/v3_vceg/v3"
rsync "${code[@]}" audit/v3_vceg/v3/p1_supply_24/{p1_context,p1_arms}.py "$host:$P/src/p1_public_adapter/"
for part in formal_v3 gate1_v3 epistemic_v3; do
  $sshcmd "$host" "cd $P/src/audit/v3_vceg/v3 && { test -L $part || ln -s ../../../$part $part; }"
done
$sshcmd "$host" "mkdir -p $P/src/audit/v2_certify/verifiers $P/src/audit/v3_vceg/{epistemic,gate1_stage1_v2}"
rsync "${code[@]}" audit/v2_certify/verifiers/*.py "$host:$P/src/audit/v2_certify/verifiers/"
rsync "${code[@]}" audit/v3_vceg/epistemic/*.py "$host:$P/src/audit/v3_vceg/epistemic/"
rsync "${code[@]}" audit/v3_vceg/gate1_stage1_v2/{arms,formal_generation}.py "$host:$P/src/audit/v3_vceg/gate1_stage1_v2/"
