#!/bin/bash
#SBATCH --partition=gpu
#SBATCH --qos=gpu_queue
#SBATCH --nodes=1
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=10:30:00
#SBATCH --no-requeue
#SBATCH --export=NONE
#SBATCH --job-name=opt1-disentangle-live
#SBATCH --chdir=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
#SBATCH --output=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/option1-runs/disentangle_live/slurm-%j.stdout
#SBATCH --error=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/option1-runs/disentangle_live/slurm-%j.stderr
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
source option1-code/disentangle_live/offline.sh
mkdir "$LIVE/started"
sha256sum --quiet -c "$LIVE/submission/pins.sha256"
sha256sum --quiet -c "$LIVE/frozen.sha256"
exec .venv/bin/python -Bu option1-code/disentangle_live/watch.py
