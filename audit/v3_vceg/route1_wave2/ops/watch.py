"""Operator-assisted polling. No content, analysis, scientific retries or job cancellation."""
import datetime as dt
from flow import *
import mig
def tick():
 stamp=dt.datetime.now();left=(stamp.replace(hour=4,minute=27,second=0)-stamp).total_seconds()
 if stamp.date()!=dt.date(2026,12,17) or left<60:raise SystemExit('stop at time limit')
 logs=W/'logs';jobs={f.stem:f.read_text().strip() for f in logs.glob('*.job')}
 assert len(set(jobs.values()))==len(jobs)and all(v.isdecimal()for v in jobs.values())
 state=read("sacct -nP -j "+','.join(sorted(jobs.values()))+" -o JobIDRaw,State,ExitCode,ElapsedRaw,AllocTRES")
 rows={r[0]:r for r in (z.split('|')for z in state.splitlines())}
 status={n:rows.get(j,['','unknown'])[1] for n,j in jobs.items()}
 brief=' '.join(n+'='+s for n,s in status.items())
 if not (logs/'watch.txt').exists() or not (logs/'watch.txt').read_text().splitlines()[-1].endswith(brief):
  print(stamp,brief,flush=True)
  with (logs/'watch.txt').open('a')as f:print(stamp,brief,file=f)
 known=['COMPLETED','TIMEOUT','CANCELLED','FAILED','OUT_OF_MEMORY','NODE_FAIL','PREEMPTED']
 finished={}
 for n,j in jobs.items():
  if status[n]not in known or j+'.batch'not in rows or rows[j+'.batch'][1]not in known:continue
  home=W/'results'/n
  ok=all(rows[k][1:3]==['COMPLETED','0:0']for k in (j,j+'.batch'))
  if not (logs/(n+'.pulled')).exists():
   args=['ops/mig.py','pull',n] if (logs/(n+'.mig')).exists()else ['ops/pull.py',n]
   result=subprocess.run([sys.executable,'-B',*args])
   if result.returncode==2:continue
   assert result.returncode==(0 if ok else 3)
   store(logs/(n+'.pulled'),dict(job=j,ok=ok))
  finished[n]=ok
 if finished.get('probe')and not (logs/'probe_gate.json').exists():gateprobe()
 active=len(read('squeue -h -u <CLUSTER_USER> -o "%i"').splitlines())
 if (logs/'probe_gate.json').exists():
  a=get(logs/'probe_gate.json')
  if a['passed'] and not (logs/'full_release.json').exists():
   if all(finished.get(k)for k in a['blocks']):
    release()
   elif any(k in finished and not finished[k]for k in a['blocks']):pass
   elif any(k not in jobs for k in a['blocks']) and active<3:
    if left > max(v for k,v in a['wall_s'].items() if k not in jobs)+95:
     go()
     return False
    else:raise SystemExit('Insufficient safe time remaining for discovery')
 if active<3 and 'jrm'in finished and 'jllama'not in jobs and left>540 and not read('squeue -u <CLUSTER_USER> -p debug -h -o "%i"').strip():
  assert int(rows[jobs['jrm']][3])<=510
  mig.stage('jllama')
  return False
 return len(finished)==len(jobs)and 'jllama'in jobs
if __name__=='__main__':
 os.chdir(W)
 for _ in range(int(sys.argv[1])):
  if tick():break
  time.sleep(17)
