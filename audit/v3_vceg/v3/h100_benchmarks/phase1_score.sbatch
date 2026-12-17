#!/bin/bash
#SBATCH -A default
#SBATCH --partition=gpu
#SBATCH --qos=gpu_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=00:15:00
#SBATCH --export=NONE
#SBATCH -J mtb-prefix919
#SBATCH -o ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/%x-%j.out
#SBATCH -e ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919/%x-%j.err
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
root=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
cd "$root/outputs/mtb/Qwen2.5-7B-Instruct/prefix_audit_919"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHONHASHSEED=42
export HF_HOME="$PWD/hfcache" XDG_CACHE_HOME="$PWD/cache" TMPDIR="$PWD/tmp" CUDA_CACHE_PATH="$PWD/cudacache"
mkdir -p "$HF_HOME" "$XDG_CACHE_HOME" "$TMPDIR" "$CUDA_CACHE_PATH"
unset RM_DEADLINE
sha256sum -c inputs.sha256
"$root/.venv/bin/python" -Bu phase1_score.py score
