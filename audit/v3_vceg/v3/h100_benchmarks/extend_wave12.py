"""Hand off the existing production dispatcher and preserve its submitted diagnostic."""
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import time

P = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
L = P / "logs"
args = ["-Bu", "src/h100_benchmarks/advance.py", "--watch-minutes"]

def processes():
    found = {}
    for line in subprocess.check_output(["ps", "-eo", "pid=,args="], text=True).splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[1].split("/")[-1].startswith("python") and parts[2:4] == args[:2]:
            pid = int(parts[0])
            if Path("/proc",str(pid),"cwd").resolve() == P:
                found[pid] = parts[2:]
    return found

def atomic(path, data):
    tmp = path.with_suffix(".overnight-partial")
    tmp.write_text(data)
    tmp.replace(path)

with (L/"wave12-handoff.lock").open("a") as maintenance:
    fcntl.flock(maintenance,fcntl.LOCK_EX)
    old = 2117944
    current = json.loads((L/"wave4-watch-window.json").read_bytes())
    assert current["pid"]==old and processes()=={old:args+["720"]}
    assert json.loads((L/"wave3-diagnostic-request.json").read_bytes())["submitted"]=="113186"
    # Stop between dispatch cycles, when the single-threaded parent is sleeping.
    for _ in range(200):
        where=Path(f"/proc/{old}/wchan").read_text().strip()
        if "sleep" in where or where=="do_select":
            os.kill(old,signal.SIGSTOP)
            if not Path(f"/proc/{old}/task/{old}/children").read_text().strip():break
            os.kill(old,signal.SIGCONT)
        time.sleep(.1)
    else:raise RuntimeError("could not confirm dispatcher idle")
    os.kill(old,signal.SIGTERM)
    os.kill(old,signal.SIGCONT)
    with (L/"dispatch.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        assert not processes()
        start=time.time()
        deadline=start+1080*60
        fcntl.flock(lock,fcntl.LOCK_UN)
        with (L/"wave4-coordinator.log").open("a") as log:
            proc=subprocess.Popen(["python3",*args,"1080"],cwd=P,env=dict(os. environ,WAVE_WATCH_END_EPOCH=str(deadline)),
                  stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        time.sleep(1)
        assert proc.poll() is None and processes()=={proc.pid:args+["1080"]}
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:pass
        else:raise RuntimeError("new dispatcher did not hold dispatch.lock")
        update=dict(pid=proc.pid,previous_pid=old,start_epoch=start,deadline_epoch=deadline,watch_minutes=1080)
        for file in L.glob("wave*-coordinator.pid"):
            if file.read_text().strip()==str(old):atomic(file,str(proc.pid)+"\n")
        atomic(L/"wave4-watch-window.json",json.dumps(update))
        atomic(L/"wave12-overnight-handoff.json",json.dumps(update))
        print(json.dumps(update))
