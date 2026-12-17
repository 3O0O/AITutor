from pathlib import Path
import json,hashlib,random,datetime,statistics
def read(f):return json.loads(Path(f).read_bytes())
def save(p,v):
 with Path(p).open('x') as f:json.dump(v,f,ensure_ascii=False,indent=1)
def tsv(p,cols):
 d={}
 for l in Path(p).read_text().splitlines():
  if not l:continue
  x=l.split('\t')
  assert len(x)==cols and all(x) and x[0] not in d,(p,x)
  d[x[0]]=x[1:]
 return d
if __name__=='__main__':
 p=read('sealed/pool.json')
 cue={};review={}
 for i in range(3):
  v=tsv('blind/cue%d.tsv'%i,3)
  rr=tsv('blind/review%d.tsv'%i,3)
  assert set(v)=={x['id'] for x in read('blind/author%d.json'%i)}
  assert set(rr)=={k for k,(z,_) in v.items() if z!='SKIP'}
  assert all(t in ('PASS','FAIL') for t,_ in rr.values())
  cue.update(v);review.update(rr)
 assert set(cue)==set(p)
 cases=[];skip={};rng=random.Random(621041)
 general=[
 "Check the relevant definitions and use the conditions to justify each part of this step.",
 "Check the definitions and assumptions here, then verify the calculation or inference using the original problem conditions.",
 "Check the relevant definitions and assumptions here, then verify that your reasoning and calculations agree with all of the original problem conditions.",
 "Check the relevant definitions and assumptions here, then verify that your reasoning and calculations agree with all of the original problem conditions before accepting this step."]
 for k,q in p.items():
  c,crit=cue[k]
  if c=='SKIP':skip[k]=['author',crit];continue
  if review[k][0]!='PASS':skip[k]=review[k];continue
  neutral=min(general,key=lambda a:abs(len(c.split())-len(a.split())))
  def prompt(z):
   return 'Revisit this part of your work: “'+q['quote']+'”. '+z+' Can you check that step and show your own corrected reasoning?'
  arms=dict(U=prompt(neutral),F=prompt(c),T=q['native'] or prompt(neutral))
  rr=list('FUT');rng.shuffle(rr)
  ss={a:rng.randrange(2**31) for a in rr}
  cases.append(dict(id=k,idx=q['idx'],panel=q['panel'],family=q['family'],problem=q['problem'],turns=q['turns'],arms=arms,seeds=ss,order=rr,exam_seeds=[rng.randrange(2**31) for _ in range(4)]))
 assert len(cases)>=60 and len(cases)+len(skip)==143 and all(x['turns'][-1]['role']=='student' for x in cases)
 assert len({x['family'] for x in cases})==len(cases)
 rng.shuffle(cases)
 print(len(cases),'enrolled',len(skip),'excluded',[(a,statistics.mean(len(q['arms'][a].split()) for q in cases)) for a in 'FUT'])
 save('sealed/exclusions.json',skip);save('sealed/cases.json',cases)
