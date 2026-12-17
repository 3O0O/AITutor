"""Local read-only polling of the one recorded job, then CPU verification and allow-listed retrieval."""
import subprocess,time,json,sys
from pathlib import Path
from retrieve import SSH,retrieve
P='<CLUSTER_DATA_ROOT>/projects/acl-main-vceg'
def query(command):
    return subprocess.check_output([str(SSH),'exec','slurm','--','bash','-c','set -eu; cd '+P+'; r=option1-runs/stage1_wave1; test "$(cat "$r/job.id")" = 115061; '+command],
                                   text=True,timeout=120)
def watch():
    last=''
    while True:
        try:
            result=query("""sacct -nP -j 115061 --format=JobIDRaw,State,ExitCode
echo '---'
squeue -h -u "$USER" -o '%i|%T|%S|%r' | awk -F'|' '$1==115061 {print}'
if test -s "$r/progress.json"; then cat "$r/progress.json";fi""")
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError):
            time.sleep(120)
            continue
        state,detail=result.split('---\n')
        jobs={x.split('|')[0]:x.split('|')[1:3] for x in state.splitlines() if x}
        if result!=last:
            print(time.strftime('%Y-%m-%dT%H:%M:%S'),result.strip(),flush=True)
            last=result
        if not jobs or '115061' not in jobs:
            time.sleep(60)
        elif jobs['115061'][0] in ('PENDING','CONFIGURING'):
            time.sleep(120)
        elif jobs['115061'][0] in ('RUNNING','COMPLETING','SUSPENDED','STAGE_OUT'):
            time.sleep(30)
        elif jobs['115061']==['COMPLETED','0:0']:
            if jobs.get('115061.batch')==['COMPLETED','0:0']:
                print(query('bash option1-code/wave1/finalize.sh'),flush=True)
                retrieve()
                return
            if '115061.batch' not in jobs or jobs['115061.batch'][0]=='RUNNING':
                time.sleep(15)
            else:raise RuntimeError('batch incomplete')
        else:raise RuntimeError('no automatic retry or release for '+str(jobs))
if __name__=='__main__': watch()
