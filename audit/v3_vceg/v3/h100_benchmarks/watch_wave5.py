"""Harvest on Slurm state transitions and periodically while waiting for the one debug job."""
import fcntl
import json
from pathlib import Path
import shlex
import subprocess
import time

H=Path(__file__).resolve().parent
PROJECT="<CLUSTER_DATA_ROOT>/projects/acl-main-vceg"
SSH=["ssh","-F","/dev/null","-S",str(Path.home()/".ssh/<SSH_SOCKET>"),
     "-o","ControlMaster=no","-o","BatchMode=yes","-o","ProxyCommand=false","-o","ForwardAgent=no",
     "-o","StrictHostKeyChecking=yes","<CLUSTER_USER>@<CLUSTER_HOST>"]
PROBE="""import json,subprocess
from pathlib import Path
q=json.loads(Path('logs/wave3-diagnostic-request.json').read_bytes())
assert q.get('isolated_wave5')
j=q.get('submitted')
if not j:
    print('waiting|0|')
else:
    rows=subprocess.check_output(['sacct','-nP','-j',j,'-o','JobIDRaw,State,ExitCode'],text=True).splitlines()
    records={a[0]:a[1:] for s in rows if (a:=s.split('|'))}
    f=Path('outputs/wave5-diagnostics')/j
    print('|'.join([records.get(j,['PENDING'])[0],str(len(list(f.glob('[0-9][0-9].json')))),j]))
"""


def main():
    with (H/".wave5-harvest-watch.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        last=None
        refreshed=0
        while True:
            try:
                result=subprocess.check_output(SSH+["cd "+shlex.quote(PROJECT)+" && python3 -B -"],
                                               input=PROBE,text=True,timeout=25).strip()
                state,count,job=result.split("|")
                key=state,int(count)//4,job
                terminal=state not in ("waiting","PENDING","RUNNING","COMPLETING","CONFIGURING","REQUEUED","SUSPENDED")
                if key!=last or time.monotonic()-refreshed>600 or terminal:
                    subprocess.run(["bash","harvest_wave5.sh"],cwd=H,check=True)
                    print(time.strftime("%Y-%m-%d %H:%M:%S"),job,state,count,flush=True)
                    last,refreshed=key,time.monotonic()
                if terminal:
                    return 0 if state=="COMPLETED" else 1
            except (OSError,subprocess.SubprocessError) as exc:
                print(type(exc).__name__,flush=True)
            time.sleep(45)


if __name__=="__main__":
    raise SystemExit(main())
