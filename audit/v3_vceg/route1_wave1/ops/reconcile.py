"""Pull completed judge allocations only, with separate handling of scheduler withdrawals."""
from pull import *
def save(t,raw):
 if t.exists():assert t.read_text()==raw
 else:t.write_text(raw)
def main():
 for f in sorted((ROOT/'logs').glob('j*.job')):
  n=f.read_text().strip().split(';')[0]
  assert n.isdigit()
  name=f.stem
  data,r=poll(n)
  if not r or r[0][1]in ('RUNNING','PENDING','COMPLETING','CONFIGURING'):
   print(n,name,'waiting/running');continue
  if r[0][1].startswith('CANCELLED') and len(r)==1:
   assert r[0][3]=='0' and not r[0][4]
   summary=read(f'sacct -j{n} -nP -o JobIDRaw,State,ExitCode,Partition,ElapsedRaw,Start,End,NodeList,AllocTRES,MaxRSS')
   save(ROOT/'results'/name/'accounting.psv',data)
   save(ROOT/'logs'/(n+'.psv'),summary)
   print(n,name,'zero allocation, no batch')
  else:
   if len(r)!=2 or r[1][1] in ('RUNNING','COMPLETING'):continue
   if not (ROOT/'logs'/(n+'.psv')).exists():pull(name)
   else:print(n,name,r[0][1],r[1][1])
if __name__=='__main__':main()
