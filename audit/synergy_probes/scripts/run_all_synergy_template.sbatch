#!/usr/bin/env bash
# Sanitized Slurm template for running all 4 synergy probes on 2x Ascend 910B (64GB) + host CPU.
# Replace <WORKSPACE_ROOT>, <MODEL_ROOT>, <PARTITION>, <ACCOUNT>, and <VLLM_ASCEND_IMAGE> before use.

#SBATCH --job-name=aitut-syn-2c
#SBATCH --account=<ACCOUNT>
#SBATCH --partition=<PARTITION>
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=ascend:2
#SBATCH --cpus-per-task=24
#SBATCH --mem=192G
#SBATCH --time=02:00:00
#SBATCH --output=<WORKSPACE_ROOT>/logs/%x-%j.out

set -euo pipefail

ROOT="${WORKSPACE_ROOT:-<WORKSPACE_ROOT>}"
MODEL_ROOT="${MODEL_ROOT:-<MODEL_ROOT>}"
IMAGE="${VLLM_ASCEND_IMAGE:-quay.io/ascend/vllm-ascend:v0.23.0}"

mkdir -p "$ROOT/logs" "$ROOT/results/probe1" "$ROOT/results/probe2" "$ROOT/results/probe3a_pymeta" "$ROOT/results/probe3b_longtutor"

# 1. Probe 3A (Candidate B PyMETA sandbox replay) on host CPU in background (0 NPU)
python3 -B "$ROOT/scripts/probe3a_pymeta_sandbox.py" \
  "$ROOT/data/pymeta" "$ROOT/results/probe3a_pymeta" 12 \
  > "$ROOT/logs/probe3a_pymeta_${SLURM_JOB_ID:-local}.log" 2>&1 &
PID_P3A=$!

CNAME="aitut_syn_${SLURM_JOB_ID:-local}"
trap 'docker rm -f "$CNAME" >/dev/null 2>&1 || true; kill "$PID_P3A" >/dev/null 2>&1 || true' EXIT TERM INT

# 2. NPU probes sequentially inside container (2x 910B)
docker run --rm --name "$CNAME" --ipc=host --shm-size=64g \
    -e ASCEND_VISIBLE_DEVICES="${ASCEND_VISIBLE_DEVICES:-0,1}" \
    -e HF_HUB_OFFLINE=1 \
    -e TOKENIZERS_PARALLELISM=false \
    -v "$ROOT:/ws" \
    -v "$MODEL_ROOT/Qwen3-32B:/models/qwen3_32b:ro" \
    -v "$MODEL_ROOT/Llama-3.1-8B-Instruct:/models/llama31_8b:ro" \
    -v "$MODEL_ROOT/Qwen2.5-7B-Instruct:/models/qwen25_7b:ro" \
    -v "$MODEL_ROOT/Qwen2.5-Coder-14B-Instruct:/models/coder14b:ro" \
    "$IMAGE" \
    bash -lc "
      set -euo pipefail
      python3 -B /ws/scripts/probe1_capcal_hir_judge.py \
        --model /models/llama31_8b --model-name llama31_8b --tp 1 \
        --stepverify /ws/data/stepverify/train.json \
        --bridge-parquet /ws/data/rm_pref/bridge_test.json \
        --out-dir /ws/results/probe1

      python3 -B /ws/scripts/probe1_capcal_hir_judge.py \
        --model /models/qwen25_7b --model-name qwen25_7b --tp 1 \
        --stepverify /ws/data/stepverify/train.json \
        --bridge-parquet /ws/data/rm_pref/bridge_test.json \
        --out-dir /ws/results/probe1

      python3 -B /ws/scripts/probe1_capcal_hir_judge.py \
        --model /models/qwen3_32b --model-name qwen3_32b --tp 2 \
        --stepverify /ws/data/stepverify/train.json \
        --bridge-parquet /ws/data/rm_pref/bridge_test.json \
        --out-dir /ws/results/probe1

      python3 -B /ws/scripts/probe2_edu_stopping_progfeed.py \
        --model /models/coder14b --model-name qwen25_coder_14b --tp 2 \
        --prog-csv /ws/data/progFeed-dataset-public/all_submissions_consolidated.csv \
        --out-dir /ws/results/probe2

      python3 -B /ws/scripts/probe2_edu_stopping_progfeed.py \
        --model /models/qwen25_7b --model-name qwen25_7b --tp 1 \
        --prog-csv /ws/data/progFeed-dataset-public/all_submissions_consolidated.csv \
        --out-dir /ws/results/probe2

      python3 -B /ws/scripts/probe3b_longtutor_costeer.py \
        --model /models/qwen25_7b \
        --lt-dir /ws/data/LongTutor \
        --out-dir /ws/results/probe3b_longtutor \
        --n-samples 60
    "

wait "$PID_P3A"
