#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
w=option1-code/wave1_v3b
r=option1-runs/stage1_wave1_v3b
source "$w/offline.sh"
[[ "$(hostname -s)" = ${CLUSTER_HOST:?} && -z "${SLURM_JOB_ID:-}" ]]
for entry in job.id started STOP complete submission operations.jsonl; do test ! -e "$r/$entry"; done
test -z "$(find "$w" "$r" \( -type l -o -name '._*' -o -name '.DS_Store' -o -name '__pycache__' \) -print -quit)"
for f in frozen post; do sha256sum --quiet -c "$r/$f.sha256"; done
.venv/bin/python -B - <<'PY'
import json,datetime,os,sys
from pathlib import Path
sys.path.insert(0,'option1-code/wave1_v3b')
from preflight import sources
r=Path(os. environ['WAVE1'])
t=json.loads((r/'summary/preflight.json').read_bytes())
assert __debug__ and t['tests']>=92 and t['remote'] and t['passed'] and t['sources']==sources()
assert not any(t[k] for k in ('failed','errors','skips'))
control=t['controls']
assert control['direct']>=48 and control['mediated']<=12 and control['gold']==control['collisions']==120
dt,=[s.split('=',1)[1] for s in Path('option1-code/wave1_v3b/screen.sbatch').read_text().splitlines() if s.startswith('#SBATCH --deadline=')]
assert datetime.datetime.fromisoformat(dt)>datetime.datetime.now()+datetime.timedelta(seconds=3105)
PY
prior=$(sacct -S 2026-12-15 --name=opt1-s1-screen-v3b -u "$USER" -nP --format=JobIDRaw)
test -z "$prior"
queue=$(squeue -h -u "$USER")
test -z "$queue"
mkdir "$r/submission"
sha256sum "$r/frozen.sha256" "$r/post.sha256" > "$r/submission/pins.sha256"
sha256sum --quiet -c "$r/submission/pins.sha256"
queue=$(squeue -h -u "$USER")
test -z "$queue"
id=$(sbatch --parsable "$w/screen.sbatch")
id=$(printf '%s' "$id" | cut -d';' -f1)
[[ "$id" =~ ^[1-9][0-9]*$ ]]
printf '%s\n' "$id" > "$r/job.id"
scontrol show job -o "$id" > "$r/submission/job.control"
grep -Fq "JobId=$id JobName=opt1-s1-screen-v3b " "$r/submission/job.control"
sha256sum "$r/job.id" "$r/submission/job.control"
squeue -h -j "$id" -o '%i|%j|%T|%r|%S' > "$r/submission/queue.psv"
awk -F'|' -v id="$id" '$1==id && $2=="opt1-s1-screen-v3b" && ($3=="PENDING" || $3=="RUNNING" || $3=="CONFIGURING"){ok++} END{exit ok!=1}' "$r/submission/queue.psv"
cat "$r/submission/queue.psv"
