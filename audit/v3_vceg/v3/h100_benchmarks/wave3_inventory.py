"""Capture Wave 3 queue, environments, receipts and checkpoint-integrity evidence."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from inventory import P, cmd

H = Path(__file__).resolve().parent
O = P / "outputs"
L = P / "logs"
pid = (L/"wave3-coordinator.pid").read_text().strip()
assert pid.isdigit()
ids = {p.stem.rsplit("-",1)[1] for p in L.glob("vceg-diag12-*.out")}
ids.update(cmd("sacct","-X","-S","2026-12-12","--name=vceg-diag12","-nP","-o","JobIDRaw").splitlines())
ids = {j.strip("| ") for j in ids if j.strip("| ").isdigit()}
inv = json.loads(subprocess.check_output([sys.executable,"-B",str(H/"wave2_inventory.py"),*sorted(ids)],
                                        env=dict(os. environ,PROJECT_ENVS_ONLY="1")))
inv.pop("as_of_wave2",None)
inv.pop("three_running_receipt",None)
inv.update(as_of_wave3=datetime.now().astimezone().isoformat(),diagnostic_jobs=sorted(ids),
           coordinator_pid=pid, coordinator_ps=cmd("ps","-p",pid,"-o","pid,etime,args"),
           coordinator_tail=(L/"wave3-coordinator.log").read_text().splitlines()[-20:])
pattern = r"^([^ ]*/)?python(3([.]10)?)? -Bu src/h100_benchmarks/advance[.]py --watch-minutes 720$"
ids_for_watch = cmd("pgrep","-u","<CLUSTER_USER>","-f",pattern).split()
matching = [n for n in ids_for_watch if Path(f"/proc/{n}/cwd").resolve()==P]
elapsed = cmd("ps","-p",pid,"-o","etimes=").strip()
inv["coordinator_verification"] = dict(matching_pids=matching, pidfile_matches=matching==[pid],
    remaining_seconds=max(0,720*60-int(elapsed)) if elapsed.isdigit() else None)
inv["priority_digest"] = __import__("hashlib").sha256((H/"advance.py").read_bytes()).hexdigest()
for name in ("wave3-three-running.json","wave3-vllm-parity.json"):
    if (O/name).is_file():
        inv[name]=json.loads((O/name).read_bytes())
superseded=L/"wave3-diagnostic-superseded.json"
if superseded.exists():
    inv["diagnostic_superseded"]=json.loads(superseded.read_bytes())
inv["diagnostic_variants"]={}
for f in sorted((O/"wave3-diagnostics").glob("*/*-grammar-receipt.json")):
    run=json.loads(f.read_bytes())
    inv["diagnostic_variants"][str(f.relative_to(O))]={k:run[k] for k in ("compiler","groups","compiler_sides","code_sha256")}
inv["diagnostic_progress"]={}
inv["diagnostic_runs"]={}
for f in sorted((O/"wave3-diagnostics").glob("*/receipt.json")):
    run=json.loads(f.read_bytes())
    inv["diagnostic_runs"][run["job"]]={k:run[k] for k in ("code_sha256","groups","compiler_sides")}
for j in sorted(ids):
    progress = []
    for f in sorted((O/"wave3-diagnostics"/j).rglob("[0-9][0-9].json")):
        item=json.loads(f.read_bytes())
        rec={k:item.get(k) for k in ("track","key","blind_admitted","work_pass","audit_pass","emitted","reason","rewrite_attempts",
                                     "target_conflicts","anchor_conflicts","transfer_reason")}
        rec.update(compiler_stage=f.parent.name, problem=item["public_problem"][:280],
                   baseline=item["baseline"][:280], output=item["output"][:280])
        rec["compiler_calls"]=[{"stage":c["stage"],"out":c["out"],"json_format":c.get("json_format")} for c in item["calls"] if c.get("grammar")]
        progress.append(rec)
    inv["diagnostic_progress"][j] = progress
wire=O/"wave3-diagnostics/112863/grammar-wire-check.json"
if wire.is_file():
    inv["grammar_wire_check"]=json.loads(wire.read_bytes())
promotion=L/"wave3-wire-promotion.json"
if promotion.is_file():
    inv["grammar_promotion"]=json.loads(promotion.read_bytes())
from wave3_prefixes import verify
inv["wave3_committed_prefixes"] = verify()
print(json.dumps(inv,indent=2,ensure_ascii=False))
