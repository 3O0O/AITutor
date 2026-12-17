#!/bin/bash
# Run only from the content-addressed release root, including on resume.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
root=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
build=${PWD##*/}
[[ $build =~ ^[a-f0-9]{64}$ && $PWD == "$root/wave18-releases/$build" ]]
printf '%s  SHA256SUMS\n' "$build" | sha256sum -c -
sha256sum -c SHA256SUMS >/dev/null
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export PYTHONHASHSEED=42 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 TOKENIZERS_PARALLELISM=false
export PYTHONPATH="$PWD/src"
module=audit.v3_vceg.v3.h100_benchmarks.wave18_candidate
case "$1" in
    canary16|qwen|tutorrl|score) arm=$1 ;;
    *) exit 2 ;;
esac
run="$root/wave18-runs/$build"
out="$run/$arm"
[[ ! -L "$root/wave18-runs" && ! -L "$run" && ! -L "$out" ]]
# Keep each arm's temporary files, model runtime caches and SQLite journals private.
export HOME="$out/home" HF_HOME="$out/hfcache" XDG_CACHE_HOME="$out/cache" TMPDIR="$out/tmp"
export CUDA_CACHE_PATH="$out/cudacache" HF_HUB_CACHE="$HF_HOME/hub" TORCH_HOME="$XDG_CACHE_HOME/torch"
export TRITON_CACHE_DIR="$XDG_CACHE_HOME/triton" TORCHINDUCTOR_CACHE_DIR="$XDG_CACHE_HOME/inductor"
export SQLITE_TMPDIR="$TMPDIR" TMP="$TMPDIR" TEMP="$TMPDIR"
for dir in "$HOME" "$HF_HOME" "$XDG_CACHE_HOME" "$TMPDIR" "$CUDA_CACHE_PATH" "$HF_HUB_CACHE" \
           "$TORCH_HOME" "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR"; do
    [[ ! -L "$dir" ]]
    mkdir -p "$dir"
done
case "$1" in
    canary16) exec "$root/.venv-vllm/bin/python" -Bu -m "$module.pilot128" --root "$root" --out "$out" --model Qwen2.5-7B-Instruct --canary16 --seconds 840 ;;
    qwen) model=Qwen2.5-7B-Instruct ;;
    tutorrl) model=TutorRL-7B ;;
    score) exec "$root/.venv/bin/python" -Bu -m "$module.evaluate_pilot128" --root "$root" --out "$out" --seconds 840 ;;
    *) exit 2 ;;
esac
exec "$root/.venv-vllm/bin/python" -Bu -m "$module.pilot128" --root "$root" --out "$out" --model "$model" --seconds 3000
