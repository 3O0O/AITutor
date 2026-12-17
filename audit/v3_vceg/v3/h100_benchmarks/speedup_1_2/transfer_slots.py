"""One-time <CLUSTER_HOST> handoff, invoked from the Mac after the release gate."""
from pathlib import Path
import fcntl, hashlib, json, os, subprocess, time

root=Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
assert Path.cwd()==root and os.uname().nodename=="<CLUSTER_HOST>"
logs=root/"logs"
lock=logs/"dispatch.lock"
watch=logs/"speedup-1-2-coordinator.log"
pidfile=logs/"phase1-coordinator.pid"
os.umask(0o077)
def read(*cmd):
    return subprocess.check_output(cmd,text=True,stderr=subprocess.STDOUT,timeout=20).strip()
def owners():
    return [line.split()[0] for line in read("ps","-u","<CLUSTER_USER>","-o","pid=,comm=,args=").splitlines()
            if line.split()[1].startswith("python") and any(Path(x).name=="advance.py" for x in line.split()[2:])]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def atomic(path,data):
    assert path.resolve()==path
    tmp=path.with_name(path.name+".speedup.new")
    with tmp.open("x") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)
def account(job):
    return read("sacct","-nXP","-j",job,"-o","JobIDRaw,JobName,User,State,ElapsedRaw,AllocCPUS,Start")
def queue():
    return read("squeue","-h","-u","<CLUSTER_USER>","-o","%i|%j|%T|%M|%l|%r|%k|%Z")
allowed={
    "114519":("lt-h100-wave1","lt-baselines Qwen2.5-7B-Instruct"),
    "114541":("edurl-wave1",f"eduardo post --trajectories {root}/outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/Eduardo-4b/sealed.jsonl")
}
assert all(p.resolve()==p for p in (logs,lock,watch,pidfile))
assert not watch.exists() and pidfile.read_text().strip()=="4083706"
assert sha(logs/"phase1-hold.json")==hold_sha
assert not (logs/"dispatch-intent.json").exists()
assert set(allowed).isdisjoint({"114487","114513"})
for name,expected in production.items():
    assert sha(root/"src/h100_benchmarks"/name)==expected
assert sha(root/"wave18-releases"/build/"SHA256SUMS")==build
with lock.open("r+") as handle:
    fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert not lock.read_text().strip() and not owners()
    journal={r["id"]:r for r in map(json.loads,(logs/"submissions.jsonl").read_text().splitlines())}
    print(read("date","-Is"),"exclusive dispatch.lock",lock.stat().st_ino)
    for job,(name,role) in allowed.items():
        record=journal[job]
        assert record["key"]==role and record["run"]["key"]==role
        assert record["run_sha256"]==hashlib.sha256(json.dumps(record["run"],sort_keys=True).encode()).hexdigest()
        marker=logs/f"deferred-pending-{job}.json"
        assert not marker.exists() and not marker.is_symlink()
        before=account(job)
        row=before.split("|")
        current=[line.split("|") for line in queue().splitlines() if line.startswith(job+"|")]
        if (len(row)!=7 or row[:6]!=[job,name,"<CLUSTER_USER>","PENDING","0","0"]
                or len(current)!=1 or len(current[0])!=8 or current[0][:4]!=[job,name,"PENDING","0:00"]
                or current[0][6:]!=[record["uuid"],str(root)]):
            print("SKIPPED",job,before,flush=True)
            continue
        print("verified","|".join(current[0][:6]),"journal and cwd match",flush=True)
        subprocess.run(["scancel","--state=PENDING",job],check=True,timeout=20)
        for retry in range(18):
            after=account(job)
            state=after.split("|")
            if len(state)==7 and state[3].startswith("CANCELLED") and state[4:6]==["0","0"]:
                assert state[:3]==row[:3]
                atomic(marker,json.dumps(dict(record,reason="Wave 18-v2 main-method priority",accounting=after),sort_keys=True)+"\n")
                print(marker.name,after,flush=True)
                break
            if len(state)==7 and state[3]=="RUNNING":
                print("started before cancellation",job,flush=True)
                break
            time.sleep(.5)
        else:
            print("reconcile",job,after,flush=True)
    assert not owners() and not (logs/"dispatch-intent.json").exists()
with watch.open("xb") as output:
    env=os. environ.copy()
    env.pop("WAVE_WATCH_END_EPOCH",None)
    proc=subprocess.Popen(["nohup","python3","-Bu","src/h100_benchmarks/advance.py","--watch-minutes","1440","--phase1"],
                          stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,env=env,start_new_session=True,close_fds=True)
for i in range(60):
    lines=watch.read_text().splitlines()
    if proc.poll() is not None:
        raise RuntimeError("watcher exited")
    if len(lines)>=2 and "phase1 hold all legacy dispatch" in lines[-1]:
        break
    time.sleep(.25)
assert owners()==[str(proc.pid)] and lock.read_text().strip()==str(proc.pid)
assert lines[0].startswith(f"coordinator {proc.pid} ") and float(lines[0].split()[5])-float(lines[0].split()[3])==86400
assert "phase1 hold all legacy dispatch" in lines[-1]
assert subprocess.run(["flock","-n",str(lock),"true"]).returncode==1
atomic(pidfile,str(proc.pid)+"\n")
print(lines[0],lines[-1],sep="\n")
print("exclusive flock, sole watcher",proc.pid,"24h")
