#!/bin/bash
# Post-exit CPU only. A partial job can never produce an efficacy release.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
source option1-code/wave1/offline.sh
r=option1-runs/stage1_wave1
w=option1-code/wave1
j=$(cat "$r/job.id")
test "$j" = 115061
test -z "$(squeue -u "$USER" -h -o '%i' | grep -x "$j" || :)"
sha256sum -c --quiet "$r/frozen.sha256"
sha256sum -c --quiet "$r/post.sha256"
sacct -j "$j" -nP --format=JobIDRaw,JobName,State,ExitCode,ElapsedRaw,AllocCPUS,AllocTRES,Start,End,MaxRSS > "$r/summary/accounting.psv"
cat "$r/summary/accounting.psv"
for id in "$j" "$j.batch"; do
  awk -F'|' -v id="$id" '$1==id && $3=="COMPLETED" && $4=="0:0" {good++} END {exit good!=1}' "$r/summary/accounting.psv"
done
test "$(cat "$r/complete")" = "$j"
test ! -e "$r/STOP"
sha256sum "$r"/raw/*.json "$r"/{operations,gpu_samples}.jsonl "$r"/slurm-"$j".{stdout,stderr} "$r"/{complete,job.id,phase,progress.json} "$r"/submission/* > "$r/outputs.sha256"
sha256sum -c --quiet "$r/outputs.sha256"
"$PWD/.venv/bin/python" -Bu "$w/analyze.py"
sha256sum -c --quiet "$r/frozen.sha256"
sha256sum -c --quiet "$r/outputs.sha256"
cp "$r"/{frozen,post,outputs}.sha256 "$r/summary/"
cd "$r"
test -s packets/mechanism_32fam_blind.md && test -s packets/interface_64pairs_blind.md
test -s summary/verified.json
sha256sum summary/*.{json,psv,csv} summary/{models,frozen,post,outputs}.sha256 packets/*.md packets/sealed_keys/*.json > summary/transfer.sha256
sha256sum --quiet -c summary/transfer.sha256
wc -l summary/*.sha256
sha256sum summary/transfer.sha256
