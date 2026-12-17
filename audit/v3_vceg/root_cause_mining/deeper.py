from metrics import *
from screens import features
p={un(k):v for k,v in read('judgments.json').items()}
q=read('quant.json')
def flag(k,f):return p[k]['features'][f]
def delta(kp,fn):
 ok=[(a,b) for a,b in kp if fn(a)!=None and fn(b)!=None and fn(a)!=fn(b)]
 den=sum(1 for a,b in kp if fn(a)!=None and fn(b)!=None)
 pq=[(a,b) if fn(a) else (b,a) for a,b in ok]
 def stat0(g):
  r=clust([(group[a[-1]],pp(g(a)-g(b)),1) for a,b in pq])
  return r
 return dict(n=den,discordant=len(ok),diffH=stat0(H),diffW=stat0(W),diffM=stat0(M),wins=sum(H(a)>H(b) for a,b in pq),losses=sum(H(a)<H(b) for a,b in pq),exact=sum(H(a)==H(b) for a,b in pq),sumH=sum(H(a)-H(b) for a,b in pq),ids=[a[-1] for a,b in pq])
def visible(k):return tuple(z if who=='S' else '(hidden)' for who,z in view(k))
def number(k):
 if 'numAbsent' not in features[k]:return None
 a=gold[k[-1]]
 rex=re.compile(r'(?<![0-9.\-])'+str(a)+r'(?![0-9]|\.[0-9])')
 return any(rex.search(z.replace('−','-').replace('- ','-')) for t,z in view(k)[1:] if t=='S')
out=defaultdict(dict)
for j in (fast,old,new):
 gr=part([k for k in data if k[0]==j],lambda k:(k[1],k[-1],visible(k)))
 twins=[(x,y) for v in gr.values() for x,y in itertools.combinations(v,2) if view(x)!=view(y)]
 out['identical_input'][j]=dict(n=len(twins),distinct=len(gr),equal_H=sum(H(a)==H(b) for a,b in twins),equal_draws=sum(data[a]['transfer']['outcomes']==data[b]['transfer']['outcomes'] for a,b in twins),idx=sorted(set(a[-1] for a,b in twins)))
ks=[k for k in features if number(k)!=None and 'transfer'in data[k]]
out['numeric']['all']={t:basic(v) for t,v in part(ks,lambda k:'student' if number(k) else 'teacher_only' if features[k]['numT'] else 'absent').items()}
out['numeric']['S_vs_Tonly']=diff([(group[k[-1]],(k[:3],cold(k[-1])),int(number(k)),pp(H(k)),1) for k in ks if not features[k]['numAbsent']])
out['numeric']['within_S_vs_Tonly']=diff([(group[k[-1]],(k[0],k[1],k[-1]),int(number(k)),pp(H(k)),1) for k in ks if not features[k]['numAbsent']])
cp=contrast(old,'TR','C')+contrast(new,'TR','C')
for tag,kp in [('all',cp),('nondisc',[(x,y) for x,y in cp if group[x[-1]] not in disc]),('old',cp[:120]),('new',cp[120:]),('EvsTR_live',[((new,'E','N',i),(new,'TR','N',i)) for i in sorted(col(new,'E','N'))]),('EB',contrast(new,'E','B')),('EvsTR_history',[(k,(hist,'TR','N',k[-1])) for k in p if k[:2]==(hist,'E') and p[k]['census']])]:
 if not kp:continue
 dd={f:delta(kp,lambda k:flag(k,f)) for f in p[kp[0][0]]['features']}
 dd['ST_only']=delta([(a,b) for a,b in kp if all(p[k]['Z'] in 'ST' for k in [a,b])],lambda k:p[k]['Z']=='S')
 dd['ST_only_VV']=delta([(a,b) for a,b in kp if all(p[k]['Z'] in 'ST' and p[k]['F']=='V' for k in [a,b])],lambda k:p[k]['Z']=='S')
 dd['absent_same_err']=delta([(a,b) for a,b in kp if flag(a,'student_error')==flag(b,'student_error')],lambda k:flag(k,'no_correct_result'))
 dd['teacher_wrong_same_Z0']=delta([(a,b) for a,b in kp if flag(a,'no_correct_result')==flag(b,'no_correct_result')],lambda k:flag(k,'teacher_error'))
 dd['accepted_same_Z0']=delta([(a,b) for a,b in kp if flag(a,'no_correct_result')==flag(b,'no_correct_result')],lambda k:flag(k,'accepted'))
 dd['numeric_S']=delta(kp,number)
 dd['numeric_any']=delta(kp,lambda k:features[k].get('numAbsent'))
 out['deltas'][tag]=dd
for j,t in [(old,'TR'),(new,'TR'),(new,'E'),(fast,'TR'),(hist,'TR'),(hist,'E')]:
 z=[k for k in p if p[k]['census'] and k[:2]==(j,t) and k[2]=='N']
 if not z:continue
 d={}
 for e,v in part(z,lambda k:p[k]['F']).items():
  d[e]=dict(basic(v),same_H=sum(same(k) for k in v) if j==hist else None)
 out['states'][j+t]=d
 out['conditional'][j+t]={a:{b:basic(v) for b,v in part(z,lambda k:p[k][a]).items()} for a in 'ZERTX'}
 if j!=hist:
  ff=q['persistence'][j+t]['all']['persist_idx']
  part0={}
  for k0,v in part([k for k in z if k[-1] in ff],lambda k:p[k]['Z']).items():part0[k0]=basic(v)
  out['persistent_Z'][j+t]=part0
for j in (old,new):
 pairs0=contrast(j,'TR','C')
 for b,q0 in [('mid',[v for v in pairs0 if binC(v[0][-1])==1]),('all',pairs0),('mid_independent',[v for v in pairs0 if binC(v[0][-1])==1 and group[v[0][-1]] not in disc])]:
  out['Z_change'][j+b]={lab:dsum(v) for lab,v in part(q0,lambda ab:'unknown' if any(p[k]['Z']=='?' for k in ab) else ''.join('Y' if p[k]['Z'] in 'ST' else 'N' for k in ab[::-1])).items()}
  out['Xchange'][j+b]=dict(changed=dsum([(a,b0) for a,b0 in q0 if p[a]['E']!=p[b0]['E']]))
save('deeper.json',out)
