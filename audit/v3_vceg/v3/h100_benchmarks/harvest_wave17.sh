#!/bin/bash
# Archived cluster script. Configure a separate deployment before use.
printf '%s\n' 'Cluster execution disabled in public archive.' >&2
return 64 2>/dev/null || exit 64
set -euo pipefail
cd "$(dirname "$0")"
host=${CLUSTER_USER:?}@${CLUSTER_HOST:?}
transport="$PWD/wave13_ssh.sh"
project=${CLUSTER_DATA_ROOT:?}/projects/acl-main-vceg
if [[ ${1:-} == --wait ]]; then
  job=
  while [[ -z $job ]]; do
    bash "$0"
    job=$(python3 -B -c 'import json; print(json.load(open("wave17_inventory.json"))["diagnostic"].get("submitted",""))')
    if [[ -z $job ]]; then sleep 45; fi
  done
  [[ $job =~ ^[0-9]+$ ]]
  previous=initial
  while true; do
    states=$($transport "$host" "sacct -nP -j $job -o JobIDRaw,State,ExitCode") || { sleep 55; continue; }
    if [[ $states != "$previous" || $states == *RUNNING* || $states == *COMPLETED* ]]; then
      bash "$0"
      if [[ $states != "$previous" ]]; then echo "$states"; fi
      previous=$states
    fi
    if [[ $states == *"$job|COMPLETED|0:0"* && $states == *"$job.batch|COMPLETED|0:0"* ]]; then
      if python3 -B -c 'from wave17_report import *; d,rows,s=evidence(read(H/"wave17_inventory.json")); raise SystemExit(0 if (d/"receipt.json").is_file() and len(rows)==len(s)==25 else 1)'; then break; fi
    fi
    case "$states" in *FAILED*|*CANCELLED*|*TIMEOUT*|*OUT_OF_MEMORY*|*NODE_FAIL*) exit 1;; esac
    sleep 55
  done
  exit 0
fi
part=$(mktemp "$PWD/.wave17-inventory.XXXXXX")
trap 'rm -f "$part"' EXIT
$transport "$host" "cd $project && python3 -B -" >"$part" <<'PY'
from datetime import datetime, timezone, timedelta
import json, hashlib, subprocess, pathlib, sqlite3, time, re
def query(*args):
    return subprocess.check_output(args,text=True).strip()
queue=query("squeue","-hu","${CLUSTER_USER:?}","-o","%i|%j|%T|%b|%l|%R")
ids=sorted({line.split("|")[0] for line in queue.splitlines()} | {"113010","113011","113020","113026"})
req=json.loads(pathlib.Path("logs/wave3-diagnostic-request.json").read_bytes())
assert req.get("wave17") and req["sha256"]=="48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505"
job=req.get("submitted")
if job: assert job.isdigit()
ids=sorted(set(ids)|{"113029","113030","113037","113045","113047","113050","113054","113057","113060","113062","113070","113073","113084","113092","113117","113138","113144","113152","113260","113262","113292","113316","113186","113320","113321","113329","113334","113338","113340","113342","113353","113358","113359","113362","113366","113371","113373","113376","113378","113387","113388","113391","113398","113454","113466","113467","113463","113473","113474","113476"}|({job} if job else set()))
receipt_digests={}
if job:
    folder=pathlib.Path("outputs/wave6-diagnostics")/job
    combined=folder/"receipt.json"
    if combined.is_file():
        required=[folder/f"{i:02d}.json" for i in range(25)]+[combined,folder/"wave17-solvers.jsonl"]
        receipt_digests={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in required}
jid=pathlib.Path("logs/submissions.jsonl")
journal={r["id"]:r["key"] for r in map(json.loads,jid.read_text().splitlines())}
telemetry=[row for row in pathlib.Path("logs/edurl-wave1-113020.out").read_text().splitlines() if row.startswith("gpu GPU-")]
dbs={}
metrics={}
for track in ("mtb","lt","eduardo","lt-comparators"):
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
            if "receipts" in counts and "arm" in {r[1] for r in db.execute("pragma table_info(receipts)")}:
                dbs[str(path)]["rows_by_arm"]=dict(db.execute("select arm,count(*) from receipts group by arm"))
            if "turn_progress" in tables:
                dbs[str(path)]["in_progress"]=[dict(start=a,turn=b,size=c) for a,b,c in db.execute("select start,turn,size from turn_progress order by start")]
            if "attempts" in counts:
                dbs[str(path)]["complete_pairs"]=db.execute("select count(*) from (select idx from attempts group by idx having count(*)=32)").fetchone()[0]
window=json.loads(pathlib.Path("logs/wave4-watch-window.json").read_bytes())
pid=str(window["pid"])
pattern=r"^([^ ]*/)?python(3([.]10)?)? -Bu src/h100_benchmarks/advance[.]py --watch-minutes "+str(window.get("watch_minutes",720))+r"$"
search=subprocess.run(["pgrep","-u","${CLUSTER_USER:?}","-f",pattern],text=True,capture_output=True)
if search.returncode not in (0,1):
    raise RuntimeError("Could not inspect the coordinator process list")
pids=[p for p in search.stdout.split() if pathlib.Path("/proc",p,"cwd").resolve()==pathlib.Path.cwd()]
pid_file=pathlib.Path("logs/wave17-coordinator.pid").read_text().strip()
sys_path=pathlib.Path("src/h100_benchmarks").resolve()
import sys
sys.path.insert(0,str(sys_path))
from advance import receipt
from wave6_gate import approved
approvals={tag:approved(tag,receipt) for tag in ("mtb","lt","eduardo")}
timings=[];inflight=None;last_started=None
logpath=pathlib.Path("logs")/f"vceg-wave17-{job}.out"
if job and logpath.exists():
    for line in logpath.read_text(errors="replace").splitlines():
        start=re.fullmatch(r"call_start (.+) model=(\S+) input=(\d+) cap=(\d+) window=(\d+)",line)
        end=re.fullmatch(r"call_end (.+) tokens=(\d+) seconds=([\d.]+)",line)
        item=re.fullmatch(r"item_start (\d+) (\S+) (.+)",line)
        if item:last_started={"index":int(item[1]),"track":item[2],"key":item[3]}
        if start:inflight=dict(stage=start[1],model=start[2],cap=int(start[4]),input=int(start[3]),window=int(start[5]))
        if end and inflight and end[1]==inflight["stage"]:
            timings.append(dict(inflight,seconds=float(end[3]),tokens=int(end[2])));inflight=None
print(json.dumps(dict(receipt_digests=receipt_digests,transport_timings=timings,unfinished_call=inflight,last_item_started=last_started,diagnostic=req,approvals=approvals,
    vceg_submissions=[r for r in map(json.loads,jid.read_text().splitlines()) if r["time"]>=req["epoch"] and (r["key"] or "").startswith(("controls ","rollout vceg"))],
    databases=dbs,snapshot_metrics=metrics,coordinator_pid=pid,
    coordinator_verification=dict(matching_pids=pids,pid_file=pid_file,sole_expected=pids==[pid] and pid_file==pid,remaining_seconds=max(0,int(window["deadline_epoch"]-time.time()))),
    as_of=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
    queue=queue,active_tasks={k:journal.get(k) for k in ids},expected=query("squeue","--start","-u","${CLUSTER_USER:?}"),
    partitions=query("sinfo","-p","debug,gpu","-o","%P|%a|%t|%D|%G|%N"),
    accounting=query("sacct","-nP","-j",",".join(ids),"-o","JobIDRaw,Partition,State,ExitCode,Elapsed,Timelimit"),
    wave17_controls_submitline=query("sacct","-XnP","-j","113476","-o","JobIDRaw,SubmitLine%600"),
    controls_spool_sha256=hashlib.sha256(subprocess.check_output(["scontrol","write","batch_script","113476","-"])).hexdigest() if "113476" in [line.split("|")[0] for line in queue.splitlines()] else None,
    release_manifest_sha256=hashlib.sha256((pathlib.Path("src/wave5-releases")/req["sha256"]/"SHA256SUMS").read_bytes()).hexdigest(),
    eduardo_live_sha256=hashlib.sha256(pathlib.Path("src/h100_benchmarks/eduardo.py").read_bytes()).hexdigest(),
    scheduler_sha256={f:hashlib.sha256((pathlib.Path("src/h100_benchmarks")/f).read_bytes()).hexdigest() for f in ("advance.py","wave.sbatch","wave6_debug.sbatch","wave17_gpu.sbatch","wave17_observe.py","wave6_gate.py","publish_wave6_review.py")},
    new_eduardo_limits={j:[t for t in query("scontrol","show","job","-o",j).split() if t.startswith(("TimeLimit=","TimeMin="))]
                        for j in [r.split("|")[0] for r in queue.splitlines()] if int(j)>113030 and "eduardo post" in (journal.get(j) or "")},
    scheduler_window=json.loads(pathlib.Path("logs/wave4-watch-window.json").read_bytes()),
    eduardo_prior_gpu_last=telemetry[-1] if telemetry else None)))
PY
rsync -rtm --checksum -e "$transport" --include='*/' --include='*-metrics.json' --include='dual-rm*.json' --exclude='*' "$host:$project/outputs/" outputs/
job=$(python3 -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["diagnostic"].get("submitted",""))' "$part")
if [[ -n $job ]]; then
  [[ $job =~ ^[0-9]+$ ]]
  if $transport "$host" "cd $project && test -d outputs/wave6-diagnostics/$job"; then
    dest="outputs/wave6-diagnostics/$job"
    mkdir -p "$dest"
    rsync -rt --checksum -e "$transport" --include='*.json' --include='wave17-solvers.jsonl' --exclude='*' "$host:$project/$dest/" "$dest/"
  fi
fi
mv "$part" wave17_inventory.json

python3 -B wave17_report.py
