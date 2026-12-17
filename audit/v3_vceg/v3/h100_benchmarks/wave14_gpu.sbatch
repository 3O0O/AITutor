#!/bin/bash
#SBATCH -A default
#SBATCH -p gpu
#SBATCH --qos=gpu_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=00:25:00
#SBATCH --export=NONE
#SBATCH -J vceg-wave14
#SBATCH -o ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/logs/%x-%j.out
#SBATCH -e ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/logs/%x-%j.err
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
umask 077
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export PYTHONHASHSEED=42 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 TOKENIZERS_PARALLELISM=false
export HF_HOME="$PWD/outputs/hfcache" XDG_CACHE_HOME="$PWD/outputs/cache" PYTHONPATH="$PWD/src"
export WAVE4_DIAGNOSTIC=1 WAVE3_BLIND_COMPILER=Qwen2.5-Math-7B-Instruct
[[ $1 == 69451c05f490933704cae86e2438dd69cc11790e1966aa49e8dfa77c943d2bd0 ]]
release="$PWD/src/wave5-releases/$1"
(cd "$release" && sha256sum -c SHA256SUMS >/dev/null)
exec .venv-vllm/bin/python -Bu "$PWD/src/h100_benchmarks/wave14_observe.py" "$release"
