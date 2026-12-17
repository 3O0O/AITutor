#!/bin/bash
#SBATCH --partition=gpu
#SBATCH --qos=gpu_queue
#SBATCH --gres=gpu:nvidia_h100_80gb_hbm3:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=65536M
#SBATCH --time=05:00:00
#SBATCH --deadline=2026-12-18T22:00:00
#SBATCH --no-requeue
#SBATCH --export=NONE
#SBATCH --job-name=opt1-s1-screen-v2
#SBATCH --chdir=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
#SBATCH --output=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/option1-runs/stage1_wave1_v2/slurm-%j.stdout
#SBATCH --error=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg/option1-runs/stage1_wave1_v2/slurm-%j.stderr
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
source option1-code/wave1_v2/offline.sh
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
sha256sum -c "$WAVE1/frozen.sha256" --quiet
mkdir "$WAVE1/started"
exec "$PWD/.venv/bin/python" -Bu option1-code/wave1_v2/watchdog.py
