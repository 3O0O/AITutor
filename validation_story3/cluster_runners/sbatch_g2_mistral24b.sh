#!/bin/bash
#SBATCH --export=NONE
#SBATCH --no-requeue
# CPU-only qualification. For sbatch, submit from cluster_runners with Python 3.10+ on PATH.
set -euo pipefail
umask 077
if [[ "${1:-}" != --mock-backend ]]; then
    echo "Synthetic fixtures only. Phase 2A NPU and measurement calibration required for real runs." >&2
    exit 64
fi
has_manifest=false
for arg in "$@"; do
    case "$arg" in
        --companion-manifest|--companion-manifest=*) has_manifest=true ;;
    esac
done
if [[ "$has_manifest" != true ]]; then
    echo "Supply --companion-manifest for the synthetic DEV16 input." >&2
    exit 64
fi
export STORY3_REQUIRE_LANDLOCK=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
bin="${SLURM_SUBMIT_DIR:-$(cd "$(dirname "$0")" && pwd)}"
exec "${PYTHON:-python3}" -B "$bin/run_h100_judge_worker.py" --model Mistral-Small-24B-Instruct-2501 "$@"
