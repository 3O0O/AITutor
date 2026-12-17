# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
export ROOT=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
export PATH=/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export LC_ALL=C.UTF-8 TZ=Asia/Shanghai PYTHONHASHSEED=42
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 VLLM_USE_V1=0 VLLM_WORKER_MULTIPROC_METHOD=spawn
export XDG_CACHE_HOME="$PWD/$SLURM_JOB_ID/cache" TMPDIR="$PWD/$SLURM_JOB_ID/tmp" HOME="$PWD/$SLURM_JOB_ID/cache"
export HF_HOME="$PWD/$SLURM_JOB_ID/cache/hf" VLLM_CACHE_ROOT="$PWD/$SLURM_JOB_ID/cache/vllm" VLLM_CONFIG_ROOT="$PWD/$SLURM_JOB_ID/cache/config" VLLM_TARGET_DEVICE=cuda
export CUDA_CACHE_PATH="$PWD/$SLURM_JOB_ID/cache/cuda" TRITON_CACHE_DIR="$PWD/$SLURM_JOB_ID/cache/triton"
export TORCH_HOME="$PWD/$SLURM_JOB_ID/cache/torch" TORCH_EXTENSIONS_DIR="$PWD/$SLURM_JOB_ID/cache/extensions"
export TORCHINDUCTOR_CACHE_DIR="$PWD/$SLURM_JOB_ID/cache/inductor" MPLCONFIGDIR="$PWD/$SLURM_JOB_ID/cache/mpl" NUMBA_CACHE_DIR="$PWD/$SLURM_JOB_ID/cache/numba"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
mkdir -p "$CUDA_CACHE_PATH" "$HF_HOME" "$TRITON_CACHE_DIR"

mkdir -p "$TMPDIR"
