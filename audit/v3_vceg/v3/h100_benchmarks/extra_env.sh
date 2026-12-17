#!/bin/bash
# Called inside the debug allocation after the cached Qwen and solver canary.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
source src/h100_benchmarks/bootstrap.sh
shared=${CLUSTER_DATA_ROOT:?}/projects/local_project/.venv/lib/python3.10/site-packages
export PYTHONPATH="$PWD/src"
# Install the isolated vLLM environment while the GPU runs the base/Omni
# checks. Each stage preserves its own traceback and exit status.
vllm_stage() {
  test -f data/vllm-wheels/.complete
  project_venv .venv-vllm
  printf '%s\n%s\n' "$PWD/.venv/lib/python3.10/site-packages" "$shared" >.venv-vllm/lib/python3.10/site-packages/shared.pth
  .venv-vllm/bin/python -m pip --isolated install --no-cache-dir --no-index --find-links data/vllm-wheels 'vllm==0.8.5.post1' 'transformers==4.51.3'
  .venv-vllm/bin/python -B - <<'CHECK'
import json,os,torch,vllm,vllm._C
from pathlib import Path
assert torch.cuda.is_available() and vllm.__version__ == '0.8.5.post1'
values=dict(job=os. environ['SLURM_JOB_ID'], vllm=vllm.__version__,torch=torch.__version__,gpu=torch.cuda.get_device_name())
Path("outputs/vllm-canary.json").write_text(json.dumps(values,indent=2))
print(values)
CHECK
}

omni_stage() {
project_venv .venv-omni
printf '%s\n%s\n' "$PWD/.venv/lib/python3.10/site-packages" "$shared" >.venv-omni/lib/python3.10/site-packages/shared.pth
.venv-omni/bin/python -m pip --isolated install --no-cache-dir --no-index --find-links data/omni-wheels --ignore-installed transformers
.venv-omni/bin/python -m pip --isolated install --no-cache-dir --no-index --no-deps --find-links data/omni-wheels pillow torchvision==0.21.0
.venv-omni/bin/python -Bu src/h100_benchmarks/check_omni.py
}

vllm_stage >"logs/vllm-canary-$SLURM_JOB_ID.log" 2>&1 &
vllm_pid=$!
status=0
# Run stages in strict child shells, so an earlier pip error cannot be hidden.
export -f project_venv omni_stage
export shared
.venv/bin/python -Bu src/h100_benchmarks/dialogue_canary.py || status=1
/bin/bash -eu -o pipefail -c omni_stage || status=1
wait "$vllm_pid" || status=1
tail -6 "logs/vllm-canary-$SLURM_JOB_ID.log"
exit "$status"
