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
#SBATCH --job-name=story3-d3_cost_parity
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

# Optional positional arguments are split, input, evaluation student, extra flags.
split=${1:-development_e3b_6}
[[ "$split" == development_e3b_6 || "$split" == E3_holdout ]] || exit 64
input=${2:-"$ONLINE/$split.jsonl"}
student=${3:-Qwen2.5-7B-Instruct}
[[ "$student" == Qwen2.5-7B-Instruct || "$student" == Llama-3.1-8B-Instruct ]] || exit 64
"$PY" -B "$BIN/run_d3_cost_parity.py" --split "$split" --input-file "$input" \
    --student-model "$student" --out-dir "$OUT/d3_v2/$split/$student" --resume "${@:4}"
