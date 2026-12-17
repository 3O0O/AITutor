from freeze import *
from collections import defaultdict,Counter
cases=read('sealed/cases.json')
replies=read('raw/students.json')
rows={(z['id'],z['arm']):z for z in replies}
assert len(replies)==len(rows)==len(cases)*3
rng=random.Random(309585)
cues={k:v for i in range(3) for k,v in tsv('blind/cue%d.tsv'%i,3).items()}
packs=[[] for _ in range(10)]
key={};dkey={}
def obj(c,a):
 i=c['id'];r=rows[i,a];assert r['seed']==c['seeds'][a]
 return dict(problem=c['problem'],history=[[z['role'][0],z['content']] for z in c['turns'][1:]],quote=read0[i]['quote'],criterion=cues[i][1],response=r['text'])
read0=read('sealed/pool.json')
n=len(cases)
seq=list(range(3*n));rng.shuffle(seq)
for num,c in enumerate(cases):
 order=list('TFU');rng.shuffle(order)
 for j,a in enumerate(order):
  x='A%04d'%(seq.pop()+1)
  slot=(num%3)*3+j
  packs[slot].append(dict(id=x,**obj(c,a)))
  key[x]=[c['id'],a,slot]
for j,c in enumerate(rng.sample(cases,__import__('math').ceil(n*.30))):
 a=rng.choice('TFU');x='R%04d'%(j+1)
 packs[9].append(dict(id=x,**obj(c,a)))
 dkey[x]=[c['id'],a,9]
for j,z in enumerate(packs):
 rng.shuffle(z)
 save('blind/g%d.json'%j,z)
 assert len(set(key0[t['id']][0] for t in z for key0 in [key if j<9 else dkey]))==len(z)
save('sealed/key.json',key);save('sealed/dkey.json',dkey)
print(n,[len(x) for x in packs])
