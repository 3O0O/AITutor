from screens import *
def checkD():
 d=read('sealed/discovery_key.json');z={}
 for f in range(3):
  packet=read('blind/discovery%d.json'%f)
  ids0={q['id']:q['dialogue'] for q in packet}
  for row in Path('blind/d%d.tsv'%f).read_text().splitlines():
   x,event,ix,quote,reason,conf=row.split('\t')
   k=un(d[x][0])
   assert x not in z and ids0[x]==view(k) and quote in view(k)[int(ix)-1][1],x
   z[x]=dict(key=link(k),tag=d[x][1],event=event,turn=int(ix),quote=quote,note=reason,confidence=conf,H=H(k),M=M(k),Cold=cold(k[-1]))
 assert set(z)==set(d)
 save('discovery_join.json',z)
def get_labels(full=True):
 key=read('sealed/validation_key.json')
 if full:key.update(read('sealed/extra_key.json'))
 if full and full>=2:key.update(read('sealed/replication_key.json'))
 if full==3:key.update(read('sealed/finish_key.json'))
 for f in ('freeze.json','expand_freeze.json','replication_freeze.json','finish_freeze.json'):
  for p,h in read(f).items():assert sha(p)==h,p
 p0={};dups={}
 for f in range(51 if full==3 else 21 if full==2 else 15 if full else 6):
  given={q['id']:q['dialogue'] for q in read('blind/v%d.json'%f)}
  seen=set()
  for row in Path('blind/v%d.tsv'%f).read_text().splitlines():
   if not row:continue
   x,e,r,t,z,y,b,n,q=row.split('\t')
   assert x not in seen and x in given
   seen.add(x)
   v=key[x];k=un(v['key'])
   assert given[x]==view(k) and 1<=int(n)<=len(given[x]) and q and q in given[x][int(n)-1][1],(f,x,n,q)
   labels=[e,r,t,z,y,b]
   assert all(len(a)==1 and a in c for a,c in zip(labels,['0AMGDL?','10-','01?','ST0?','VGWI?','01'])),(x,labels)
   assert (e not in '0?' or r=='-'),(x,labels)
   o=dict(zip('ERTZFX',labels));o.update(token=x,reader=f,turn=int(n),quote=q,weight=v['weight'],stratum=v['stratum'])
   d=p0 if f==v['primary'] else dups
   assert (d is p0 and f==v['primary']) or f==v.get('replicate')
   assert k not in d
   d[k]=o
  assert seen==set(given)
 assert len(p0)==len(key) and len(dups)==30
 return p0,dups
def flags(o):
 e,r,t,z,y,x=[o[a] for a in 'ERTZFX']
 return dict(student_error=e not in '0?' if e!='?' else None,accepted=e=='A' if e!='?' else None,unrepaired=r=='0' if r!='-' or e=='0' else None,teacher_error=t=='1' if t!='?' else None,teacher_first=z=='T' if z!='?' else None,student_first=z=='S' if z!='?' else None,extra=x=='1',sound=y=='V' if y!='?' else None,wrong=y=='W' if y!='?' else None,gap=y=='G' if y!='?' else None,
   no_correct_result=z=='0' if z!='?' else None,bad_math=(r=='0' or t=='1') if t!='?' and e!='?' else None,
   accepted_given_error=e=='A' if e in 'AMGDL' else None,never_repaired_given_error=r=='0' if r!='-' else None)
def reliability(p,d):
 def score(vals):
  ok=sum(x==y for x,y in vals)
  n=len(vals)
  a,b=map(Counter,zip(*vals))
  pe=sum(a[t]*b[t] for t in a)/n**2
  return dict(n=n,same=ok,kappa=ratio(ok/n-pe,1-pe),joint=Counter(str(x)+'/'+str(y) for x,y in vals))
 out={f:score([(p[k][f],v[f]) for k,v in d.items()]) for f in 'ERTZFX'}
 for nm in flags(next(iter(p.values()))):
  z=[(flags(p[k])[nm],flags(v)[nm]) for k,v in d.items() if flags(p[k])[nm]!=None and flags(v)[nm]!=None]
  if z:out[nm]=score(z)
 return out
if __name__=='__main__':
 checkD()
 p,d=get_labels('part' not in sys.argv)
 print(len(p),len(d),[(k,v['same'],v['n']) for k,v in reliability(p,d).items()])
