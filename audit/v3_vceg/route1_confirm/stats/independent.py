"""Independent direct arithmetic cross-check of all three predeclared point estimates."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter, defaultdict
import json,sys,math
def get(p):return json.loads(p.read_bytes())
def check(p):
 d=get(p/'decision.json');rows=get(p/'joined.json');r=get(p/'review.json');hmw=get(p/'HMW.json')
 for scope,P in {'all':['AB','AC','BC'],'AB':['AB']}.items():
  t=d['groups'][scope]
  assert t['math']['n']==192*len(P)
  m=r['pairs'][scope]['SE'];assert m.get('correct',0)==t['math']['strict_correct'] and m.get('valid',0)==t['math']['valid']
  assert sum(m.get(i,0)for i in ('valid','two_missing','one_missing','first','second'))==t['math']['eligible']
  for method in ('closed','n800','n1600','math'):
   gain=defaultdict(F);key=t[method];eligible=0
   for row in rows:
    for pair in P:
     a,b=pair
     if method=='math':
      if {row['math'][a],row['math'][b]}=={'SS','EE'}:
       eligible+=1
       v={k:F(int(row['math'][k]=='SS'))for k in pair}
      else:v={a:F(1,2),b:F(1,2)}
     else:v={k:F(val)for k,val in row[method].items()}
     v['?']=(v[a]+v[b])/2
     pick=v[row['picks'][pair]]
     refs=dict(random=v['?'],ACB=v['C' if pair=='BC'else 'A'],CBA=v['B' if pair=='AB'else 'C'],permuted=sum(v[x['picks'][pair]]for x in rows if x['shard']==row['shard'])/8)
     if method!='math':refs.update(R=v['R'],X=v['X'])
     for k,u in refs.items():gain[k]+=pick-u
   for k in gain:
    assert abs(float(gain[k]/len(rows)/len(P))-key['contrasts'][k]['estimate'])<1e-12
   if method=='math':assert eligible==key['eligible']
   else:
    for a in 'ABCRX':
     assert sum(F(row[method][a])for row in rows)*16==hmw[method]['two'][a]['H']
   for g in key['contrasts'].values():
    for k in ('ci95','bonf3'):
     if k not in g:continue
     ci=g[k];assert [min(ci[t][0]for t in ('family','component')),max(ci[t][1]for t in ('family','component'))]==ci['envelope']
 c=d['groups']['all']['closed']['contrasts'];m=d['groups']['all']['math']['contrasts']['ACB']
 lo,hi=c['ACB']['bonf3']['envelope']
 go=c['ACB']['estimate']>=.03 and lo>0 and c['R']['bonf3']['envelope'][0]>0
 narrow=hi<.03 and m['bonf3']['envelope'][0]>0
 assert d['decision']['verdict']==('Go'if go else'Narrow'if narrow else'Stop')
 print('Exact direct policy contrasts, pair denominators, interval envelopes and verdict verified.')
if __name__=='__main__':check(Path(sys.argv[1]))
