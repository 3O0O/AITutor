"""Seal sacct after all allocated tasks settle. No job mutations."""
from pull import *
W=ROOT;os.chdir(W)
waiting=W/'custody/waiting'
ids=[(waiting/'jrm.job').read_text().strip()]
jobs={f.read_text().strip():f.stem for f in (W/'logs').glob('*.job')}
ids+=list(jobs)
assert len(ids)==len(set(ids))and all(j.isdecimal()for j in ids)
st=read('sacct -j'+','.join(sorted(ids))+' -nP -o JobIDRaw,State,ExitCode,Partition,ElapsedRaw,Start,End,NodeList,AllocTRES,MaxRSS')
rows={x[0]:x for x in [z.split('|')for z in st.splitlines()]}
assert all(rows[j][1].split()[0]in ['COMPLETED','FAILED','TIMEOUT','CANCELLED','PREEMPTED','OUT_OF_MEMORY','NODE_FAIL'] for j in ids)
assert not (set(read('squeue -h -u <CLUSTER_USER> -o "%i"').split())&set(ids))
for j,n in jobs.items():
 state=rows[j][1]
 if rows[j][4]=='0'and state.startswith('CANCELLED')and not rows[j][8]:
  assert j+'.batch'not in rows
  s,r=poll(j);assert len(r)==1
  (W/'results'/n/'accounting.psv').write_text(s)
  (W/'logs'/(j+'.psv')).write_text('|'.join(rows[j])+'\n')
 else:
  assert j+'.batch'in rows and (W/'logs'/(n+'.pulled')).exists()
(W/'logs/final_receipts.psv').write_text(st)
print('Receipts sealed:',len(ids))
