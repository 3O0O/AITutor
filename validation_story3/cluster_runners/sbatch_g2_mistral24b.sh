#!/bin/bash
#SBATCH --account=default
#SBATCH --partition=gpu
#SBATCH --qos=gpu_normal
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=00:59:00
#SBATCH --no-requeue
#SBATCH --export=NONE
#SBATCH --job-name=story3-g2_mistral24b
#SBATCH --chdir=/path/to/story3-val
#SBATCH --output=/path/to/story3-val/%x-%j.out
#SBATCH --error=/path/to/story3-val/%x-%j.err

set -euo pipefail
umask 077
export PATH=/usr/local/cuda/bin:/usr/bin:/bin TZ=UTC LC_ALL=C PYTHONUTF8=1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 NUMEXPR_NUM_THREADS=4
export TOKENIZERS_PARALLELISM=false PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export HF_HUB_DISABLE_TELEMETRY=1 VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1
# With --export=NONE set this to 1 here for mandatory kernel isolation.
export STORY3_REQUIRE_LANDLOCK="${STORY3_REQUIRE_LANDLOCK:-0}"
unset PYTHONPATH PYTHONHOME
ROOT=/path/to/story3-val
PY=/path/to/venv/bin/python
BIN="$ROOT/cluster_runners"
ONLINE="$ROOT/contract_v1/online_inputs"
OUT="$ROOT/outputs"
JOB="$OUT/telemetry/${SLURM_JOB_ID:?Slurm allocation required}"
export HF_HOME="$JOB/cache" XDG_CACHE_HOME="$JOB/cache" TMPDIR="$JOB/tmp"
mkdir -p "$HF_HOME" "$TMPDIR"
"$PY" -B "$BIN/gpu_uuid_monitor.py" > "$JOB/gpu.jsonl" &
monitor=$!
cleanup_monitor() {
    kill "$monitor" 2>/dev/null || true
    wait "$monitor" 2>/dev/null || true
}
trap cleanup_monitor EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

# Bound allocation below the 60-minute utilization enforcement window.
# Keep the manifest glob quoted. Repeat with the same output path after preemption.
"$PY" -B "$BIN/run_h100_judge_worker.py" --model "Mistral-Small-24B-Instruct-2501" --resume \
    --dev-gate-file "${1:-$ONLINE/development.jsonl}" \
    --manifest-glob "${2:-$ROOT/ready/*.json}" --out-dir "$OUT/judges/Mistral-Small-24B-Instruct-2501"
