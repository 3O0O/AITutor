#!/bin/bash
# Local only. Never dispatches work or calls inventory collector scripts.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd "$(dirname "$0")"
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 TOKENIZERS_PARALLELISM=false PYTHONHASHSEED=0
py="${ROUTE1_PYTHON:-python3}"
runtime=${HOME:?}/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3
if [[ -x "$runtime" && -z "${ROUTE1_PYTHON:-}" ]]; then py="$runtime"; fi
run_local_check() { "$py" -B "$@"; }
run_local_check tools/manifest.py
run_local_check tools/inventory.py
run_local_check tools/freeze_v0.py
run_local_check tools/freeze_pre.py
run_local_check tools/cross_pre.py
run_local_check tools/freeze_math.py
run_local_check tools/cross.py
run_local_check tools/interfaces.py
run_local_check tools/freeze_truth.py
run_local_check tools/endcheck.py
run_local_check tools/token_audit.py
run_local_check tools/contracts.py
run_local_check experiment/test_offline.py
run_local_check experiment/test_guards.py
run_local_check tools/manifest.py
printf '%s\n' 'Stage-0 offline verification complete. Release remains HOLD.'
