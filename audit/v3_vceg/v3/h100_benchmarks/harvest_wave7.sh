#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
transport="ssh -F /dev/null -S $HOME/.ssh/${SSH_SOCKET:?} -o ControlMaster=no -o BatchMode=yes -o ProxyCommand=false -o ForwardAgent=no -o StrictHostKeyChecking=yes"
project=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
part=$(mktemp "$PWD/.wave7-inventory.XXXXXX")
trap 'rm -f "$part"' EXIT
$transport "$host" "cd $project && python3 -B -" >"$part" <<'PY'
from datetime import datetime, timezone, timedelta
import json, hashlib, subprocess, pathlib, sqlite3, time
def query(*args):
    return subprocess.check_output(args,text=True).strip()
queue=query("squeue","-hu","${CLUSTER_USER:?}","-o","%i|%j|%T|%b|%l|%R")
ids=sorted({line.split("|")[0] for line in queue.splitlines()} | {"113010","113011","113020","113026"})
jid=pathlib.Path("logs/submissions.jsonl")
journal={r["id"]:r["key"] for r in map(json.loads,jid.read_text().splitlines())}
telemetry=[row for row in pathlib.Path("logs/edurl-wave1-113020.out").read_text().splitlines() if row.startswith("gpu GPU-")]
dbs={}
metrics={}
for track in ("mtb","lt","eduardo"):
    root=pathlib.Path("outputs")/track
    for path in sorted(root.rglob("*.json")):
        if not (path.name.endswith("-metrics.json") or path.name.startswith("dual-rm")):continue
        metrics[str(path)]=json.loads(path.read_bytes())
    for path in sorted(root.rglob("*.sqlite")):
        with sqlite3.connect(path.absolute().as_uri()+"?mode=ro",uri=True) as db:
            db.execute("begin")
            tables={r[0] for r in db.execute("select name from sqlite_master where type='table'")}
            counts={t:db.execute("select count(*) from "+t).fetchone()[0] for t in sorted(tables & {"results","receipts","trajectories","attempts","scores"})}
            dbs[str(path)]={"tables":counts}
            if "attempts" in counts:
                dbs[str(path)]["complete_pairs"]=db.execute("select count(*) from (select idx from attempts group by idx having count(*)=32)").fetchone()[0]
window=json.loads(pathlib.Path("logs/wave4-watch-window.json").read_bytes())
pid=str(window["pid"])
pattern=r"^([^ ]*/)?python(3([.]10)?)? -Bu src/h100_benchmarks/advance[.]py --watch-minutes 720$"
pids=[p for p in query("pgrep","-u","${CLUSTER_USER:?}","-f",pattern).split() if pathlib.Path("/proc",p,"cwd").resolve()==pathlib.Path.cwd()]
assert pids==[pid] and pathlib.Path("logs/wave7-coordinator.pid").read_text().strip()==pid
print(json.dumps(dict(databases=dbs,snapshot_metrics=metrics,coordinator_pid=pid,
    coordinator_verification=dict(matching_pids=pids,remaining_seconds=max(0,int(window["deadline_epoch"]-time.time()))),
    as_of=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
    queue=queue,active_tasks={k:journal.get(k) for k in ids},expected=query("squeue","--start","-u","${CLUSTER_USER:?}"),
    partitions=query("sinfo","-p","debug,gpu","-o","%P|%a|%t|%D|%G|%N"),
    accounting=query("sacct","-nP","-j",",".join(ids),"-o","JobIDRaw,Partition,State,ExitCode,Elapsed,Timelimit"),
    scheduler_sha256={f:hashlib.sha256((pathlib.Path("src/h100_benchmarks")/f).read_bytes()).hexdigest() for f in ("advance.py","wave.sbatch")},
    new_eduardo_limits={j:[t for t in query("scontrol","show","job","-o",j).split() if t.startswith(("TimeLimit=","TimeMin="))]
                        for j in [r.split("|")[0] for r in queue.splitlines()] if int(j)>113030 and "eduardo post" in journal.get(j,"")},
    scheduler_window=json.loads(pathlib.Path("logs/wave4-watch-window.json").read_bytes()),
    eduardo_prior_gpu_last=telemetry[-1] if telemetry else None)))
PY
rsync -rtm --checksum -e "$transport" --include='*/' --include='*-metrics.json' --include='dual-rm*.json' --exclude='*' "$host:$project/outputs/" outputs/
python3 -B wave7_report.py "$part"
