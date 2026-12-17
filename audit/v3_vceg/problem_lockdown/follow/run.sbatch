#!/bin/bash
#SBATCH --job-name=lock_follow
#SBATCH --partition=debug
#SBATCH --qos=debug_queue
#SBATCH --gres=gpu:1
#SBATCH --ntasks=1
#SBATCH --nodes=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48000M
#SBATCH --time=00:20:00
#SBATCH --output=logs/%j.out
#SBATCH --error=logs/%j.err
#SBATCH --export=NONE
#SBATCH --no-requeue
set -euo pipefail
source code/env.sh
sha256sum --check --quiet inputs.sha follow.sha
"$ROOT/.venv-vllm/bin/python" -Bu follow/generate.py
"$ROOT/.venv/bin/python" -Bu follow/grade.py
