#!/bin/bash
# Run the historical wave selection and this candidate without publishing any build.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR=/private/tmp
export PYTHONPATH="$PWD/../../..:$PWD/h100_benchmarks"
"$PWD/.venv/bin/pytest" -p no:cacheprovider -q formal_v3/tests epistemic_v3/tests \
  gate1_v3/tests p2_factorial/tests h100_benchmarks/test_wave{5,6,7,9,10,11,12,13,14,15,16,17}_candidate.py \
  h100_benchmarks/wave18_candidate
