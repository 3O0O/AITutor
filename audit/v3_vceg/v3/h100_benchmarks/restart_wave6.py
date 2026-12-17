import fcntl,json,os,subprocess,time
from pathlib import Path
from inventory import P
L=P/"logs"
with (L/"dispatch.lock").open("a") as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    w=json.loads((L/"wave4-watch-window.json").read_bytes())
    assert w["pid"]==1446270 and not Path("/proc/1446270/cmdline").exists() and time.time()<w["deadline_epoch"]
    assert (L/"wave6-mtb-hold.json").is_file()
    fcntl.flock(lock,fcntl.LOCK_UN)
    with (L/"wave4-coordinator.log").open("a") as log:
        p=subprocess.Popen(["python3","-Bu","src/h100_benchmarks/advance.py","--watch-minutes","720"],cwd=P,
             env=dict(os. environ,WAVE_WATCH_END_EPOCH=str(w["deadline_epoch"])),stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
    time.sleep(1)
    assert p.poll() is None
    for n in ("wave3","wave4","wave5","wave6"):(L/(n+"-coordinator.pid")).write_text(str(p.pid)+"\n")
    w.update(pid=p.pid,previous_pid=1446270)
    (L/"wave4-watch-window.json").write_text(json.dumps(w))
    print("Coordinator",p.pid,"deadline",w["deadline_epoch"])
