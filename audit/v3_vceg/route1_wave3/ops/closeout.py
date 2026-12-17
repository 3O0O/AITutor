"""Read-only, post-run reconciliation. Never submit, cancel or modify a job."""
from pull import *
jid=sorted(p.read_text().strip()for p in (ROOT/'logs').glob('*.job'))
assert len(jid)==len(set(jid))==8 and all(i.isdecimal() for i in jid)
assert all((ROOT/'raw'/s/'results.sha256').exists()for s in 'aprm am aq brm bqr bm bll'.split())
jobs=','.join(jid)
out=read('sacct -nP -j'+jobs+' -o JobIDRaw,State,ExitCode,Partition,ElapsedRaw,Start,End,NodeList,AllocTRES,MaxRSS')
receipt={r[0]:r[1:] for r in [x.split('|')for x in out.splitlines()]}
for j in jid:
 if j=='116592':
  assert receipt[j][0]=='TIMEOUT'and receipt[j+'.batch'][:2]==['CANCELLED','0:15']
  continue
 assert all(receipt[i][:2]==['COMPLETED','0:0'] for i in [j,j+'.batch'])
assert set(jid).isdisjoint(read('squeue -h -u <CLUSTER_USER> -o "%i"').split())
with (ROOT/'logs/final_receipts.psv').open('x')as f:f.write(out)
print('verified and no longer queued:',jobs)
