from metrics import *
from split import joint
res=defaultdict(dict)
slots=read('sealed/guide_slots.json')
def probability(kp):
 z=Counter({0:1.0});d=0
 for a,b in kp:
  x,y=[data[k]['transfer']['outcomes'] for k in (a,b)]
  dd=[int(u=='H')-int(v=='H') for u,v in zip(x,y)]
  c=Counter();d+=sum(dd)
  for u,w in joint(dd.count(1),dd.count(-1)).items():
   if w:
    for v,r in z.items():c[v+u]+=r*w
  z=c
 assert abs(sum(z.values())-1)<1e-8
 return dict(total=d,both_positive=sum(w for u,w in z.items() if 0<u<d),both_negative=sum(w for u,w in z.items() if d<u<0),opposed=sum(w for u,w in z.items() if u*(d-u)<0),tie=sum(w for u,w in z.items() if u in (0,d)))
for j,t,arms in [(fast,'TR','NFG'),(old,'TR','NPC'),(new,'TR','NBURC'),(new,'E','NBR')]:
 ff=read('quant.json')['persistence'][j+t]['all']['persist_idx']
 for g,q in [('all',list(col(j,t,'N'))),('ff',ff)]:
  ks=[(j,t,a,i) for a in arms for i in q]
  uniq=[v[0] for v in part(ks,lambda k:tuple(map(tuple,view(k)))).values()]
  res['persistent'][j+t+g]=dict(full=basic(ks),dedup=basic(uniq))
 for a in arms[1:]+('S' if j+t=='115721TR' else ''):
  kp=contrast(j,t,a)
  for b,q in [('all',kp),('mid',[(x,y) for x,y in kp if binC(x[-1])==1])]:
   res['halves'][j+t+a+b]=probability(q)
   if t!='TR' or j+a not in slots:continue
   dd=slots[j+a];out={}
   for u,v in part(q,lambda xy:dd[str(xy[0][-1])]['slots']).items():
    out[u]={'vs_N':dsum(v)}
    if j==new:
     vr=[(x,(j,t,'R',x[-1])) for x,y in v]
     out[u]['vs_R']=dsum(vr)
     if u==3:assert all(view(x)==view(y) and data[x]['transfer']==data[y]['transfer'] for x,y in vr)
   if j==new:out['any_custom_vs_R']=dsum([(x,(j,t,'R',x[-1])) for x,y in q if dd[str(x[-1])]['slots']<3])
   res['guides'][j+a+b]=out
for j in fast,old,new:
 groups=part([k for k in data if k[0]==j],lambda k:tuple(map(tuple,view(k))))
 twins=[(x,y) for v in groups.values() for x,y in itertools.combinations(v,2)]
 assert all(data[x]['transfer']['outcomes']==data[y]['transfer']['outcomes'] for x,y in twins)
 res['dups'][j]=dict(distinct=len(groups),twins=len(twins))
for t in 'TR','E':
 z=[k for k in colkeys(hist,t,'N') if 'transfer'in data[k]]
 for b,q in [('all',z),('unique_stems',[sorted(v)[0] for v in part(z,lambda k:data[k]['problem']).values()]),('noDISC',[k for k in z if group[k[-1]] not in disc])]:
  res['historical'][t+b]=dict(deltas={f:sum(g(k)-g(base(k[-1])) for k in q) for f,g in [('H',H),('M',M),('W',W)]},
   same_adj=diff([(group[k[-1]],(cold(k[-1]),int(same(base(k[-1]))>=9)),int(same(k)>=9),pp(H(k)),1) for k in q]),
   same_adj_tight=diff([(group[k[-1]],(cold(k[-1]),same(base(k[-1]))),int(same(k)>=9),pp(H(k)),1) for k in q]))
save('checks.json',res)
