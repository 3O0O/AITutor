#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
source option1-code/wave1/offline.sh
w=option1-code/wave1
r=option1-runs/stage1_wave1
test "$(hostname -s)" = ${CLUSTER_HOST:?}
test ! -e "$r"/job.id
test ! -e "$r"/started
test ! -e "$r"/submission
test ! -e "$r"/complete
test -z "$(squeue -u "$USER" -h -o '%i')"
limit=$(sacctmgr -nP show qos gpu_queue format=Name,MaxJobsPU,MaxTRESPU,MaxWall)
test "$limit" = 'gpu_queue|3|gres/gpu=4|3-00:00:00'
test -z "$(sacct -S 2026-12-15 --name=opt1-s1-screen -u "$USER" -nP --format=JobIDRaw)"
.venv/bin/python -B -c 'import json,os,pathlib; p=pathlib.Path(os. environ["WAVE1"]); f=json.loads((p/"summary/preflight.json").read_text()); assert f["passed"] and f["tests"]==len(f["cases"]) and f["tests"]>=60'
sha256sum --quiet -c "$r/frozen.sha256"
bash -n "$w/screen.sbatch"
test "$(date -d "$(sed -n 's/^#SBATCH --deadline=//p' "$w/screen.sbatch")" +%s)" -gt "$(($(date +%s)+18000))"
mkdir "$r/submission"
printf '%s\n' "$limit" > "$r/submission/qos"
id=$(sbatch --parsable "$w/screen.sbatch")
id=$(printf '%s' "$id" | cut -d';' -f1)
[[ "$id" =~ ^[0-9]+$ ]]
printf '%s\n' "$id" | tee "$r/job.id"
/usr/local/bin/scontrol show job -o "$id" > "$r/submission/job.control"
squeue -j "$id" -h -o '%i|%j|%T|%r|%S'
