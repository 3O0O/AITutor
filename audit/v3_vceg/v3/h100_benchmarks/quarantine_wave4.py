"""Stop the verified dispatcher, cancel just the retired jobs and seal the controller checkpoint."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import time

P=Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
L=P/"logs"
BUILD="530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35"


def run(*args):
    return subprocess.check_output(args,text=True).strip()


def main():
    os.chdir(P)
    pid=int((L/"wave4-coordinator.pid").read_text())
    assert pid==1446270
    proc=Path("/proc")/str(pid)
    assert (proc/"cwd").resolve()==P
    assert (proc/"cmdline").read_bytes().decode().strip("\0").split("\0")[1:]==["-Bu","src/h100_benchmarks/advance.py","--watch-minutes","720"]
    os.kill(pid,signal.SIGTERM)
    with (L/"dispatch.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        hold=L/"wave6-mtb-hold.json"
        hold.write_text(json.dumps(dict(build=BUILD,retired_pid=pid,epoch=time.time(),reason="whole-text audit")))
        old=json.loads((L/"wave3-diagnostic-request.json").read_bytes())
        assert old["submitted"]=="112980"
        journal={r["id"]:r for r in map(json.loads,(L/"submissions.jsonl").read_text().splitlines())}
        active=run("squeue","-hu","<CLUSTER_USER>","-o","%i|%j").splitlines()
        retired=[]
        for line in active:
            j,name=line.split("|")
            if (j=="112980" and name=="vceg-diag12") or journal.get(j,{}).get("key")=="controls mtb Qwen2.5-7B-Instruct":
                subprocess.run(["scancel",j],check=True)
                retired.append(j)
        for _ in range(90):
            ids=run("squeue","-hu","<CLUSTER_USER>","-o","%i").splitlines()
            if not set(ids)&set(retired):break
            time.sleep(1)
        else:raise RuntimeError("retired allocation still active")
        base=P/"outputs/mtb/Qwen2.5-7B-Instruct"
        arc=P/"archive/wave4-mtb"/BUILD
        arc.mkdir(parents=True,exist_ok=True)
        manifest=dict(build=BUILD,retired_jobs=retired,producer="112958",paths={},counts={})
        for name in ("controllers","prompt_only","vceg"):
            src=base/name
            for f in sorted(src.glob("*")):
                if f.is_file():
                    manifest["paths"][name+"/"+f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
                    if f.suffix==".sqlite":
                        with sqlite3.connect(f.as_uri()+"?mode=ro",uri=True) as db:
                            assert db.execute("pragma quick_check").fetchall()==[("ok",)]
                            table="receipts" if name=="controllers" else "results"
                            manifest["counts"][name]=db.execute("select count(*) from "+table).fetchone()[0]
        assert len(set(manifest["counts"].values()))==1 and manifest["counts"]["controllers"]>=26
        for name in ("controllers","prompt_only","vceg"):
            (base/name).rename(arc/name)
        for path,digest in manifest["paths"].items():
            assert hashlib.sha256((arc/path).read_bytes()).hexdigest()==digest
        for source in (L/"wave4-watch-window.json",L/"wave3-diagnostic-request.json",P/"outputs/wave3-diagnostics/112955/receipt.json"):
            (arc/source.name).write_bytes(source.read_bytes())
        (arc/"archive.json").write_text(json.dumps(manifest,indent=2))
        print(arc,manifest["counts"],retired)
if __name__=="__main__":main()
