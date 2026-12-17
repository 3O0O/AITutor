from semantic import *
# The initial 952 labels and their estimated frequencies are saved separately.
initial=set(p)
allp,dd=get_labels(3)
assert all(allp[k]==p[k] for k in p)
alias={un(k):un(v) for k,v in read('sealed/aliases.json').items()}
for k,v in alias.items():
 assert view(k)==view(v) and data[k]['transfer']==data[v]['transfer'] and k not in allp
 allp[k]=dict(allp[v],alias=link(v))
assert set(features)==set(allp)
p.update(allp);z.update({k:flags(o) for k,o in p.items()})
def unique(ks):
 return [sorted(v)[0] for v in part(ks,lambda k:tuple(map(tuple,view(k)))).values()]
def source_balance(ks):
 # one unit per source. First give equal weight to distinct texts, then split between copies.
 wt={}
 for i,v in part(ks,lambda k:k[-1]).items():
  qq=part(v,lambda k:tuple(map(tuple,view(k))))
  for sub in qq.values():
   for k in sub:wt[k]=1/(len(sub)*len(qq))
 return wt
allk=sorted(p)
non=[k for k in allk if group[k[-1]] not in disc]
basekeys={**cells,'all':allk,'nonDISC':non,'unique':unique(allk),'unique_nonDISC':unique(non),
          'pure_holdout':[k for k in allk if k not in initial and k not in alias and group[k[-1]] not in disc]}
for t in ('TR','E'):
 basekeys[t]=[k for k in allk if k[1]==t]
 basekeys[t+'scored']=[k for k in basekeys[t] if 'transfer'in data[k]]
 basekeys[t+'live_unique']=unique([k for k in basekeys[t] if k[0]!=hist])
 basekeys[t+'history_scored']=[k for k in basekeys[t+'scored'] if k[0]==hist]
def score_by_Z(ks):
 return {v:basic(q) for v,q in part(ks,lambda k:p[k]['Z']).items()}
result=dict(cells={k:prev(ks) for k,ks in basekeys.items()},balance=prev(allk,source_balance(allk)),proxy=agree(allk),by_state={k:attribution(ks) for k,ks in basekeys.items()},pairs={},persistent={},hist={},discrepancy={})
for j,t,arms in [(fast,'TR','NFG'),(old,'TR','NPC'),(new,'TR','NBURC'),(new,'E','NBR')]:
 for a in arms[1:]+('S' if j+t==new+'TR' else ''):
  kp=contrast(j,t,a)
  result['pairs'][j+t+a]=breakdown(kp)
 ids0=quant['persistence'][j+t]['all']['persist_idx']
 ks=[(j,t,a,i) for i in ids0 for a in arms]
 result['persistent'][j+t]=dict(raw=prev(ks),unique=prev(unique(ks)),
  source=Counter('all_missing' if all(p[j,t,a,i]['Z']=='0' for a in arms) else 'unknown' if all(p[j,t,a,i]['Z'] in '0?' for a in arms) else 'any_correct' for i in ids0),
  all_wrong=sum(all(p[j,t,a,i]['F']=='W' for a in arms) for i in ids0),
  any_sound=sum(any(p[j,t,a,i]['F']=='V' for a in arms) for i in ids0),
  any_student_first=sum(any(p[j,t,a,i]['Z']=='S' for a in arms) for i in ids0))
for t in ['TR','E']:
 ks=basekeys[t+'history_scored']
 result['hist'][t]={}
 for b,sub in [('all',ks),('nonDISC',[k for k in ks if group[k[-1]] not in disc]),('unique_stem',[sorted(v)[0] for v in part(ks,lambda k:data[k]['problem']).values()])]:
  out=dict(actions={},adjust={},flows={})
  for s,v in part(sub,lambda k:'%d%d'%(same(k)>=9,H(k)>=9)).items():
   out['flows'][s]=dict(basic(v),Z=score_by_Z(v),F=Counter(p[k]['F'] for k in v))
  for s,v in part(sub,lambda k:p[k]['Z']).items():
   out['actions'][s]=dict(basic(v),same=sum(same(k) for k in v),same_pass=sum(same(k)>=9 for k in v))
  for nm in fnames:
   out['adjust'][nm]={}
   for target,f in [('transfer',H),('same',same),('W',W),('M',M)]:
    out['adjust'][nm][target]=diff([(group[k[-1]],(cold(k[-1]),int(same(base(k[-1]))>=9)),int(z[k][nm]),pp(f(k)),1) for k in sub if z[k][nm]!=None])
  result['hist'][t][b]=out
kp=[(k,(hist,'TR','N',k[-1])) for k in basekeys['Ehistory_scored']]
result['pairs']['EvsTR']=breakdown(kp)
for j,t in [(old,'TR'),(new,'TR'),(fast,'TR'),(new,'E')]:
 kp=[(k,(hist,t,'N',k[-1])) for k in colkeys(j,t,'N') if 'transfer' in data[hist,t,'N',k[-1]]]
 result['pairs'][j+t+'vsHist']=breakdown(kp)
rep=[v for v in part([k for k in p if k not in alias],lambda k:tuple(map(tuple,view(k)))).values() if len(v)>1]
result['discrepancy']=dict(groups=len(rep),aliases=len(alias),same={f:sum(len(set(p[k][f] for k in v))==1 for v in rep) for f in 'ERTZFX'})
save('census.json',result)
save('all_labels.json',{link(k):dict(**p[k],flags=z[k],cold=cold(k[-1]),family=group[k[-1]],discovery=group[k[-1]] in disc,H=H(k) if 'transfer'in data[k] else None,M=M(k) if 'transfer'in data[k] else None) for k in allk})
