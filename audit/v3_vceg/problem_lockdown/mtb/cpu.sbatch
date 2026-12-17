#!/bin/bash
#SBATCH --job-name=lock_rm
#SBATCH --partition=cpu
#SBATCH --qos=cpu_queue
#SBATCH --ntasks=1
#SBATCH --nodes=1
#SBATCH --cpus-per-task=24
#SBATCH --mem=32000M
#SBATCH --time=00:24:00
#SBATCH --output=logs/%j.out
#SBATCH --error=logs/%j.err
#SBATCH --export=NONE
#SBATCH --no-requeue
set -euo pipefail
source code/env.sh
export CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=24 MKL_NUM_THREADS=24
export XDG_CACHE_HOME="$PWD/cache/cpu"
sha256sum --check --quiet mtb.sha
exec "$ROOT/.venv/bin/python" -Bu mtb/run.py
