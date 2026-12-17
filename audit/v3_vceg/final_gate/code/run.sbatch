#!/bin/bash
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48000M
#SBATCH --export=NONE
#SBATCH --output=logs/%j.out
#SBATCH --error=logs/%j.err
#SBATCH --no-requeue
#SBATCH --job-name=gate_pair
set -euo pipefail
source code/env.sh
sha256sum -c --quiet frozen.sha
exec "$ROOT/.venv-vllm/bin/python" -Bu code/worker.py "$1"
