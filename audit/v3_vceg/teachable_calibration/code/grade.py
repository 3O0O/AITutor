import os,sys,hashlib,json
from pathlib import Path
root=Path(os. environ['ROOT'])
sys.path.insert(0,str(root/'src/h100_benchmarks'))
from eduardo_score import grader
grade=grader()
name,data=sys.argv[1:];dest='results/'+name+'.'
def read(p):return json.loads(Path(p).read_bytes())
src=read('inputs/'+data+'_gold.json')
tests=read('exams/'+data+'.json')
scores=[]
for row in read(dest+'cold.json')+read(dest+'final.json'):
 k,m,r,a=[row[j] for j in ['k','m','r','a']]
 ans=src[k] if a=='C' else tests[k][m]['answer']
 sc=dict(k=k,m=m,r=r,a=a);tmp={}
 for judge in ['closed','natural800','natural']:
  t=row[judge]
  if t not in tmp:
   val=grade(t,str(ans));assert not (val['acc'] and val['incorrect_format'])
   tmp[t]='H' if val['acc'] else 'M' if val['incorrect_format'] else 'W'
  sc[judge]=tmp[t]
 scores.append(sc)
assert len(scores)==len(src)*40
p=Path(dest+'score.json')
with p.open('x') as f:json.dump(scores,f,separators=(',',':'))
print('CAL scored',name,len(scores),hashlib.sha256(p.read_bytes()).hexdigest())
