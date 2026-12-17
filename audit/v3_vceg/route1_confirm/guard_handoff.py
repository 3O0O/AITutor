"""A single bounded continuation of the approved Mac connection helper.
No scheduler calls. No master/guard termination. No private output forwarding.
"""
import datetime,json,subprocess,time,pathlib,os
P=pathlib.Path(__file__).resolve().parent
M=pathlib.Path('<HOME>/Desktop/local_lab')
S=[str(M/'local_project/.venv/bin/python'),'-B',str(M/'server-workflow/slurm_connection_watch.py')]
def helper(*args):
 r=subprocess.run(S+list(args),cwd=M,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
 return json.loads(r.stdout)
def emit(d):
 print(datetime.datetime.now().astimezone().isoformat(timespec='seconds'),{k:d.get(k)for k in ('state','online','watch_running','stop_by_epoch','started_new_watch')},flush=True)
def pending():
 if (P/'protocol/ready.sha256').exists() or all((P/f'logs/e{i}.accept').exists()for i in range(4)):return False
 pid=(P/'logs/chain_once.pid').read_text().strip()
 if not pid.isdecimal() or pid!='77221':return False
 r=subprocess.run(['ps','-p',pid,'-o','command='],capture_output=True,text=True)
 return r.returncode==0 and any(v in r.stdout for v in ('chain_once.py','ops/exam.py run'))
if __name__=='__main__':
 t=helper('status');emit(t)
 end=t['stop_by_epoch']
 assert t['online'] and t['watch_running'] and abs(end-1797493391.325334)<.01
 while pending() and time.time()<end+2:time.sleep(min(25,max(.5,end+2-time.time())))
 if pending() and end<=time.time()<=end+120:
  e=helper('status');emit(e)
  if e['state']=='expired'and not e['watch_running'] and e['stop_by_epoch']==end and pending():
   emit(helper('start','--hours','6'))

