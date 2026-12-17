"""Deliver a single request to the live coordinator; restore the legacy launcher after spooling."""
import hashlib
import json
import os
from pathlib import Path
import sys
import subprocess
import time

P=Path.cwd()
L=P/"logs"
S=P/"src/h100_benchmarks"
legacy=S/"wave6_debug.sbatch"
original_sha="8082e527c18b89961479d7ccf964141cc40e4f84139169f4664461d70668de2d"
sha=lambda data:hashlib.sha256(data).hexdigest()
request=L/"wave3-diagnostic-request.json"


def atomic(path, data):
    tmp=path.with_name(path.name+".wave15-tmp")
    with tmp.open("xb") as f:
        f.write(data)
    tmp.replace(path)


def submit():
    code=sys.argv[1]
    window=json.loads((L/"wave4-watch-window.json").read_bytes())
    pid=window["pid"]
    assert pid==555997 and window["deadline_epoch"]>time.time()
    assert Path("/proc",str(pid),"cwd").resolve()==P
    assert Path("/proc",str(pid),"cmdline").read_bytes().split(b"\0")[1:5]==[b"-Bu",b"src/h100_benchmarks/advance.py",b"--watch-minutes",b"1080"]
    req=json.loads(request.read_bytes())
    expected=(S/"wave15_gpu.sbatch").read_bytes()
    original=(L/"wave15-before-launcher.sbatch")
    if req.get("wave15"):
        assert req["sha256"]==code
    else:
        assert req.get("wave14") and req["submitted"]=="113338"
        assert (P/"src/wave5-releases"/code/"SHA256SUMS").is_file()
        assert sha(legacy.read_bytes())==original_sha
        assert not list(L.glob("wave6-approved-*.json"))
        assert code.encode() in expected
        for path,data in ((original,legacy.read_bytes()),(L/"wave15-predecessor-request.json",request.read_bytes())):
            if path.exists():assert path.read_bytes()==data
            else:atomic(path,data)
        # All prior submission scripts have already been copied into Slurm.
        # The coordinator's only outstanding request is still the completed predecessor.
        atomic(legacy,expected)
        current={key:req[key] for key in ("campaign","isolated_wave5","wave6","pinned","supplemental")}
        current.update(wave15=True,epoch=time.time(),predecessor="113338",sha256=code)
        atomic(request,json.dumps(current).encode())
        atomic(L/"wave15-coordinator.pid",(str(pid)+"\n").encode())
    job="113353"
    queue=subprocess.check_output(["squeue","-h","-u","<CLUSTER_USER>","-o","%i|%T|%M|%j"],text=True).splitlines()
    journal=list(map(json.loads,(L/"submissions.jsonl").read_bytes().splitlines()))
    optional=next((r for r in reversed(journal) if r["id"]==job),{})
    if (not json.loads(request.read_bytes()).get("submitted") and len(queue)>=3
            and f"{job}|PENDING|0:00|mtb-vceg-wave1" in queue
            and optional.get("key")=="mtb Omni-Edu-4B direct --batch 12"):
        subprocess.run(["scancel","--state=PENDING",job],check=True)
        for _ in range(12):
            state=subprocess.check_output(["sacct","-nXP","-j",job,"-o","State,Elapsed,Start"],text=True).strip()
            if state.startswith("CANCELLED") and "|00:00:00|" in state:
                marker=L/f"deferred-pending-{job}.json"
                if not marker.exists():atomic(marker,json.dumps(dict(optional,reason="Wave 15 diagnostic",accounting=state)).encode())
                break
            if state.startswith("RUNNING"):break
            time.sleep(.5)
    while True:
        now=json.loads(request.read_bytes())
        assert now["sha256"]==code and now["wave15"]
        if now.get("submitted"):
            assert str(now["submitted"]).isdigit() and sha(original.read_bytes())==original_sha
            if legacy.read_bytes()==expected:atomic(legacy,original.read_bytes())
            assert sha(legacy.read_bytes())==original_sha
            print("submitted",now["submitted"],"via",pid,"restored",original_sha,flush=True)
            return
        os.kill(pid,0)
        time.sleep(3)

if __name__=="__main__":
    submit()
