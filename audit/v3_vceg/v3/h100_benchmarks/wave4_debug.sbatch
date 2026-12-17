#!/bin/bash
#SBATCH -A default
#SBATCH -p debug
#SBATCH --qos=debug_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=00:25:00
#SBATCH --export=NONE
#SBATCH -J vceg-diag12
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
export PIP_CONFIG_FILE=/dev/null PIP_DISABLE_PIP_VERSION_CHECK=1
export TMPDIR="$PWD/outputs/install_tmp"
mkdir -p "$TMPDIR"
export PYTHONPATH="$PWD/src"
export WAVE4_DIAGNOSTIC=1 WAVE3_BLIND_COMPILER=Qwen2.5-7B-Instruct
.venv-vllm/bin/python -Bu src/h100_benchmarks/wave4_surface_smoke.py
.venv-vllm/bin/python -Bu src/h100_benchmarks/wave3_diagnostic.py
# Collect a bounded historical timing trace after the scored GPU process exits.
# Do not run the optional replay if the diagnostic used the available wall time.
if (( SECONDS < 1250 )) && ! compgen -G "outputs/wave3-diagnostics/*/legacy-first-call.exit" >/dev/null; then
  dest="outputs/wave3-diagnostics/$SLURM_JOB_ID"
  if timeout -k 5s 150s .venv-vllm/bin/python -Bu src/h100_benchmarks/wave4_legacy_probe.py >"$dest/legacy-first-call.log" 2>&1; then result=0; else result=$?; fi
  printf '%s\n' "$result" >"$dest/legacy-first-call.exit"
fi
