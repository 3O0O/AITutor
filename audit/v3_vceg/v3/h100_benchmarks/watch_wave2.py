"""Keep the local handoff current while the requested Slurm jobs wait or run."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import time

H = Path(__file__).resolve().parent


def completed(job, ledger):
    return all(ledger.get(key) == ("COMPLETED","0:0") for key in (job,job+".batch"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=int, required=True)
    args = parser.parse_args()
    lock = (H/".wave2-harvest.lock").open("a+")
    fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()
    until = time.monotonic()+60*args.minutes
    previous = None
    while time.monotonic() < until:
        run = subprocess.run(["bash",str(H/"harvest_wave2.sh")],capture_output=True,text=True)
        if run.returncode:
            print(time.strftime("%FT%T"),"snapshot failed",run.returncode,flush=True)
        else:
            s = json.loads((H/"wave2_inventory.json").read_text())
            ledger = {v[0]:(v[3],v[4]) for v in (line.split("|") for line in s["acct"].splitlines())}
            full = [v[0] for v in (line.split("|") for line in s["queue"].splitlines()[1:]) if v[2]=="RUNNING" and "nvidia_h100_80gb" in v[3]]
            proven = s.get("omni-canary.json",{}).get("job")
            finished = bool(proven and completed(proven,ledger) and all(k in s for k in (
                "canary.json","port-canary.json","rm-canary.json","vllm-canary.json")))
            state = (s["queue"],finished)
            if state != previous:
                print(s["as_of_wave2"],"regular H100s",full,"debug receipts complete",finished,flush=True)
                previous = state
            if finished and len(full)==3:
                print("Three running H100s and debug completion verified",flush=True)
                return
        time.sleep(120)


if __name__=="__main__":
    main()
