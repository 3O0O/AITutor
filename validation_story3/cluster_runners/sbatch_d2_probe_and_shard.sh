#!/bin/bash
#SBATCH --account=default
#SBATCH --partition=debug
#SBATCH --qos=debug_normal
#SBATCH --gres=gpu:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=04:00:00
#SBATCH --no-requeue
#SBATCH --export=NONE
#SBATCH --job-name=story3-d2_probe_and_shard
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
"$PY" -B "$BIN/gpu_uuid_monitor.py" --mig > "$JOB/gpu.jsonl" &
monitor=$!
cleanup_monitor() {
    kill "$monitor" 2>/dev/null || true
    wait "$monitor" 2>/dev/null || true
}
trap cleanup_monitor EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

# No arguments runs only the two-family probe. Supply mode, file, shard name, extra flags.
entry="$BIN/run_d2_rollouts.py"
mode=${1:-probe}
if [[ "$mode" == probe ]]; then
    "$PY" -B "$entry" probe --input-file "${2:-$ONLINE/development_e3b_6.jsonl}" --out-dir "$OUT/d2/probe" --resume
    exit 0
fi
[[ "$mode" == e1p || "$mode" == e3a_bridge ]] || exit 64
file=${2:?shard JSONL required}
name=${3:?shard name required}
[[ "$name" =~ ^[A-Za-z0-9_-]+$ ]] || exit 64
shift 3
student=(--student-manifest "$OUT/d1_v2/faithfulness_reserve_30/faithfulness/faithfulness_metrics.json")
for arg in "$@"; do
    if [[ "$arg" == --degraded-rule-student ]]; then student=(); fi
done
"$PY" -B "$entry" "$mode" --input-file "$file" --out-dir "$OUT/d2/$mode/$name" --resume "${student[@]}" "$@"
