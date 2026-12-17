"""One-time handoff on <CLUSTER_HOST>. The replacement hold is authored on the Mac."""
import fcntl, hashlib, os, signal, subprocess, time
from pathlib import Path

root = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
assert Path.cwd() == root and os.uname().nodename == "<CLUSTER_HOST>"
log = root / "logs"
lock = log / "dispatch.lock"
hold = log / "phase1-hold.json"
old = 4083706
os.umask(0o077)
def check_owner():
    processes = subprocess.check_output(["ps","-u","<CLUSTER_USER>","-o","pid=,comm=,args="], text=True)
    return [line.split() for line in processes.splitlines() if line.split()[1].startswith("python") and any(x.endswith("/advance.py") or x == "advance.py" for x in line.split()[2:])]
def validate():
    assert not (log/"dispatch-intent.json").exists()
    assert all(f.resolve()==f and f.is_file() for f in (lock,hold,log/"phase1-coordinator.pid"))
    assert hashlib.sha256(hold.read_bytes()).hexdigest()=="6d91a9211e26d2ae5e86b596bb5b2891621eacdc0355d83639f921554cd4080f"
    assert hashlib.sha256((root/"src/h100_benchmarks/advance.py").read_bytes()).hexdigest()=="b0a9eebad550e20d51272bc86c3c975af2ba341f6e62ce80676ce9777478a9a1"
    assert (log/"phase1-coordinator.pid").read_text().strip()==str(old)
validate()
assert check_owner()==[[str(old),"python3","python3","-Bu","src/h100_benchmarks/advance.py","--watch-minutes","1440","--phase1"]]
with lock.open("r+") as fd:
    assert fd.read().strip()==str(old)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        pass
    else:
        raise RuntimeError("expected live owner")
    assert not subprocess.check_output(["ps","-u","<CLUSTER_USER>","-o","ppid="],text=True).split().count(str(old))
    print("TERM verified coordinator",old,flush=True)
    os.kill(old,signal.SIGTERM)
    for _ in range(100):
        try:
            os.kill(old,0)
        except ProcessLookupError:
            break
        time.sleep(.1)
    else:
        raise RuntimeError("owner did not exit")
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert not check_owner() and os.fstat(fd.fileno()).st_ino==lock.stat().st_ino
    validate()
    tmp=log/"phase1-hold.speedup-1-2.new"
    with tmp.open("xb") as out:
        out.write(new_hold)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp,hold)
    fd.seek(0)
    fd.truncate()
    fd.flush()
    print("same dispatch.lock inode",lock.stat().st_ino,"hold installed under exclusive flock",hashlib.sha256(hold.read_bytes()).hexdigest())
    assert new_hold == hold.read_bytes()
