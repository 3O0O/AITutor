"""Read-only window handoff. No submission, cancellation, data or outcome access."""
import datetime, re, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode=True
w=Path(__file__).resolve().parent
sys.path.insert(0,str(w/'ops'))
from pull import read
jobs={p.stem:p.read_text().strip()for p in sorted((w/'logs').glob('*.job'))}
assert jobs and all(re.fullmatch(r'[jte]\d+',n)and j.isdecimal()for n,j in jobs.items())
assert len(jobs)==len(set(jobs.values()))
fmt='JobIDRaw,State,ExitCode,ElapsedRaw,Partition'
rows=read('sacct -nP -j'+','.join(jobs.values())+' -o '+fmt)
state={u[0]:u for u in (line.split('|')for line in rows.splitlines())}
print('LOCAL',datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
print('stage job main exit elapsed batch exit local_pull')
total=0;rolling=0
for n,j in jobs.items():
 m=state.get(j,[j,'unreported','-',0,'-']);b=state.get(j+'.batch',['','unreported','-'])
 print(n,j,*m[1:4],*b[1:3],int((w/'raw'/n/'results.sha256').is_file()))
 if m[1]in ('RUNNING','COMPLETING'):rolling+=int(m[3])
 elif m[1]not in ('PENDING','unreported'):total+=int(m[3])
print(f'Final main seconds {total}. Running seconds {rolling}. Unspent incl running debit {10800-total-rolling} seconds in cap. Stage balance {6.7214-(5990+total+rolling)/3600:.9f} h.')
print('Signed blind packs',*[len(list((w/'protocol').glob(f'r{i}_b??.sha256')))for i in (1,2)])
print('Locks present (not verified)',*[n for n in ('predictions.sha256','release_beta.json','ready.sha256')if(w/'protocol'/n).is_file()])
print(read('squeue -u <CLUSTER_USER> -h -o "%i %P %T %M %S %R";squeue -h -p gpu,debug -t R -o "%P %b" | sort | uniq -c').strip())

