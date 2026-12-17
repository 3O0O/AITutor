"""Snapshot Wave 4 accounting and verified benchmark summaries from <CLUSTER_HOST>."""
import json
import hashlib
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from inventory import P,cmd
from wave3_hash import code_hash

h=Path(__file__).parent
r=json.loads(subprocess.check_output([sys.executable,"-B",str(h/"wave3_inventory.py")]))
logs=P/"logs"
job=(logs/"wave4-debug.id").read_text().strip()
request=json.loads((logs/"wave3-diagnostic-request.json").read_bytes())
if request.get("campaign")==4 and request.get("submitted"):
    job=request["submitted"]
assert job.isdigit()
r["wave4_request"]=request
ids=set(r['diagnostic_jobs']) | {x["id"] for x in r['submissions'][-15:]}
r.update(as_of_wave4=datetime.now().astimezone().isoformat(),desired_job=job,
         deployed_hash=code_hash(),coordinator_tail=(logs/"wave4-coordinator.log").read_text().splitlines()[-20:],
         wave4_accounting=cmd("sacct","-nP","-j",",".join(sorted(ids|{job})),
                             "-o","JobIDRaw,JobName,Partition,State,ExitCode,Elapsed,AllocTRES"))
r["deployed_files"]={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(h.iterdir())
                     if p.is_file() and p.suffix in (".py",".sh",".sbatch")}
r["dispatches"]=[x for x in r["submissions"] if x["key"].startswith(("controls mtb","controls lt","rollout vceg"))]
from advance import Q, ready, verified_diagnostic
window_file=logs/"wave4-watch-window.json"
if window_file.is_file():
    window=json.loads(window_file.read_bytes())
    if str(window["pid"])==r["coordinator_pid"]:
        r["coordinator_window"]=window
        r["coordinator_verification"]["remaining_seconds"]=max(0,int(window["deadline_epoch"]-time.time()))
r["track_release"]={track:verified_diagnostic(track) for track in ("mtb","lt","eduardo")}
r["dispatch_ready"]={cmd[0]+(" "+cmd[1] if cmd[0]!="lt-baselines" else ""):ready(cmd)
                     for cmd in (["controls","mtb",Q],["controls","lt",Q],["rollout","vceg",Q],["lt-baselines",Q])}
r["longtutor_predecessors"]={a:(P/"outputs/lt"/Q/a/"complete.json").is_file() for a in ("B0","strong")}
r["deferred_pending"]=[json.loads(p.read_bytes()) for p in sorted(logs.glob("deferred-pending-*.json"))]
r["diagnostic_timings"]={}
for j in r["diagnostic_jobs"]:
    folder=P/"outputs/wave3-diagnostics"/j
    if not j.isdigit() or int(j)<112931:continue
    calls=[c for f in sorted(folder.glob("[0-9][0-9].json")) for c in json.loads(f.read_bytes())["calls"] if "seconds" in c]
    r["diagnostic_timings"][j]=dict(calls=len(calls),max_seconds=max((c["seconds"] for c in calls), default=None),
                                     max_budget_overshoot=max((c["in"]+c["cap"]-c["window"] for c in calls),default=None))
print(json.dumps(r,ensure_ascii=False,indent=2))
