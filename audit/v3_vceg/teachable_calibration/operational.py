"""Supplement to still-frozen accounting.py. Keep literal Slurm status on the complete H7 run."""
from accounting import *
from verify import verify_raw,sha
def main():
 verify_raw()
 d={u[0]:u for u in [s.split('|') for s in Path('logs/sacct.psv').read_text().splitlines()]}
 cpu=job('regrade')
 assert cpu=='116456' and d[cpu][2]=='cpu' and 'gres/gpu' not in d[cpu][9]
 assert all(d[j][3:5]==['COMPLETED','0:0'] for j in (cpu,cpu+'.batch'))
 folder=Path('raw/auditcpu');log=(folder/(cpu+'.out')).read_text()
 assert 'regrade complete' in log and sha('regrade.sbatch')==sha(folder/'regrade.sbatch')
 for line in (folder/'sealed.sha').read_text().splitlines():
  h,f=line.split('  ')
  target=folder/f if f=='regrade.sbatch' or '/results/' in f else Path('/'.join(f.split('/')[2:]))
  assert h==sha(target),f
 rows={};secs=0
 for tag in program:
  k=job(tag);a=d[k];b=d[k+'.batch']
  assert a[1:3]==['calteach','gpu'] and 'gres/gpu=1' in a[9]
  assert b[3:5]==['COMPLETED','0:0']
  if tag=='H7':assert k=='116446' and a[3:5]==['TIMEOUT','0:0']
  else:assert a[3:5]==['COMPLETED','0:0']
  score=Path('raw')/('hard' if tag=='H7' else 'easy')/'results'/(tag+'.score.json')
  assert sha(score)==sha(folder/tag/'results'/score.name)
  assert ('identical '+tag) in log and sha(score) in log
  assert len(read(score))==(1200 if tag=='H7' else 1280)
  secs+=int(a[5])
  rows[tag]=dict(job=k,sec=int(a[5]),submit=a[6],start=a[7],end=a[8],main=a[3:5],batch=b[3:5],cpu_identical=True)
 dt=datetime.fromisoformat
 t0=min(dt(x['submit'])for x in rows.values())
 assert secs<=1440
 out=dict(jobs=rows,allocation_seconds=secs,h100h=secs/3600,balance=6.9261-secs/3600,submission_to_complete_sec=int((max(dt(x['end'])for x in rows.values())-t0).total_seconds()),cpu_regrade=dict(job=cpu,seconds=int(d[cpu][5]),main=d[cpu][3:5],batch=d[cpu+'.batch'][3:5],end=d[cpu][8]))
 put('ledger.json',out);print(out)
if __name__=='__main__':main()
