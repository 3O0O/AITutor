"""Refresh the local handoff when queue, canary, or benchmark metrics change."""
import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import time

H=Path(__file__).resolve().parent
HOST="<CLUSTER_USER>@<CLUSTER_HOST>"
PROJECT="<CLUSTER_DATA_ROOT>/projects/acl-main-vceg"


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--minutes",type=int,required=True)
    args=parser.parse_args()
    lock=(H/".wave3-harvest.lock").open("a+")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    lock.seek(0);lock.truncate();lock.write(str(os.getpid())+"\n");lock.flush()
    ssh=["ssh","-F","/dev/null","-S",str(Path.home()/".ssh/<SSH_SOCKET>"),
         "-o","ControlMaster=no","-o","BatchMode=yes","-o","ProxyCommand=false",
         "-o","ForwardAgent=no","-o","StrictHostKeyChecking=yes",HOST]
    check=(f"cd {PROJECT} && squeue -hu <CLUSTER_USER> -o '%i|%T|%S' && "
           "find outputs/mtb outputs/lt outputs/eduardo -name '*-metrics.json' -printf '%p|%T@\\n' | sort; "
           "stat -c '%n|%Y' outputs/vceg-12item-canary.json outputs/wave3-vllm-parity.json 2>/dev/null; true")
    end=time.monotonic()+args.minutes*60
    previous=None
    while time.monotonic()<end:
        state=subprocess.run(ssh+[check],capture_output=True)
        if state.returncode==0 and state.stdout!=previous:
            run=subprocess.run(["bash",str(H/"harvest_wave3.sh")],capture_output=True)
            print(time.strftime("%FT%T"),"harvest",run.returncode,flush=True)
            if run.returncode==0:
                previous=state.stdout
        time.sleep(min(120,max(0,end-time.monotonic())))
    subprocess.run(["bash",str(H/"harvest_wave3.sh")],check=True)


if __name__=="__main__":
    main()
