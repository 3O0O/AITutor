#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
source src/h100_benchmarks/bootstrap.sh
project_venv .venv
shared=${CLUSTER_DATA_ROOT:?}/projects/local_project/.venv/lib/python3.10/site-packages
echo "$shared" > .venv/lib/python3.10/site-packages/shared.pth
mirror=https://pypi.org/simple/
install=(--no-index --find-links "$PWD/data/wheels")
if curl -q -fsS --max-time 4 -o /dev/null "${mirror}z3-solver/"; then
  install=(--index-url "$mirror" --trusted-host ${CLUSTER_HOST:?} --find-links "$PWD/data/wheels")
fi
.venv/bin/python -m pip --isolated install --no-cache-dir "${install[@]}" z3-solver pyarrow sacrebleu pyyaml
.venv/bin/python -m pip --isolated install --no-index --find-links data/math-wheels "math-verify[antlr4_13_2]"
.venv/bin/python -B src/h100_benchmarks/canary.py
bash src/h100_benchmarks/extra_env.sh
