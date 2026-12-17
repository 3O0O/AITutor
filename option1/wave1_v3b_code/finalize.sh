#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
w=option1-code/wave1_v3b
r=option1-runs/stage1_wave1_v3b
source "$w/offline.sh"
id=$(cat "$r/job.id")
[[ "$id" =~ ^[1-9][0-9]*$ && ! -e "$r/STOP" ]]
test "$(cat "$r/complete")" = "$id"
for f in submission/pins frozen post; do sha256sum --quiet -c "$r/$f.sha256"; done
sacct -nP -j "$id" --format=JobID,JobName,State,ExitCode,ElapsedRaw,AllocCPUS,AllocTRES,Start,End,NodeList > "$r/summary/accounting.psv"
awk -F'|' -v j="$id" '$1==j || $1==j".batch"{seen[$1]++;if($3!="COMPLETED" || $4!="0:0")exit 1}
 END{if(seen[j]!=1 || seen[j".batch"]!=1)exit 1}' "$r/summary/accounting.psv"
cp "$r"/{job.id,frozen.sha256,post.sha256} "$r/summary/"
.venv/bin/python -Bu "$w/analyze.py"
cd "$r"
paths=(summary)
if [[ -d packets ]]; then paths+=(packets); fi
test -z "$(find "${paths[@]}" -type l -print -quit)"
find "${paths[@]}" -type f ! -name transfer.sha256 -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > transfer.writing
mv transfer.writing summary/transfer.sha256
sha256sum --quiet -c summary/transfer.sha256
sha256sum summary/transfer.sha256
