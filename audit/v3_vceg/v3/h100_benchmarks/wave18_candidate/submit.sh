#!/bin/bash
# Single check and at most one submission. Never alter the existing coordinator.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
root=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
build=${PWD##*/}
[[ $build =~ ^[a-f0-9]{64}$ && $PWD == "$root/wave18-releases/$build" ]]
printf '%s  SHA256SUMS\n' "$build" | sha256sum -c -
sha256sum -c SHA256SUMS >/dev/null
case "$1" in
    canary16) arm=$1; script=wave18_canary16.sbatch ;;
    qwen|tutorrl|score) arm=$1; script="wave18_pilot_$arm.sbatch" ;;
    *) exit 2 ;;
esac
out="$root/wave18-runs/$build"
[[ ! -L "$root/wave18-runs" && ! -L "$out" && ! -L "$out/$arm" ]]
mkdir -p "$out"
exec 9>"$out/submit.lock"
flock -n 9
queue=$(squeue -h -r -u ${CLUSTER_USER:?} -o '%i|%j|%T')
count=0
while IFS='|' read -r id name state; do
    [[ -n "$id$name$state" ]] || continue
    [[ $id =~ ^[0-9]+(_[0-9]+)?$ && -n $name && -n $state ]]
    printf '%s %s %s\n' "$id" "$name" "$state"
    count=$((count+1))
    if [[ $name == w18-"$arm" || $name == w18v3-"$arm" || $name == w18v4-"$arm" || $name == w18v5-"$arm" || $name == w18v5b-"$arm" ]]; then echo "Already queued"; exit 0; fi
done <<< "$queue"
if ((count>=3)); then echo "Deferred: $count slots occupied"; exit 0; fi
if [[ -f "$out/$arm.intent" ]]; then echo 'Reconcile outstanding intent before another submission'; exit 1; fi
mkdir -p "$out/$arm"
"$root/.venv-vllm/bin/python" -B - "$out" "$arm" <<'PY'
from pathlib import Path
import json,sqlite3,sys
out,arm=Path(sys.argv[1]),sys.argv[2]
def count(panel):
    path=out/panel/(names[panel]+".sqlite")
    if path.resolve()!=path:
        sys.exit("Unsafe checkpoint path")
    if not path.exists():return 0
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
        return db.execute("select count(*) from rows").fetchone()[0]
names={"qwen":"Qwen2.5-7B-Instruct","tutorrl":"TutorRL-7B"}
if arm=="canary16":
    names[arm]=names["qwen"]
    report=out/arm/"summary.json"
    if (count(arm)>=16 and report.is_file()
            and json.loads(report.read_bytes())["complete"] and (out/arm/"edits.jsonl").is_file()):
        sys.exit("Canary panel already complete")
elif arm=="score":
    if not all(count(panel)==128 for panel in names) or (out/arm/"pilot128_metrics.json").exists():
        sys.exit("Score requires two full unscored generation panels")
elif count(arm)>=128:
    sys.exit("Generation panel already complete")
PY
date +%Y-%m-%dT%H:%M:%S%z > "$out/$arm.intent"
# An uncertain acknowledgement keeps the intent for manual reconciliation.
ack=$(sbatch --parsable --chdir="$PWD" -o "$out/$arm/%x-%j.out" -e "$out/$arm/%x-%j.err" "$script")
job=${ack%%;*}
[[ $job =~ ^[0-9]+$ ]]
printf '%s %s %s\n' "$(date +%Y-%m-%dT%H:%M:%S%z)" "$arm" "$job" >> "$out/submitted.log"
mv "$out/$arm.intent" "$out/$arm.$job.submitted"
echo "Submitted $arm $job"
