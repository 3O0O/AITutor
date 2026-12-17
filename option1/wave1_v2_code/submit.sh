#!/bin/bash
# Exclusive one-shot submission. Any ambiguous outcome leaves the lock in place.
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
umask 077
cd ${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
w=option1-code/wave1_v2
r=option1-runs/stage1_wave1_v2
[[ "$(hostname -s)" = ${CLUSTER_HOST:?} && -z "$(printenv SLURM_JOB_ID || true)" ]]
source "$w/offline.sh"
for name in submission started job.id STOP complete operations.jsonl; do test ! -e "$r/$name"; done
test -z "$(find "$w" "$r" \( -type l -o -name '._*' -o -name '.DS_Store' -o -name '__pycache__' \) -print -quit)"
for x in frozen post; do sha256sum --quiet -c "$r/$x.sha256"; done
.venv/bin/python -B - <<'PY'
import os,json,hashlib,sys,datetime,pathlib
r=pathlib.Path(os. environ['WAVE1'])
w=pathlib.Path('option1-code/wave1_v2')
x=json.loads((r/'summary/preflight.json').read_text())
assert __debug__ and x['remote'] and x['passed'] and x['tests']>=69 and not any(x[k] for k in ('failed','errors','skips'))
assert {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in w.iterdir()}==x['source_sha256']
opts=[s.split(None,1)[1] for s in (w/'screen.sbatch').read_text().splitlines() if s.startswith('#SBATCH ')]
deadline,=[s.split('=',1)[1] for s in opts if s.startswith('--deadline=')]
assert datetime.datetime.fromisoformat(deadline)>datetime.datetime.now()+datetime.timedelta(hours=5)
assert len(opts)==14 and set('--job-name=opt1-s1-screen-v2 --partition=gpu --qos=gpu_queue --gres=gpu:nvidia_h100_80gb_hbm3:1 --ntasks=1 --cpus-per-task=4 --mem=65536M --time=05:00:00 --no-requeue --export=NONE'.split())<=set(opts)
PY
prior=$(sacct -S 2026-12-15 --name=opt1-s1-screen-v2 -u "$USER" -nP --format=JobIDRaw)
test -z "$prior"
mkdir "$r/submission"
sha256sum "$r/frozen.sha256" "$r/post.sha256" > "$r/submission/pins.sha256"
sha256sum -c --quiet "$r/submission/pins.sha256"
queue=$(squeue -h -u "$USER" -o '%i')
test -z "$queue"
id=$(sbatch --parsable "$w/screen.sbatch")
id=$(printf '%s' "$id" | cut -d';' -f1)
[[ "$id" =~ ^[1-9][0-9]*$ ]]
printf '%s\n' "$id" > "$r/job.id"
scontrol show job -o "$id" > "$r/submission/job.control"
grep -Fq "JobId=$id JobName=opt1-s1-screen-v2 " "$r/submission/job.control"
test "$(cat "$r/job.id")" = "$id"
sha256sum "$r/job.id" "$r/submission/job.control"
squeue -h -j "$id" -o '%i|%j|%T|%r|%S' > "$r/submission/queue.psv"
awk -F'|' -v j="$id" '$1==j && $2=="opt1-s1-screen-v2" {ok++} END {exit ok!=1}' "$r/submission/queue.psv"
cat "$r/submission/queue.psv"
