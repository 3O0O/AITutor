"""Install one isolated diagnostic request while holding the dispatcher's own lock."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from inventory import P

L = P / "logs"


def write(path, value):
    tmp=path.with_suffix(".wave5-tmp")
    tmp.write_text(value)
    tmp.replace(path)


def main(code, refresh=False):
    assert re.fullmatch("[0-9a-f]{64}",code)
    src=P/"src/wave5-releases"/code
    assert subprocess.check_output([sys.executable,"-B","-c","from wave3_hash import code_hash; print(code_hash())"],cwd=src,text=True).strip()==code
    req=L/"wave3-diagnostic-request.json"
    with (L/"wave5-maintenance.lock").open("a") as maint:
        fcntl.flock(maint,fcntl.LOCK_EX)
        doc=json.loads(req.read_bytes())
        same_request=doc.get("isolated_wave5") and doc.get("sha256")==code
        if same_request and not refresh:
            print("Existing request",doc)
            return
        assert same_request or doc.get("submitted")
        watch=json.loads((L/"wave4-watch-window.json").read_bytes())
        pid=int((L/"wave4-coordinator.pid").read_text())
        assert watch["pid"]==pid and time.time()<watch["deadline_epoch"]
        proc=Path("/proc")/str(pid)
        args=["-Bu","src/h100_benchmarks/advance.py","--watch-minutes","720"]
        if proc.exists():
            assert (proc/"cwd").resolve()==P and (proc/"cmdline").read_bytes().decode().strip("\0").split("\0")[1:]==args
            os.kill(pid,signal.SIGTERM)
        with (L/"dispatch.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if proc.exists() and (proc/"cmdline").read_bytes():
                raise RuntimeError("old coordinator still live")
            if not same_request:
                write(L/"wave4-request-before-wave5.json",json.dumps(doc))
                write(req,json.dumps(dict(campaign=4,isolated_wave5=True,sha256=code,predecessor=doc["submitted"],epoch=time.time())))
            env=dict(os. environ,WAVE_WATCH_END_EPOCH=str(watch["deadline_epoch"]))
            # Release just before starting the sole managed dispatcher.
            fcntl.flock(lock,fcntl.LOCK_UN)
            with (L/"wave4-coordinator.log").open("a") as log:
                worker=subprocess.Popen(["python3",*args],cwd=P,env=env,stdin=subprocess.DEVNULL,
                                        stdout=log,stderr=log,start_new_session=True)
            time.sleep(1)
            if worker.poll() is not None:
                raise RuntimeError("replacement coordinator failed")
            for name in ("wave3-coordinator.pid","wave4-coordinator.pid","wave5-coordinator.pid"):
                write(L/name,str(worker.pid)+"\n")
            watch.update(pid=worker.pid,previous_pid=pid)
            write(L/"wave4-watch-window.json",json.dumps(watch))
            print("Coordinator",worker.pid,"deadline",watch["deadline_epoch"])

if __name__=="__main__":
    main(sys.argv[1], refresh=sys.argv[2:]==["--refresh"])
