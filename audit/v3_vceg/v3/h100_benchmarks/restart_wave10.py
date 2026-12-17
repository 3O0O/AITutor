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
    assert json.loads((L/"wave3-diagnostic-request.json").read_bytes())["submitted"] == "113053"
    assert running() == [old]
    os.kill(old, signal.SIGTERM)
    with (L/"dispatch.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        assert not running()
        req = L/"wave3-diagnostic-request.json"
        old_req = json.loads(req.read_bytes())
        assert old_req["submitted"]=="113053"
        assert not list(L.glob("wave6-approved-*.json"))
        archive = L/"wave10-predecessor-request.json"
        if archive.exists():
            assert json.loads(archive.read_bytes())==old_req
        else:
            atomic(archive,req.read_text())
        code = "fc194e949465a2d1c022b84f42913f0c0dc3b5626ab8d2a768ac2b004a672bc6"
        assert (P/"src/wave5-releases"/code/"SHA256SUMS").is_file()
        wanted = {k:old_req[k] for k in ("campaign","isolated_wave5","wave6","pinned","supplemental")}
        wanted.update(wave10=True,sha256=code,epoch=time.time(),predecessor="113053")
        atomic(req,json.dumps(wanted))
        fcntl.flock(lock,fcntl.LOCK_UN)
        with (L/"wave4-coordinator.log").open("a") as log:
            proc = subprocess.Popen(["python3",*ARGS],cwd=P,env=dict(os. environ,WAVE_WATCH_END_EPOCH=str(window["deadline_epoch"])),
                  stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        time.sleep(1)
        assert proc.poll() is None and running()==[proc.pid]
        for tag in ("wave3","wave4","wave5","wave6","wave7","wave8","wave9","wave10"):
            atomic(L/(tag+"-coordinator.pid"),str(proc.pid)+"\n")
        window.update(pid=proc.pid,previous_pid=old)
        atomic(L/"wave4-watch-window.json",json.dumps(window))
        print(json.dumps(window))
if __name__=="__main__":
    main()
