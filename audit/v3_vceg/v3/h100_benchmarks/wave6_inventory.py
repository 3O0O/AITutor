"""Record deployment, quarantine and Slurm evidence for the reviewed Wave 6 build."""
import json
import hashlib
import subprocess
import sys
from pathlib import Path
from inventory import P,cmd
from advance import receipt,verified_diagnostic

h=Path(__file__).parent
r=json.loads(subprocess.check_output([sys.executable,"-B",str(h/"wave5_inventory.py")]))
q=r["wave4_request"]
assert q.get("wave6")
j=q.get("submitted")
base=P/"archive/wave4-mtb"/r["deployed_hash"]
archive=json.loads((base/"archive.json").read_bytes())
for name,hashval in archive["paths"].items():assert hashlib.sha256((base/name).read_bytes()).hexdigest()==hashval
r["archive"]=archive
r["archive_path"]=str(base)
r["archive_manifest_sha256"]=hashlib.sha256((base/"archive.json").read_bytes()).hexdigest()
r["wave6_debug_directive"]=next(l for l in (h/"wave6_debug.sbatch").read_text().splitlines() if l.startswith("#SBATCH --gres="))
r["retirement_accounting"]=cmd("sacct","-nP","-j","112958,112964,112980,113006,113007","-o","JobIDRaw,State,ExitCode,Elapsed")
r["approved_tracks"]={t:verified_diagnostic(t) for t in ("mtb","lt","eduardo")}
r["wave6_progress"]={}
if j:
    folder=P/"outputs/wave6-diagnostics"/j
    r["wave6_progress"]=dict(completed_items=len(list(folder.glob("[0-9][0-9].json"))),receipt=(folder/"receipt.json").exists(),
                              accounting=receipt(j))
r["release_job_ids"]=[v for v in r["submissions"] if v["time"]>json.loads((P/"logs/wave6-mtb-hold.json").read_bytes())["epoch"] and v["key"].startswith(("controls ","rollout vceg"))]
print(json.dumps(r,ensure_ascii=False))
