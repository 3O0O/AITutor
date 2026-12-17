"""Read ONLY the 32 leading entries, one unbuffered byte per read, no lookahead beyond entry 32.
Producer freeze.py wrote split, lessons, gold dev-first; exam explicitly loops dev then test."""
import json,hashlib
from pathlib import Path
prev=Path('../final_gate')
def prefix(name):
 d={}
 with (prev/name).open('rb',buffering=0) as f:
  def b():
   x=f.read(1);assert x
   return x
  def nextb():
   x=b()
   while x in b' \n\t\r':x=b()
   return x
  assert nextb()==b'{'
  for ix in range(32):
   if ix:assert nextb()==b','
   assert nextb()==b'"'
   key=b''
   while True:
    x=b()
    if x==b'"':break
    key+=x
   k=key.decode()
   assert len(k)==4 and k.startswith('S') and k not in d
   if name!='inputs/split.json':assert k in dev
   assert nextb()==b':'
   x=nextb();v=x
   if x==b'"':
    assert name=='inputs/split.json' and b''.join(b()for _ in range(4))==b'dev"'
    v=b'"dev"'
   elif x in (b'{',b'['):
    depth=1;quoted=False;esc=False
    while depth:
     x=b();v+=x
     if esc:esc=False
     elif quoted and x==b'\\':esc=True
     elif x==b'"':quoted=not quoted
     elif not quoted:depth+=(x in (b'[',b'{'))-(x in (b']',b'}'))
   else:
    assert name=='inputs/gold.json'
    while True:
     c=b()
     if c==b',':
      if ix<31:f.seek(-1,1)
      break
     v+=c
    assert v.isdigit()
   d[k]=json.loads(v)
  print(name,len(d),'end byte',f.tell())
 return d
dev=prefix('inputs/split.json')
assert len(dev)==32 and set(dev.values())=={'dev'}
for name,out in [('inputs/lessons.json','inputs/easy.json'),('inputs/gold.json','inputs/easy_gold.json'),('hidden/exam.json','exams/easy.json')]:
 d=prefix(name);assert set(d)==set(dev)
 with open(out,'x') as g:json.dump(d,g,ensure_ascii=False,indent=1)
