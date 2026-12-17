"""Automatic closed, score-free attendance. Never starts an exam."""
from packet import *
def step():
 ids={p.stem:p.read_text().strip() for p in (W/'logs').glob('*.job')if p.stem[0]in'tj'}
 assert len(ids)==len(set(ids.values()))
 rows=read('sacct -nP -j'+','.join(ids.values())+' -o JobIDRaw,State,ExitCode,ElapsedRaw,AllocTRES')
 state={r[0]:r for r in (x.split('|')for x in rows.splitlines())}
 msg=' '.join(n+'='+state.get(j,['','unknown'])[1]for n,j in sorted(ids.items()))
 f=Path('logs/phase1.txt')
 if not f.exists() or not f.read_text().splitlines()[-1].endswith(msg):
  with f.open('a')as z:print(datetime.now(),msg,file=z)
  print(datetime.now(),msg,flush=True)
 finished=set()
 for n,j in sorted(ids.items()):
  p=W/'raw'/n
  if any(k not in state or state[k][1] not in ['COMPLETED','FAILED','CANCELLED','TIMEOUT','OUT_OF_MEMORY','PREEMPTED','NODE_FAIL']for k in [j,j+'.batch']):continue
  if not (p/'results.sha256').exists():
   status=pull(n)
   if status==2:continue
   assert status==0,(n,status)
  q,se=secure(n)
  if n[0]=='t':
   i=int(n[1:]);assert data(p/'stage.json')['blocks']==blocks[i]
   if n=='t0'and not Path('logs/teach_probe.json').exists():
    t=rehearse(p,se);dump('logs/teach_probe.json',t);print(t,flush=True)
   assert data('logs/teach_probe.json')['pass']
   if not Path('logs/'+n+'.issued').exists():
    for b in blocks[i]:issue(b)
    dump('logs/'+n+'.issued',dict(time=str(datetime.now()),blocks=blocks[i],n=8*len(blocks[i])))
  else:assert vote_check(int(n[-1]))==384
  finished.add(n)
 if 't0' not in finished:return False
 for i in [1,2,3]:
  if 't'+str(i) not in ids and checkalloc()<3:
   assert reserved()+sum([900,900,840][i-1:])+849+4908+300<10800
   teach(i)
 for i in (1,2,0):
  if 'j'+str(i) not in ids and 't'+str(i)in finished and (i!=0 or 't3'in finished)and checkalloc()<3:
   assert reserved()+480*(3-sum(1 for p in Path('logs').glob('j*.job')))+4908+240<10800
   judge(i)
 return len(finished)==7
if __name__=='__main__':
 reg()
 for _ in range(1000):
  if step():break
  time.sleep(18)

