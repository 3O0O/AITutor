#!/bin/bash
#SBATCH --job-name=lock_edu
#SBATCH --partition=debug
#SBATCH --qos=debug_queue
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --nodes=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48000M
#SBATCH --time=00:55:00
#SBATCH --output=logs/%j.out
#SBATCH --error=logs/%j.err
#SBATCH --export=NONE
#SBATCH --no-requeue
set -euo pipefail
source code/env.sh
sha256sum --check --quiet inputs.sha
"$ROOT/.venv-vllm/bin/python" -Bu code/trial.py
"$ROOT/.venv/bin/python" -Bu code/score.py
