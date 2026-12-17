#!/bin/bash
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=6000M
#SBATCH --time=00:03:00
#SBATCH --partition=cpu
#SBATCH --qos=cpu_queue
#SBATCH --export=NONE
#SBATCH --output=%j.out
#SBATCH --error=%j.err
#SBATCH --no-requeue
#SBATCH --job-name=calcheck
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
export ROOT=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
export PATH=/usr/local/bin:/usr/bin:/bin
export LC_ALL=C.UTF-8 TZ=Asia/Shanghai PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export HOME="$PWD" TMPDIR="$PWD" CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1
sha256sum -c --quiet sealed.sha
for tag in H7 E1 E3;do
 dir=easy
 if [ "$tag" = H7 ];then dir=hard;fi
 mkdir "$tag"
 (cd "$tag"
 ln -s "../../$dir/inputs" inputs
 ln -s "../../$dir/exams" exams
 mkdir results
 for ft in final cold;do ln -s "../../../$dir/results/$tag.$ft.json" "results/$tag.$ft.json";done
 "$ROOT/.venv/bin/python" -Bu "../../$dir/code/grade.py" "$tag" "$dir"
 cmp "results/$tag.score.json" "../../$dir/results/$tag.score.json"
 echo "identical $tag")
done
sha256sum -c --quiet sealed.sha
echo 'regrade complete'
