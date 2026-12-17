"""Replace only the checked coordinator after a verified scheduler-only deployment."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

P = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
L = P / "logs"
ARGS = ["-Bu","src/h100_benchmarks/advance.py","--watch-minutes","720"]

def running():
    found = []
    for cmdline in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if (cmdline.parent/"cwd").resolve() != P:
                continue
            args = cmdline.read_bytes().decode().strip("\0").split("\0")
            if args[1:] == ARGS:
                found.append(int(cmdline.parent.name))
        except (OSError, UnicodeDecodeError):
            continue
    return sorted(found)

def atomic(path, text):
    tmp = path.with_suffix(".wave7-partial")
    tmp.write_text(text)
    tmp.replace(path)

def main():
    old = int(sys.argv[1])
    assert len(sys.argv) == 4
    for name, digest in zip(("advance.py","wave.sbatch"),sys.argv[2:]):
        assert hashlib.sha256((P/"src/h100_benchmarks"/name).read_bytes()).hexdigest() == digest
    window = json.loads((L/"wave4-watch-window.json").read_bytes())
    assert window["pid"] == old and time.time() < window["deadline_epoch"]
    assert (L/"wave6-mtb-hold.json").is_file()
    assert json.loads((L/"wave3-diagnostic-request.json").read_bytes())["submitted"] == "113011"
    assert running() == [old]
    os.kill(old, signal.SIGTERM)
    with (L/"dispatch.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        assert not running()
        fcntl.flock(lock,fcntl.LOCK_UN)
        with (L/"wave4-coordinator.log").open("a") as log:
            proc = subprocess.Popen(["python3",*ARGS],cwd=P,env=dict(os. environ,WAVE_WATCH_END_EPOCH=str(window["deadline_epoch"])),
                  stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        time.sleep(1)
        assert proc.poll() is None and running()==[proc.pid]
        for tag in ("wave3","wave4","wave5","wave6","wave7"):
            atomic(L/(tag+"-coordinator.pid"),str(proc.pid)+"\n")
        window.update(pid=proc.pid,previous_pid=old)
        atomic(L/"wave4-watch-window.json",json.dumps(window))
        print(json.dumps(window))
if __name__=="__main__":
    main()
