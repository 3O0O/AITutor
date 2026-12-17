from common import *
def sealed():
 check(W/'logs/reg.sha256');check(W/'protocol/PREREG.sha256')
 counts={}
 for n in (1,2):
  ids=[]
  for j in range(8):
   b=W/'blind'/('r'+str(n))
   pk=get(b/('part%d.json'%j))
   z=(b/('grades%d.tsv'%j)).read_text().splitlines()
   assert len(z)==len(pk)==8
   for row,item in zip(z,pk):
    cols=row.split('\t');assert len(cols)==12 and all(v.strip()for v in cols)
    assert cols[0]==item['id'] and len(cols[1])==1 and cols[1]in 'ECIU'
    for i in (3,6,9):
     assert len(cols[i])==len(cols[i+1])==1 and cols[i]in 'SNEU'and cols[i+1]in ('DWMFU'if cols[1]=='E'else'X')
    ids.append(cols[0])
  assert len(set(ids))==64;counts[n]=len(ids)*3
 return dict(rows=sum(counts.values()),rubric=sha(W/'blind/rubric.txt'),raters=counts,context='2 independent fresh threads, same LLM family')
if __name__=='__main__':save(sys.argv[1],sealed())
