"""Collect row counts and receipts on <CLUSTER_HOST> without exporting benchmark responses."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import statistics
import subprocess
import sys
from inventory import P

H = Path(__file__).resolve().parent


def main():
    extra = sys.argv[1:]
    original = ["112483","112496","112497","112498","112499","112513","112514","112518","112589","112590"]
    extra.extend(f.stem.rsplit("-",1)[-1] for f in (P/"logs").glob("acl-vceg-canary-*.out") if f.stem.rsplit("-",1)[-1].isdigit())
    info = json.loads(subprocess.check_output([sys.executable, "-B", str(H/"inventory.py"), *original, *extra]))
    if not info["acct"]:
        raise ValueError("missing slurm accounting")
    info["as_of_wave2"] = datetime.now().astimezone().isoformat()
    info["databases"] = {}
    info["snapshot_metrics"] = dict(info["metrics"])
    for f in sorted((P/"outputs").rglob("dual-rm*.json")):
        info["snapshot_metrics"][str(f.relative_to(P))] = json.loads(f.read_bytes())
    originals = json.loads((P/"outputs/wave2-original-prefixes.json").read_text())
    for f in sorted((P/"outputs").rglob("*.sqlite")):
        rel = str(f.relative_to(P))
        with sqlite3.connect(f.as_uri()+"?mode=ro", uri=True, timeout=30) as db:
            db.execute("begin")
            tables = [r[0] for r in db.execute("select name from sqlite_master where type='table'")]
            counts = {}
            for table in tables:
                if table not in ("results","scores","receipts","trajectories","attempts"):
                    continue
                counts[table] = db.execute("select count(*) from "+table).fetchone()[0]
            item = dict(tables=counts)
            if "results" in counts and "/mtb/" in rel:
                item["by_config"] = dict(db.execute("select substr(key,1,instr(key,'/')-1),count(*) from results group by 1"))
            if "attempts" in counts:
                item["cells_by_kind"] = dict(db.execute("select kind,count(distinct idx) from attempts group by kind"))
                item["complete_pairs"] = db.execute("select count(*) from (select idx from attempts group by idx having count(*)=32)").fetchone()[0]
            if rel in originals:
                ref = originals[rel]
                table = next(iter(counts))
                rows = db.execute("select * from "+table+" order by rowid limit ?", (ref["count"],)).fetchall()
                digest = hashlib.sha256(json.dumps(rows, separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
                assert digest == ref["sha256"]
                item["preserved_prefix"] = ref
            info["databases"][rel] = item
    info["telemetry"] = {}
    for path in sorted((P/"logs").glob("*-*.out")):
        j = path.stem.rsplit("-",1)[-1]
        if not j.isdigit():
            continue
        samples = []
        for line in path.read_text(errors="replace").splitlines():
            m = re.fullmatch(r"gpu (GPU-[\da-f-]+) \1, (\d+), (\d+)", line)
            if m:
                samples.append((int(m[2]),int(m[3])))
        if samples:
            info["telemetry"][j] = dict(samples=len(samples), last=samples[-1],
                peak_memory=max(x for x,y in samples), median_util=statistics.median(y for x,y in samples),
                observations_at_26GiB_above75=sum(x>=26*1024 and y>75 for x,y in samples))
    f=P/"outputs/p2_dual_rm_results.json"
    info["p2"] = {"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest(),"job":json.loads(f.read_bytes())["job"]}
    info["coordinator_pid"] = (P/"logs/wave2-coordinator.pid").read_text().strip()
    triple=P/"outputs/wave2-three-running.json"
    if triple.is_file():
        info["three_running_receipt"]=json.loads(triple.read_text())
    print(json.dumps(info,indent=2,ensure_ascii=False))


if __name__ == "__main__":
    main()
