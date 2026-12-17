from join import *
checkD()
full=1 if 'early' in sys.argv else 2
p,d=get_labels(full)
z={k:flags(o) for k,o in p.items()}
fnames=list(next(iter(z.values())))
def agree(P):
 out={}
 for a,b in [('positive','accepted'),('practice','extra'),('numAbsent','no_correct_result'),('numS','student_first'),('numT','teacher_first')]:
  ks=[k for k in P if a in features[k] and z[k][b]!=None]
  out[a]=dict(n=len(ks),mechanical_semantic=Counter('%d%d'%(features[k][a],z[k][b]) for k in ks))
 return out
def census(k):
 j,t,a,i=k
 return (j in (old,new) and ((t=='TR' and a in 'NC') or t=='E')) or (full==2 and (k[:3]==(fast,'TR','N') or (j==hist and 'transfer'in data[k] and group[i] not in livef|disc)))
def calc_weight():
 remaining=defaultdict(list)
 w={}
 for k in features:
  if group[k[-1]] in disc:continue
  if census(k):
   assert k in p
   w[k]=1
  else:remaining[k[:3]+('transfer'in data[k],)].append(k)
 for s,v in remaining.items():
  q=set(v)&set(p)
  assert q,s
  for k in q:w[k]=len(v)/len(q)
 assert abs(sum(w.values())-sum(group[k[-1]] not in disc for k in features))<1e-5
 return w
w=calc_weight()
def prev(ks,weights=None):
 def wt(k):return weights[k] if weights else 1
 def freq(t):
  return dict(n=len(t),yes=sum(z[k][f] for k in t),base=sum(wt(k) for k in t),pos=sum(wt(k) for k in t if z[k][f]),rate=ratio(sum(wt(k) for k in t if z[k][f]),sum(wt(k) for k in t)))
 out=dict(n=len(ks),pop=sum(wt(k) for k in ks),scored=sum('transfer'in data[k] for k in ks),flags={},codes={})
 for a in 'ERTZFX':
  out['codes'][a]={v:dict(basic(q),mass=sum(wt(k) for k in q)) for v,q in part(ks,lambda k:p[k][a]).items()}
 for f in fnames:
  known=[k for k in ks if z[k][f]!=None]
  scored=[k for k in known if 'transfer'in data[k]]
  vals=[(group[k[-1]],(k[:3],cold(k[-1])),int(z[k][f]),pp(H(k)),wt(k)) for k in scored]
  out['flags'][f]=dict(overall=freq(known),fail=freq([k for k in scored if H(k)<9]),passed=freq([k for k in scored if H(k)>=9]),adjust=diff(vals),within=diff([(g,(k[0],k[1],k[-1]),u,v,ww) for k,(g,c,u,v,ww) in zip(scored,vals)]))
 return out
def breakdown(kp):
 def line(q):
  return dict(n=len(q),H=sum(H(a)-H(b) for a,b in q),M=sum(M(a)-M(b) for a,b in q),W=sum(W(a)-W(b) for a,b in q),pos=sum(max(0,H(a)-H(b)) for a,b in q),neg=sum(min(0,H(a)-H(b)) for a,b in q),ids=[a[-1] for a,b in q])
 out=dict(total=dsum(kp),codes={},flag={},same={},teacher_first_valid={})
 for f in ['F','E','T','R','Z','X','ET','FET','FETZX']:
  join=lambda k:''.join(p[k][a] for a in f)
  out['same'][f]=line([(a,b) for a,b in kp if join(a)==join(b)])
  if len(f)==1:out['codes'][f]={u:line(q) for u,q in part(kp,lambda v:join(v[1])+join(v[0])).items()}
 for f in fnames:
  valid=[(a,b) for a,b in kp if z[a][f]!=None and z[b][f]!=None]
  out['flag'][f]=dict(transition={u:line(q) for u,q in part(valid,lambda v:'%d%d'%(z[v[1]][f],z[v[0]][f])).items()},
    contrast=clust([(group[a[-1]],pp((H(a)-H(b))*(int(z[a][f])-int(z[b][f]))),1) for a,b in valid if z[a][f]!=z[b][f]]))
 gg=[(a,b) for a,b in kp if p[a]['F']==p[b]['F']=='V']
 out['teacher_first_valid']={u:line(q) for u,q in part(gg,lambda v:p[v[1]]['Z']+p[v[0]]['Z']).items()}
 return out
def status(k):
 a=p[k]
 if a['F'] in 'W':return 'wrong'
 if a['F']=='V':return 'valid'
 if a['F']=='G':return 'gap'
 return 'missing'
def attribution(ks):
 err=lambda k:p[k]['E'] in 'AMGDL'
 bad=lambda k:p[k]['T']=='1'
 return {u:basic(v) for u,v in part(ks,lambda k:'%s/e%dt%d'%(status(k),err(k),bad(k))).items()}
quant=read('quant.json')
res=dict(agreement=reliability(p,d),proxy=agree(p),prevalence={},paired={},by_state={},persistence={})
cens=[k for k in features if census(k)]
assert all(k in p for k in cens)
res['prevalence']['initial_HT']=prev([k for k in p if p[k]['token'][0]=='V'],{k:o['weight'] for k,o in p.items()})
res['prevalence']['expanded_HT']=prev(list(w),w)
# stratified SRSWOR sampling variance of indicator proportions, conditional on residual sample size; no rater variance
for a in fnames:
 keys=[k for k in w if z[k][a]!=None]
 rate=res['prevalence']['expanded_HT']['flags'][a]['overall']['rate']
 den=sum(w[k] for k in keys)
 var=0
 for l,v in part([k for k in w if w[k]>1],lambda k:k[:3]+('transfer'in data[k],)).items():
  x=[float(z[k][a])-rate if z[k][a]!=None else 0 for k in v]
  assert len(v)>1
  pop=sum(w[k] for k in v)
  var+=pop**2*(1-len(v)/pop)*st.variance(x)/len(v)
 res['prevalence']['expanded_HT']['flags'][a]['se']=math.sqrt(var)/den
for t,q in {**part(cens,keyname),'census':cens,'TRNC':[k for k in cens if k[1]=='TR' and k[0] in (old,new)],'nonDISC':[k for k in cens if group[k[-1]] not in disc],'allN':[k for k in cens if k[2]=='N' and k[1]=='TR']}.items():
 res['prevalence'][t]=prev(q)
 res['by_state'][t]=attribution(q)
for j,t,aa in [(old,'TR','C'),(new,'TR','C'),(new,'E','BR')]:
 ff=quant['persistence'][j+t]['all']['persist_idx']
 for a in 'N'+aa:
  zz=colkeys(j,t,a)
  for b,sub in [('persistent',[k for k in zz if k[-1] in ff]),('nonpersistent',[k for k in zz if k[-1] not in ff]),('mid',[k for k in zz if binC(k[-1])==1]),('mid_persistent',[k for k in zz if binC(k[-1])==1 and k[-1] in ff])]:
   res['persistence'][j+t+a+b]=prev(sub)
 for a in aa:
  kp=contrast(j,t,a)
  for b,sub in [('all',kp),('mid',[ab for ab in kp if binC(ab[0][-1])==1]),('upper',[ab for ab in kp if binC(ab[0][-1])==2]),('persistent',[ab for ab in kp if ab[0][-1] in ff]),('noDISC',[ab for ab in kp if group[ab[0][-1]] not in disc]),('mid_noDISC',[ab for ab in kp if group[ab[0][-1]] not in disc and binC(ab[0][-1])==1])]:
   res['paired'][j+t+a+b]=breakdown(sub)
kp=contrast(old,'TR','C')+contrast(new,'TR','C')
res['paired']['both']=breakdown(kp)
res['paired']['both_noDISC']=breakdown([(a,b) for a,b in kp if group[a[-1]] not in disc])
if full==2:
 q=[(k,(hist,'TR','N',k[-1])) for k in cens if k[:2]==(hist,'E')]
 res['paired']['historyE']=breakdown(q)
# rater reproducibility on identical dialogues
rep=[v for v in part(cens,lambda k:tuple(map(tuple,view(k)))).values() if len(v)>1]
res['exact_dupes']=dict(groups=len(rep),same={f:sum(len(set(p[k][f] for k in v))==1 for v in rep) for f in 'ERTZFX'})
save('semantic.json',res)
save('judgments.json',{link(k):dict(**o,duplicate=d.get(k),features=z[k],census=census(k),pop_weight=w.get(k),cold=cold(k[-1]),H=H(k) if 'transfer'in data[k] else None,M=M(k) if 'transfer'in data[k] else None,discovery_family=group[k[-1]] in disc) for k,o in p.items()})
