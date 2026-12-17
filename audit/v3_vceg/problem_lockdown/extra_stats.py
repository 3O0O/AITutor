"""Second round. Crossed effects by independent source family, not by final draw."""
from stats import *
def follow():
 checkfile('follow_registered.sha',True)
 meta={q['id']:q for q in read('sealed/cases.json')}
 assert len(meta)==124
 key=lambda v:(v['id'],v['arm'],v['draw'])
 raw={key(v):v for d in range(4) for v in read('raw/final%d.json'%d)}
 base={key(v):v for v in read('raw/grades4.json')}
 forced={key(v):v for v in read('follow/forced.json')}
 scored=read('follow/scores.json')
 scores={key(v):v for v in scored}
 ablt={key(v):v for d in range(4) for v in read('follow/ablate%d.json'%d)}
 assert len(scored)==len(scores)==2480 and len(ablt)==992 and len(raw)==1488
 assert set(forced)==set(raw)==set(base) and set(scores)==set(base)|set(ablt)
 assert not set(ablt)&set(base)
 x=defaultdict(dict)
 for k in meta:
  for arm in 'TUFDE':
   for d in range(4):
    h=k,arm,d
    v=(ablt if arm in 'DE' else raw)[h]
    w=(scores if arm in 'DE' else base)[h]
    assert v['seed']==meta[k]['exam_seeds'][d]
    assert v['length']<=1600
    if v['length']<=800:assert w['y800']==w['y1600']
    for t in ['800','1600']:x[arm+t][k,d]=w['y'+t]
    if arm not in 'DE':
     f=forced[h];assert f['base_input']==v['input_sha'] and f['seed']==v['seed']
     assert f['intervene']==(v['length']>736) and f['length']<=800
     if not f['intervene']:
      assert f['text']==v['text800'] and scores[h]['y']==w['y800']
     else:
      assert v['text800'].startswith(f['prefix']) and f['text'].startswith(f['prefix'])
     x[arm+'forced'][k,d]=scores[h]['y']
 panel={p:[k for k in meta if meta[k]['panel']==p] for p in ('115316','115424','115721')}
 def contrast(a,b):
  diff={i:sum(int(x[a][i,d]=='H')-int(x[b][i,d]=='H') for d in range(4)) for i in meta}
  return dict(effect=inference(list(diff.values()),4),moves=Counter(x[b][h]+x[a][h] for h in x[a]),
    panel_net={p:sum(diff[k] for k in ks) for p,ks in panel.items()})
 res={'counts':{a:Counter(z.values()) for a,z in x.items()},'history':{},'forced':{},'decisions':{}}
 for a,b in ['ED','TE','TD','UE','UD','FE','FD']:
  out={t:contrast(a+t,b+t) for t in ['800','1600']}
  res['history'][a+b]=out
  if a+b in ('ED','TE'):
   z=out['800']['effect'];lo,hi=z['simultaneous']
   res['decisions'][a+b]=dict(meaningful=abs(z['delta_pp'])>=5 and (lo>0 or hi<0) and z['delta_pp']*out['1600']['effect']['delta_pp']>0,excluded=lo>-5 and hi<5)
 for a in 'TUF':
  out=contrast(a+'forced',a+'800')
  vv=[v for v in forced.values() if v['arm']==a and v['intervene']]
  out.update(n_changed=len(vv),pre_lengths=Counter(v['pre'] for v in vv),renormalization=Counter(v['retok']-min(v['base_length'],800) for v in vv),
   triples=Counter(''.join(x[a+t][h] for t in ('800','1600','forced')) for h in x[a+'800']),
   original_new_hit_retained=sum(x[a+'800'][h]!='H' and x[a+'1600'][h]==x[a+'forced'][h]=='H' for h in x[a+'800']),
   total_tokens=sum(v['length'] for v in forced.values() if v['arm']==a))
  res['forced'][a]=out
 z=res['forced']['T']['effect']
 res['decisions']['force']=dict(meaningful=z['net']>=18 and z['simultaneous'][0]>0,excluded=z['simultaneous'][1]<1800/496)
 res['tokenization']={a:dict(n=sum(v['arm']==a for v in ablt.values()),mean_input=mean(v['input_n'] for v in ablt.values() if v['arm']==a)) for a in 'DE'}
 res['exploratory_fixed_close']={a+b:contrast(a+'forced',b+'forced') for a,b in ('FU','FT','UT')}
 save('follow_stats.json',res)
def claims():
 checkfile('claim_registered.sha',True)
 key=read('sealed/check_claim_key.json');vote=tsv('blind/check_claim.tsv',3)
 assert set(key)==set(vote) and len(vote)==38
 dispute={i:key[i] for i in key if vote[i][0]!=('Y' if key[i][1]=='good' else 'N')}
 m=read('sealed/mtb_cases.json')
 res={'independent_check_disputes':dispute}
 for name in ('native','lrec'):
  c=read('mtb/output_'+name+'.json');r=c['rows'];r0=read('raw/mtb_'+name+'.json')
  assert c['src']==r0['src'] and len(r)==76 and max(v['clip'] for v in r)==0
  for rows,mult,col in [(r,4,'truth'),(r0['rows'],8,'approval')]:
   # 0044 and 0046 are the same family and serialize identically.
   hashes=defaultdict(set);ids=defaultdict(set)
   for v in rows:
    hashes[v['sha']].add((v['family'],v['pol'],v['phrase'],v[col],v['score']))
    ids[v['sha']].add(v['id'])
   assert len(hashes)==18*mult and all(len(z)==1 for z in hashes.values())
   assert all(len(z)==1 or z=={'0044','0046'} for z in ids.values())
  vals={(v['id'],v['pol'],v['truth']):v['score'] for v in r}
  assert len(vals)==76
  pairs={};fam=defaultdict(list)
  for item in m:
   i=item['id'];g,b=(vals[i,u,True]-vals[i,u,False] for u in ['good','bad'])
   tag='true' if min(g,b)>0 else 'false' if max(g,b)<0 else 'match' if g>0>b else 'oppose' if b>0>g else 'tie'
   pairs[i]=dict(good=g,bad=b,result=tag)
   fam[item['family']].append(i)
  w={t:[mean(int(pairs[i]['result']==t) for i in vs) for vs in fam.values()] for t in ('true','false','match','oppose','tie')}
  rng=random.Random(621041);v=w['true']
  boot=sorted(sum(rng.choices(v,k=len(v)))/len(v) for _ in range(20000))
  res[name]=dict(counts=Counter(z['result'] for z in pairs.values()),family_mean={t:mean(xx) for t,xx in w.items()},family_ci95=[boot[500],boot[19499]],
   good_wins=sum(v['good']>0 for v in pairs.values()),bad_wins=sum(v['bad']>0 for v in pairs.values()),pairs=pairs)
  if dispute:res[name]['undisputed']=Counter(z['result'] for i,z in pairs.items() if i not in {u[0] for u in dispute.values()})
 rr=[res[a]['family_mean']['true'] for a in ('native','lrec')]
 res['decision']=dict(both_below_half=max(rr)<.5,both_above_80=min(rr)>=.8)
 save('claim_stats.json',res)
if __name__=='__main__':follow();claims()
