#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
w=option1-code/disentangle_live
r=option1-runs/disentangle_live
source "$w/offline.sh"
id=$(cat "$r/job.id")
[[ "$id" =~ ^[1-9][0-9]*$ && "$id" == "$1" && -z "${SLURM_JOB_ID:-}" ]]
sha256sum -c --quiet "$r/submission/pins.sha256"
sha256sum -c --quiet "$r/frozen.sha256"
sacct -j "$id" -nP --format=JobID,JobName,State,ExitCode,ElapsedRaw,AllocCPUS,AllocTRES,Start,End,NodeList > "$r/summary/accounting.psv"
cat "$r/summary/accounting.psv"
if awk -F'|' -v j="$id" '$1==j || $1==j".batch"{seen[$1]++;if($3!="COMPLETED" || $4!="0:0")bad=1}
   END {exit bad || seen[j]!=1 || seen[j".batch"]!=1}' "$r/summary/accounting.psv" \
   && [[ ! -e "$r/STOP" && -f "$r/complete" && "$(cat "$r/complete")" == "$id" ]]; then
    .venv/bin/python -Bu "$w/verify.py"
else
    test -z "$(squeue -h -u "$(id -un)" -o '%i' | grep -x "$id" || true)" || { echo 'Allocation still active' >&2; exit 1; }
    echo 'INCOMPLETE. Retrieving available diagnostics only.' >&2
fi
cd "$r"
test -z "$(find summary -type l -print -quit)"
find summary -type f ! -name transfer.sha256 -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > transfer.writing
mv transfer.writing summary/transfer.sha256
sha256sum -c --quiet summary/transfer.sha256
