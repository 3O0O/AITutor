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
#SBATCH --job-name=story3-d1_stage1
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

# v2 only. Fourth argument selects the evaluation split, defaulting to the reserve.
split=${4:-faithfulness_reserve_30}
[[ "$split" == faithfulness_reserve_30 || "$split" == faithfulness_gate_30 ]] || exit 64
version_out="$OUT/d1_v2/$split"
key_file=${1:-"$ROOT/offline/faithfulness_answers.jsonl"}
mini_file=${2:-"$ONLINE/development.jsonl"}
dev_key=()
if [[ -n "${3:-}" ]]; then dev_key=(--development-answer-key-file "$3"); fi
entry="$BIN/run_d1_faithfulness_and_mini_e1.py"
"$PY" -B "$entry" faithfulness --resume --development-file "$ONLINE/development_student.jsonl" \
    --gate-file "$ONLINE/$split.jsonl" --gate-split "$split" --answer-key-file "$key_file" \
    --out-dir "$version_out/faithfulness" "${dev_key[@]}"
"$PY" -B "$entry" mini_e1 --resume --input-file "$mini_file" --out-dir "$version_out/mini_e1"
