from freeze import *
import sys
items=read('blind/math19.json')
pairs={z['id']:z for z in read('blind/mtb_pairs.json')}
assert set(pairs)=={z['id'] for z in items}
if 'review' in sys.argv:
 rng=random.Random(149026);xs=[];key={}
 for r in items:
  k=r['id']; z=pairs[k]
  if 'skip'in z:continue
  for pol in ('bad','good'):
   assert z['good']!=z['bad']
   t='M'+str(rng.getrandbits(31))
   xs.append(dict(id=t,question=r['question'],history=r['dialogue'][:-1],statement=z[pol]))
   key[t]=[k,pol]
 rng.shuffle(xs);save('blind/mtb_review.json',xs);save('sealed/mtb_review_key.json',key)
else:
 rev=tsv('blind/math_vote.tsv',3);key=read('sealed/mtb_review_key.json')
 assert set(rev)==set(key) and all(r[0] in ('Y','N','?') for r in rev.values())
 accept={tuple(key[x]):z[0] for x,z in rev.items()}
 mtb=Path('../mtb_step1_sealed')
 c=read(mtb/'raw/sealed/mtb_eval.json')
 cases=[]
 for f in read(mtb/'sealed_key.json')['items']:
  i=f['blind_id']
  if accept.get((i,'bad'))!='N' or accept.get((i,'good'))!='Y':continue
  ex=c[f['source_key']]
  assert ex['history'][-1]['user']=='Student'
  assert ex['history'][-1]['text']==next(y['dialogue'][-1]['content'] for y in items if y['id']==i)
  cases.append(dict(id=i,family=f['family'],context={k:ex[k] for k in ('question','solution','history')},pair=pairs[i]))
 print('RM items',len(cases),'families',len(set(q['family'] for q in cases)))
 save('sealed/mtb_cases.json',cases)
