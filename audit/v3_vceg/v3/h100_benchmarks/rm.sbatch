#!/bin/bash
#SBATCH -A default
#SBATCH -p gpu
#SBATCH --qos=gpu_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=00:24:00
#SBATCH --export=NONE
#SBATCH -J acl-mtb-rewards
#SBATCH -o ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/logs/%x-%j.out
#SBATCH -e ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/logs/%x-%j.err
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 HF_HOME="$PWD/outputs/hfcache" XDG_CACHE_HOME="$PWD/outputs/cache"
export PYTHONHASHSEED=42
.venv/bin/python -IB src/h100_benchmarks/wave5_provenance.py "$PWD/src/h100_benchmarks" rm "$@"
start=$(date +%s)
for instrument in native lrec; do
    if [[ $instrument == native ]]; then export RM_DEADLINE=$(( start+10*60 )); else export RM_DEADLINE=$(( start+21*60 )); fi
    .venv/bin/python -Bu src/h100_benchmarks/score.py mtb "$1" "$2" --reward "$instrument"
done
.venv/bin/python -Bu src/h100_benchmarks/dual_summary.py "$1" "$2"
