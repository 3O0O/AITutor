#!/bin/bash
# Run once, from the ${CLUSTER_HOST:?} host only after BOTH Slurm records have settled.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
w=option1-code/wave1_v2
r=option1-runs/stage1_wave1_v2
source "$w/offline.sh"
job=$(cat "$r/job.id")
[[ "$job" =~ ^[1-9][0-9]*$ && ! -e "$r/STOP" ]]
test "$(cat "$r/complete")" = "$job"
for manifest in "$r/frozen.sha256" "$r/post.sha256"; do sha256sum -c --quiet "$manifest"; done
sha256sum -c --quiet "$r/submission/pins.sha256"
account=$(sacct -nP -j "$job" --format=JobID,JobName,State,ExitCode,ElapsedRaw,AllocCPUS,AllocTRES,Start,End,NodeList)
printf '%s\n' "$account" | awk -F'|' -v j="$job" '
  $1==j || $1==j".batch" {
    if($3!="COMPLETED" || $4!="0:0")exit 1
    if($1==j && $2!="opt1-s1-screen-v2")exit 1
    seen[$1]++
  } END{if(seen[j]!=1 || seen[j".batch"]!=1)exit 1}'
printf '%s\n' "$account" > "$r/summary/accounting.psv"
cp "$r"/{frozen.sha256,post.sha256,job.id} "$r/summary/"
.venv/bin/python -Bu "$w/analyze.py"
cd "$r"
test -z "$(find summary packets -type l -print -quit)"
find summary packets -type f ! -name 'transfer.sha256' -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > transfer.writing
mv transfer.writing summary/transfer.sha256
sha256sum -c --quiet summary/transfer.sha256
sha256sum summary/transfer.sha256
