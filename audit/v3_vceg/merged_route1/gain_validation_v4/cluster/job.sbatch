#!/bin/bash
#SBATCH --partition=gpu
#SBATCH --qos=gpu_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=01:30:00
#SBATCH --no-requeue
#SBATCH --export=NONE
#SBATCH --job-name=secsa-gain-v1-5760c7fb
#SBATCH --chdir=${CLUSTER_DATA_ROOT:?}/projects/secsa-gain-validation
#SBATCH --output=${CLUSTER_DATA_ROOT:?}/projects/secsa-gain-validation/logs/%j.out
#SBATCH --error=${CLUSTER_DATA_ROOT:?}/projects/secsa-gain-validation/logs/%j.err
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
export PATH=/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export LC_ALL=C.UTF-8 TZ=Asia/Shanghai PYTHONHASHSEED=42
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export HF_HOME="$PWD/cache/hf" XDG_CACHE_HOME="$PWD/cache" TMPDIR="$PWD/tmp"
export CUDA_CACHE_PATH="$PWD/cache/cuda" TRITON_CACHE_DIR="$PWD/cache/triton"
export TORCH_HOME="$PWD/cache/torch" TORCH_EXTENSIONS_DIR="$PWD/cache/extensions"
export TORCHINDUCTOR_CACHE_DIR="$PWD/cache/inductor" MPLCONFIGDIR="$PWD/cache/mpl"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
[[ "$(pwd -P)" == ${CLUSTER_DATA_ROOT:?}/projects/secsa-gain-validation ]]
[[ "$SLURM_JOB_ID" =~ ^[0-9]+$ && "$(id -un)" == ${CLUSTER_USER:?} ]]
mkdir started
mkdir -p cache tmp "$CUDA_CACHE_PATH" "$HF_HOME" "$TRITON_CACHE_DIR"
sha256sum -c --quiet submission/deployment.sha256
sha256sum -c --quiet deployment.sha256
old=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
assets="$PWD/stage1/assets.sha256"
(cd "$old"; sha256sum -c --quiet "$assets")
exec "$old/.venv/bin/python" -I -B -u cluster/monitor.py
