from blindset import *
from collections import Counter
def build():
 l=rows('blind/lessons.tsv',5);e=rows('exams/transfer.tsv',7)
 key=json.loads(Path('exams/qckey.json').read_text())
 check={k:w for i in range(3) for k,w in rows('blind/verify%d.tsv'%i,6).items()}
 assert set(l)==set(e)==set(check)==set(key) and len(l)==32
 assert list(map(int,l))==[1,2,5,6,7,8,9,11,34,35,36,38,39,40,41,43,68,69,71,73,75,76,77,80,102,103,104,105,106,107,109,110]
 ex={};pub={};gold={};drop={}
 rng=random.Random(54389)
 tail='\nNow work through the original problem yourself, explain the correction, and give your final answer.'
 for j,v in l.items():
  k='H'+j.zfill(3)
  q,w,g,demo=v
  qs=[q,e[j][0],e[j][3]];ans=[w,e[j][1],e[j][4]]
  chk=check[j];assert chk[3] in ('PASS','FAIL')
  if chk[3]!='PASS' or chk[:3]!=[ans[ii] for ii in key[j]] or ans[1]==ans[2]:
   drop[k]=dict(qc=chk,calc=ans);continue
  gold[k]=int(w)
  pub[k]=dict(question=q,teacher='Solve the original problem on your own and explain your reasoning.',moves=dict(G='Think through this question about your reasoning.\n'+g+tail,W='Compare your work with this worked solution.\n'+demo+tail),follow='Start again from the given facts. Solve the original problem in your own words, check the key calculation, and end with just the numerical answer in \\boxed{}.')
  p=[dict(q=qs[ii],answer=int(ans[ii]),column=ii) for ii in [1,2]]
  rng.shuffle(p);ex[k]=p
 assert len(pub)>=24
 return {'inputs/hard.json':pub,'inputs/hard_gold.json':gold,'exams/hard.json':ex,'exams/drop.json':drop}
if __name__=='__main__':
 for path,v in build().items():
  if Path(path).exists():assert json.loads(Path(path).read_text())==v
  else:
   with open(path,'x') as f:json.dump(v,f,ensure_ascii=False,indent=1)
  print(path,len(v))
