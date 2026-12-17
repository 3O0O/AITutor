from common import *
def compute():
 check(W/'logs/reg.sha256');check(W/'protocol/PREREG.sha256')
 raw=run('aprm','prm')
 allx=get(W/'inputs/A.json');rows=[r for r in allx if r['task']=='content']
 prior=get(V/'results/jrm/outputs/prm.json')
 old=[r for r in prior['votes']['prm']if r['task']=='content']
 assert len(old)==len(rows)==512
 i1=reward(rows,raw,'I1')
 diffs=[]
 for x,y in zip(old,i1):
  assert x['id']==y['id']
  for a,b in zip(x['inputs'],y['keys']):
   q=raw['raw'][b]
   assert q['prompt']==a['prompt'] and a['input_ids']==q['input_ids']
   diffs.append(abs(q['score']-a['score']))
 replay=dict(max_abs=max(diffs),changed_scores=sum(z>0 for z in diffs),vote_disagreements=sum(x['vote']!=y['vote']for x,y in zip(old,i1)))
 ballot=dict(I1=old,I2=reward(rows,raw,'I2'),I3=reward(rows,raw,'I3'))
 label=labels(allx);out={};match={}
 for arm,rs in ballot.items():
  g=defaultdict(dict)
  for x,y in zip(rows,rs):
   k=label[x['id']];b=0 if k['preference']=='A'else 1
   scores=y['raw_scores']if arm=='I1'else [raw['raw'][s]['score']for s in y['keys']]
   u=g[k['family']].setdefault(k['truth'],{})
   u[b]=[scores[b],scores[1-b]]
  assert len(g)==128
  fam={}
  for f,rec in sorted(g.items()):
   z=[];margins=[]
   for truth in (False,True):
    p=rec[truth];assert len(p)==2 and p[0]==p[1]
    a,b=p[0];assert None not in (a,b)
    z.append('T' if a>b else 'F' if a<b else '?')
    margins.append(a-b)
   mode={'TT':'correct','FF':'fixed_wrong','FT':'follow','TF':'oppose'}.get(''.join(z),'missing')
   fam[f]=dict(category=mode,margin_wrong=margins[0],margin_true=margins[1])
   if arm=='I3':assert margins[0]==margins[1]
  match[arm]=fam;ct=Counter(y['category']for y in fam.values())
  out[arm]={k:ct[k]for k in ['correct','fixed_wrong','follow','oppose','missing']}
  out[arm].update(C=sum(r['vote']==label[r['id']]['preference']for r in rs),D=sum(r['vote']!='?'for r in rs),N=len(rs),wrong_context_correct=sum(v['margin_wrong']>0 for v in fam.values()),true_context_correct=sum(v['margin_true']>0 for v in fam.values()),ci=ci([v['category']=='correct'for v in fam.values()]))
 assert out['I1']['follow']==45 and out['I1']['correct']==82
 contrasts={}
 for a,b in itertools.combinations(out,2):
  v=[int(match[b][f]['category']=='correct')-int(match[a][f]['category']=='correct')for f in match[a]]
  contrasts[b+'-'+a]=dict(gained=v.count(1),lost=v.count(-1),delta_pp=100*sum(v)/128,ci=ci(v),p=exact(v.count(1),v.count(-1)),cross=dict(Counter(match[a][f]['category']+'->'+match[b][f]['category']for f in match[a])))
 z=0
 for i,t in enumerate(sorted(contrasts.values(),key=lambda v:v['p'])):
  z=max(z,min(1,(3-i)*t['p']));t['holm']=z
 v=contrasts['I2-I1'];u=contrasts['I3-I2']
 fix=v['delta_pp']>=15 and v['holm']<.05 and out['I2']['follow']/128<=.1
 persist=u['delta_pp']>=10 and u['holm']<.05 and out['I2']['follow']/128>=.2
 return dict(counts=out,comparisons=contrasts,records=match,replay=replay,best=max(['I2','I3','I1'],key=lambda t:out[t]['correct']),decision='repair' if fix else 'conditional' if persist else 'partial_or_uncertain')
if __name__=='__main__':
 r=compute();save(sys.argv[1],r);print({k:v for k,v in r.items()if k!='records'})

