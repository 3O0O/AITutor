from pathlib import Path
import json,random
def rows(f,n):
 d={}
 for s in Path(f).read_text().splitlines():
  x=s.split('\t');assert len(x)==n and x[0] not in d
  d[x[0]]=x[1:]
 return d
def blind():
 l=rows("blind/lessons.tsv",5);e=rows("exams/transfer.tsv",7)
 assert len(l)==32 and set(l)==set(e)
 rng=random.Random(2541);key={}
 for j in range(3):
  with open('blind/qc%d.jsonl'%j,'x') as f:
   for k in list(l)[j::3]:
    a=[l[k][0],e[k][0],e[k][3]]
    idx=[0,1,2];rng.shuffle(idx);key[k]=idx
    print(json.dumps([k]+[a[i] for i in idx]),file=f)
 Path('exams/qckey.json').write_text(json.dumps(key))
if __name__=='__main__':blind()
