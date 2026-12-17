set -euo pipefail
umask 077
export WAVE1="$PWD/option1-runs/stage1_wave1_v3b"
export PATH=/usr/local/cuda/bin:/usr/local/bin:/usr/bin:/bin
export LC_ALL=C.UTF-8 TZ=Asia/Shanghai PYTHONHASHSEED=42
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export HF_HOME="$WAVE1/cache/hf" XDG_CACHE_HOME="$WAVE1/cache" TMPDIR="$WAVE1/tmp"
export CUDA_CACHE_PATH="$WAVE1/cache/cuda" TRITON_CACHE_DIR="$WAVE1/cache/triton"
export TORCH_HOME="$WAVE1/cache/torch" TORCH_EXTENSIONS_DIR="$WAVE1/cache/extensions"
export TORCHINDUCTOR_CACHE_DIR="$WAVE1/cache/inductor" MPLCONFIGDIR="$WAVE1/cache/mpl"
mkdir -p "$WAVE1"/{tmp,summary,cache} "$HF_HOME" "$TRITON_CACHE_DIR" "$CUDA_CACHE_PATH"
if [[ -n "${SLURM_JOB_ID:-}" ]]; then
  threads=4
else
  export CUDA_VISIBLE_DEVICES=''
  threads=1
fi
export OMP_NUM_THREADS=$threads MKL_NUM_THREADS=$threads OPENBLAS_NUM_THREADS=$threads NUMEXPR_NUM_THREADS=$threads
