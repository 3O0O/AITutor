#!/bin/bash
# Single-use, fail closed even if the local SSH client disconnects.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
w=option1-code/check_live
r=option1-runs/check_live_eduardo
source "$w/offline.sh"
[[ "$(hostname -s)" == ${CLUSTER_HOST:?} && "$(id -un)" == ${CLUSTER_USER:?} && -z "${SLURM_JOB_ID:-}" ]]
for marker in started job.id submission STOP complete; do test ! -e "$r/$marker"; done
test -z "$(find "$r/checkpoints" -mindepth 1 -print -quit)"
[[ "$1" =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$1" "$r/frozen.sha256" | sha256sum -c --quiet
sha256sum -c --quiet "$r/frozen.sha256"
prior=$(sacct -S 2026-12-15 -nP -u "$(id -un)" --name=opt1-check-eduardo --format=JobIDRaw)
test -z "$prior"
.venv/bin/python -B - <<'PY'
import sys,datetime,json,subprocess
sys.path.insert(0,"option1-code/check_live")
import cluster,freeze
freeze.clean()
freeze.check()
deadline, = [s.split("=",1)[1] for s in (freeze.HERE / "live.sbatch").read_text().splitlines()
             if s.startswith("#SBATCH --deadline=")]
assert datetime.datetime.fromisoformat(deadline) > datetime.datetime.now()+datetime.timedelta(hours=13.5)
snapshot = subprocess.check_output(["squeue", "-h", "-r", "-u", "${CLUSTER_USER:?}", "--json"])
before = cluster.queue_psv(json.loads(snapshot))
cluster.check_prequeue(before)
directory = freeze.RUN / "submission"
directory.mkdir()
(directory / "before.psv").write_bytes(before)
PY
sha256sum "$r/frozen.sha256" > "$r/submission/pins.sha256"
date --iso-8601=seconds > "$r/submission/time.txt"
sbatch --parsable "$w/live.sbatch" > "$r/submission/sbatch.txt"
id=$(cut -d';' -f1 "$r/submission/sbatch.txt")
[[ "$id" =~ ^[1-9][0-9]*$ ]]
printf '%s\n' "$id" > "$r/job.id"
printf 'JobID %s\n' "$id"
/usr/local/bin/scontrol show job -o "$id" > "$r/submission/job.control"
grep -Fq "JobId=$id JobName=opt1-check-eduardo " "$r/submission/job.control"
squeue --start -h -j "$id" -o '%i|%j|%T|%P|%S|%Y|%r' > "$r/submission/start.psv"
squeue -h -j "$id" -o '%i|%j|%T|%P|%q|%l|%D|%b|%N|%S|%r' > "$r/submission/queue.psv"
cat "$r/submission/"{start,queue}.psv
awk -F'|' -v id="$id" '$1==id && $2=="opt1-check-eduardo" && $4=="gpu" && $5=="gpu_queue" {n++} END {exit n!=1}' "$r/submission/queue.psv"
