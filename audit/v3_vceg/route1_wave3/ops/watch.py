from submit import *
import datetime
os.chdir(W)
def tick():
 jid={p.stem:p.read_text().strip() for p in (W/'logs').glob('*.job')}
 assert all(j in jobs for j in jid)and len(jid)==len(set(jid.values()))
 acct=read('sacct -nP -j'+','.join(sorted(jid.values()))+' -o JobIDRaw,State,ExitCode,ElapsedRaw,AllocTRES')
 rows={r[0]:r for r in (l.split('|')for l in acct.splitlines())}
 summary=' '.join(n+'='+rows.get(j,['','unknown'])[1] for n,j in sorted(jid.items()))
 p=W/'logs/timeline.txt'
 if not p.exists() or not p.read_text().splitlines()[-1].endswith(summary):
  m=str(datetime.datetime.now())+' '+summary;print(m,flush=True)
  with p.open('a')as f:print(m,file=f)
 done={}
 for n,j in jid.items():
  if not all(k in rows and rows[k][1]in ('COMPLETED','FAILED','TIMEOUT','NODE_FAIL','CANCELLED','OUT_OF_MEMORY','PREEMPTED')for k in [j,j+'.batch']):continue
  ok=all(rows[k][1:3]==['COMPLETED','0:0']for k in [j,j+'.batch'])
  path=W/'raw'/n
  if not ((path/'accounting.psv').exists()and ((path/'results.sha256').exists()if ok else(path/('gate-'+j+'.err')).exists())):
   rc=pull(n)
   if rc==2:continue
   assert rc==(0 if ok else 3)
  if not ok:raise SystemExit('check failure '+n)
  assert int(rows[j][3])<=jobs[n][1]
  done[n]=1
 current=read('squeue -u <CLUSTER_USER> -h -o "%i %P"').splitlines()
 if len(current)<3:
  if 'brm'in done and 'bll'not in jid and not any('debug'in s for s in current):
   submit('bll');return False
  for n in ['bq','bm']:
   if 'brm'in done and n not in jid:
    submit(n);return False
 return set(done)==set(jobs)
if __name__=='__main__':
 for _ in range(int(sys.argv[1])):
  if tick():break
  time.sleep(19)
