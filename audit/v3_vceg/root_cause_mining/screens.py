from metrics import *
positive=re.compile(r"^(?:yes\b|correct\b|exactly\b|absolutely\b|perfect\b|fantastic\b|excellent\b|great\b|good\b|that's (?:right|correct)|you(?:'re| are) (?:right|correct)|nice\b|well done\b|wonderful\b|awesome\b)",re.I)
exercise=re.compile(r'\b(?:another|similar|new|extra|practice|different|follow.up|next)\s+(?:practice |similar |related )?(?:example|problem|exercise|question|task|challenge|scenario)|\b(?:what if|how about trying|try (?:this|one more)|can you (?:now )?(?:try|solve) (?:another|a similar))\b',re.I)
def screen(k):
 r=data[k];j,t,a,i=k
 who=view(k)[1:];T=[z for x,z in who if x=='T'];S=[z for x,z in who if x=='S'];tok=r['student_tokens']
 assert max(tok or [0])<=500
 m=dict(no_student=not S,first500=bool(tok and tok[0]==500),any500=500 in tok,last500=bool(tok and tok[-1]==500),
  abnormal=r['end']!='natural',long=len(S)>=4,positive=any(positive.search(z.strip(' *\n')) for z in T[1:]),practice=any(exercise.search(z) for z in T[1:]),
  boxedS=any('\\boxed' in z for z in S),boxedT=any('\\boxed' in z for z in T))
 if i in gold:
  a0=gold[i]
  # Literal signed integer, no other digits adjacent; includes intermediate numbers, by design.
  rex=re.compile(r'(?<![0-9.\-])'+str(a0)+r'(?![0-9]|\.[0-9])')
  find=lambda z:bool(rex.search(z.replace('−','-').replace('- ','-')))
  if abs(a0)>=10 and not find(r['problem']):
   f=next((w for w,z in who if find(z)),None)
   m.update(numAbsent=f==None,numS=f=='S',numT=f=='T')
 return {a:int(b) for a,b in m.items()}
features={k:screen(k) for k in data if k[1]!='Cold'}
names=sorted(set().union(*(v.keys() for v in features.values())))
def run(ks):
 out={}
 for nm in names:
  ok=[k for k in ks if nm in features[k]]
  z=[k for k in ok if 'transfer'in data[k]]
  x=lambda k:features[k][nm]
  vals=[(group[k[-1]],(k[:3],cold(k[-1])),x(k),pp(H(k)),1) for k in z]
  out[nm]=dict(n=len(ok),present=sum(map(x,ok)),scored=len(z),among_fail=[sum(x(k) for k in z if H(k)<9),sum(H(k)<9 for k in z)],among_pass=[sum(x(k) for k in z if H(k)>=9),sum(H(k)>=9 for k in z)],adjust=diff(vals),
   same_source=diff([(g,(k[0],k[1],k[-1]),u,v,w) for k,(g,c,u,v,w) in zip(z,vals)]))
 return out
def within(kp):
 out={}
 for nm in names:
  v=[(x,y) for x,y in kp if nm in features[x]]
  ch=part(v,lambda xy:''.join(str(features[k][nm]) for k in xy[::-1]))
  out[nm]=dict(changes={k:dsum(z) for k,z in ch.items()},adjust=clust([(group[x[-1]],pp((H(x)-H(y))*(features[x][nm]-features[y][nm])),1) for x,y in v if features[x][nm]!=features[y][nm]]))
 return out
if __name__=='__main__':
 z={p:run(s) for p,s in cells.items()}
 z['all']=run(list(features))
 z['novel_history_TR']=run([k for k in colkeys(hist,'TR','N') if group[k[-1]] not in livef|disc])
 z['unique']=run([sorted(ks)[0] for ks in part(features,lambda k:tuple(map(tuple,view(k)))).values()])
 z['paired']={}
 for j,t,arms in [(fast,'TR','FG'),(old,'TR','PC'),(new,'TR','BURCS'),(new,'E','BR')]:
  for a in arms:
   kp=contrast(j,t,a)
   z['paired'][j+t+a]=dict(all=within(kp),mid=within([(x,y) for x,y in kp if binC(x[-1])==1]))
 save('screens.json',z)
 save('ledger.json',{link(k):dict(cold=cold(k[-1]),family=group[k[-1]],discovery_family=group[k[-1]] in disc,has_final='transfer'in data[k],outcome=[H(k),W(k),M(k)] if 'transfer'in data[k] else None,features=v) for k,v in features.items()})
