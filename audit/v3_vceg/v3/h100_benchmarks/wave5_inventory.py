"""Read bounded checkpoint pages and aggregate metrics on <CLUSTER_HOST>."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from inventory import P, cmd

H=Path(__file__).resolve().parent
r=json.loads(subprocess.check_output([sys.executable,"-B",str(H/"wave4_inventory.py")]))
request=r["wave4_request"]
assert request.get("isolated_wave5")
r["candidate_sha256"]=request["sha256"]
ids={"112956","112958","112964","112967"}|{v["id"] for v in r["submissions"][-10:]}
if request.get("submitted"):
    ids.add(request["submitted"])
r["wave5_accounting"]=cmd("sacct","-nP","-j",",".join(sorted(ids)),"-o","JobIDRaw,JobName,Partition,State,ExitCode,Elapsed,AllocTRES")
dbroot=P/"outputs/mtb/Qwen2.5-7B-Instruct"
source=dbroot/"controllers/receipts.sqlite"
stat=dict(edits=0,abstentions=0,shared_native=0,samples=[],committed=0)
if source.is_file():
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as conn:
        if conn.execute("select 1 from sqlite_master where type='table' and name='receipts'").fetchone():
            end=conn.execute("select coalesce(max(rowid),0) from receipts").fetchone()[0]
            for start in range(0,end,32):
                rows=conn.execute("""select key,json_extract(data,'$.branch'),
                            json_extract(data,'$.v3.releases.VCEG_v3_Full.decision')
                            from receipts where rowid>? and rowid<=?""",(start,min(start+32,end))).fetchall()
                for key,branch,d in rows:
                    stat["committed"]+=1
                    if branch=="shared_native":
                        stat["shared_native"]+=1
                    elif d=="abstain":
                        stat["abstentions"]+=1
                    elif d=="edit":
                        stat["edits"]+=1
                        if len(stat["samples"])<3:
                            sample={"key":key}
                            for arm in ("direct","vceg"):
                                path=dbroot/arm/"generations.sqlite"
                                with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as armdb:
                                    sample[arm]=armdb.execute("select json_extract(record,'$.text') from results where key=?",(key,)).fetchone()[0]
                            assert sample["direct"]!=sample["vceg"]
                            stat["samples"].append(sample)
                    else:
                        raise ValueError("unrecognized controller decision")
r["mtb_controls"]=stat
r["production_files"]={name:hashlib.sha256((H/name).read_bytes()).hexdigest() for name in
                        ("run.py","tasks.py","controls.py","score.py","dual_summary.py","rm.sbatch","lt_comparators.py","eduardo.py","eduardo_score.py","rollout.py") if (H/name).is_file()}
r["approvals"]={f.stem:json.loads(f.read_bytes()) for f in (P/"logs").glob("wave5-release-*.json")}
r["wave5_progress"]={}
if request.get("submitted"):
    folder=P/"outputs/wave5-diagnostics"/request["submitted"]
    r["wave5_progress"]={"items":len(list(folder.glob("[0-9][0-9].json"))),"complete":(folder/"receipt.json").is_file()}
r["table_files_sha256"]={name:hashlib.sha256((P/name).read_bytes()).hexdigest() for name in r["snapshot_metrics"] if (P/name).is_file()}
print(json.dumps(r,ensure_ascii=False))
