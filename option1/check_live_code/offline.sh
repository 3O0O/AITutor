set -euo pipefail
umask 077
export LIVE="$PWD/option1-runs/check_live_eduardo"
export PATH=/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export LC_ALL=C.UTF-8 TZ=Asia/Shanghai PYTHONHASHSEED=42
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export HF_HOME="$LIVE/cache/hf" XDG_CACHE_HOME="$LIVE/cache" TMPDIR="$LIVE/tmp"
export CUDA_CACHE_PATH="$LIVE/cache/cuda" TRITON_CACHE_DIR="$LIVE/cache/triton"
export TORCH_HOME="$LIVE/cache/torch" TORCH_EXTENSIONS_DIR="$LIVE/cache/extensions"
export TORCHINDUCTOR_CACHE_DIR="$LIVE/cache/inductor" MPLCONFIGDIR="$LIVE/cache/mpl"
mkdir -p "$LIVE"/{cache,tmp,summary,checkpoints,groups,public,sealed} "$CUDA_CACHE_PATH" "$HF_HOME" "$TRITON_CACHE_DIR"
if [[ -z "${SLURM_JOB_ID:-}" ]]; then
    export CUDA_VISIBLE_DEVICES=''
fi
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
