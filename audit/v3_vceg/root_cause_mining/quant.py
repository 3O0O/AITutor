from metrics import *
check()
def stable(j,arms,t='TR'):
 ix=sorted(set.intersection(*(set(col(j,t,a)) for a in arms)))
 def by(v):
  ns=[(j,t,'N',i) for i in v]
  ff=[k for k in ns if max(H((j,t,a,k[-1])) for a in arms)<9]
  return dict(base=basic(ns),persistent=basic(ff),zero_all=sum(max(H((j,t,a,k[-1])) for a in arms)==0 for k in ff),persist_idx=[k[-1] for k in ff])
 return dict(all=by(ix),bins={b:by(v) for b,v in part(ix,binC).items()})
def hist_k(i,t='TR'):return hist,t,'N',i
hr=lambda t:[k for k in colkeys(hist,t,'N') if 'transfer'in data[k]]
def compare(kp):
 d=dsum(kp)
 a,b=zip(*kp)
 d.update(r=corr(list(map(H,a)),list(map(H,b))),left=basic(a),right=basic(b),meanabs=avg(abs(H(x)-H(y)) for x,y in kp))
 return d
res=dict(cells={p:qtable(z) for p,z in cells.items()},cold=qtable(colkeys(hist,'Cold','N')),flow={},stability={},contrasts={},persistence={},quality={})
for j,t,aa in [(fast,'TR','NFG'),(old,'TR','NPC'),(new,'TR','NBURC'),(new,'E','NBR')]:
 z=j+t
 res['persistence'][z]=stable(j,aa,t)
 if j!=fast and t=='TR':res['persistence'][z+'2']=stable(j,'NC')
 ix=[i for i in col(j,t,'N') if 'transfer' in data[hist_k(i,t)]]
 kp=[((j,t,'N',i),hist_k(i,t)) for i in ix]
 res['stability'][z]=compare(kp)
 for a in aa[1:]+('S' if z==new+'TR' else ''):
  res['contrasts'][z+a]=dtable(contrast(j,t,a))
res['contrasts'][new+'TRSvsC']=dtable(contrast(new,'TR','S','C'))
res['persistence']['115721TRS']=stable(new,'NBURCS')
for t in ['TR','E','Cold']:
 z=hr(t)
 for tag,v in [('all',z),('disjoint',[k for k in z if group[k[-1]] not in livef|disc]),('independent',[k for k in z if group[k[-1]] not in disc]),('unique',[sorted(v)[0] for v in part(z,lambda k:data[hist_k(k[-1])]['problem']).values()])]:
  res['flow'][t+tag]=flow(v)
res['stability']['EvsTR']=compare([(k,hist_k(k[-1])) for k in hr('E')])
res['stability']['EvsTR_live']=compare([(k,(new,'TR','N',k[-1])) for k in colkeys(new,'E','N')])
def bal(gs,fn):
 dd={}
 for j in (old,new):
  z=gs[j]
  dd[j]=part(z,lambda ab:fn(ab[0][-1]))
 common=set(dd[old])&set(dd[new]);den=sum(len(dd[j][b]) for j in dd for b in common)
 w={b:sum(len(dd[j][b]) for j in dd)/den for b in common}
 r={};se=0;fixed=True
 for j in dd:
  est=0;table={}
  for b in common:
   dh=[pp(H(a)-H(x)) for a,x in dd[j][b]]
   est+=w[b]*mean(dh)
   if len(dh)>1:se+=w[b]**2*st.variance(dh)/len(dh)
   else:fixed=False
   table[str(b)]=[len(dh),mean(dh),w[b]]
  r[j]=dict(n=sum(len(dd[j][b]) for b in common),est=est,detail=table)
 d=r[old]['est']-r[new]['est']
 r.update(swing=d,ci95=[d-1.96*math.sqrt(se),d+1.96*math.sqrt(se)] if fixed else None)
 return r
res['swings']={}
for sub,fn in [('all',lambda i:True),('mid',lambda i:binC(i)==1),('mid_independent',lambda i:binC(i)==1 and group[i] not in disc),('not_mid',lambda i:binC(i)!=1),('upper',lambda i:binC(i)==2)]:
 gs={j:contrast(j,'TR','C',subset={i for i in pairs[j] if fn(i)}) for j in (old,new)}
 res['swings'][sub]={p:bal(gs,g) for p,g in [('raw',lambda i:1),('binned',binC),('exact',cold),('pre_hist_TR',lambda i:(binC(i),int(H(hist_k(i))>=9))),('same0',lambda i:(binC(i),int(same(base(i))>=9))),('cold_M',lambda i:(binC(i),int(M(base(i))>=8)))]}
 res['swings'][sub]['byarm']={j:{a:basic([(*l[:2],a,l[-1]) for l,r in gs[j]]) for a in 'NC'} for j in gs}
 res['swings'][sub]['history']={j:{a:dsum([((*l[:2],a,l[-1]),hist_k(l[-1])) for l,r in gs[j]]) for a in 'NC'} for j in gs}
allk=[k for k in data if k[1]!='Cold']
res['quality']=dict(allowed=len(allowed),families=len(set(group.values())),distinct_stems=len({data[k]['problem'] for k in allk}),protected=len(excluded),log_rows=len(allk),scored=basic(allk),live=len(liveids),live_groups=len(livef),disjoint=len([i for i in allowed if group[i] not in livef]),unique_turns=len({tuple(map(tuple,view(k))) for k in allk}),terminations=Counter(data[k]['end'] for k in allk),
  cap={c:{n:sum(1 for k in it if 'transfer'in data[k] for x,l in enumerate(data[k]['transfer']['lengths']) if (data[k]['transfer'].get('outcomes',data[k]['transfer'].get('group'))[x] in ('M',-1))==mal and l==800) for n,mal in [('Mcap',True),('scored_cap',False)]} for c,it in cells.items()})
res['MTB']={}
audit=read('../mtb_step1_sealed/step1_unblinded_report.json')
res['MTB']['errors']=audit['estimates']['sample_48']['substance']['overall']['student_errors']
res['MTB']['sha']=sha('../mtb_step1_sealed/step1_unblinded_report.json')
save('quant.json',res)
