#!/bin/bash
#SBATCH --account=default
#SBATCH --partition=gpu
#SBATCH --qos=gpu_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=00:15:00
#SBATCH --export=NONE
#SBATCH --job-name=w18v5b-canary16
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
exec bash launch.sh canary16
