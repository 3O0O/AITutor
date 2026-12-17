"""Post hoc source answer annotation separate from local repair and delayed transfer."""
from history import *
s={(x['id'],x['arm']):x for x in read(p/'raw/students.json')}
key=read('key.json');rev=read('review_key.json')
base={};second={}
def load(mark):
 first=mark=='grades'
 ky=key if first else rev if mark=='checked' else read('extra_key.json')
 scores=base if first else second
 for i in range(3):
  pack={v['k']:v for v in map(json.loads,Path(('pack' if first else mark if mark=='extra' else 'review')+'%d.jsonl'%i).read_text().splitlines())}
  rows=Path(mark+'%d.tsv'%i).read_text().splitlines()
  assert len(pack)==len(rows)==len(set(r.split('\t')[0] for r in rows))
  for l in rows:
   z=l.split('\t');u,t=z[:2];x,a,r=ky[u];res=pack[u]['response']
   assert r==i and (x,a) not in scores and res==s[x,a]['text']
   if first:
    assert len(z)==3 and t in ('C','W','I','X') and ((z[2] and z[2] in res) or (z[2]=='EMPTY' and not res.strip()))
   else:assert len(z)==4 and t in ('V','G','I','W','X') and 'ref' not in pack[u]
   scores[x,a]=t
 assert len(scores)==len(ky)
load('grades')
assert len(base)==len(s)==372
assert all(s[x,a]['length']==jj[x][a]['len'] for x,a in s)
load('checked');load('extra')
assert set(second)==set(base)
def stats(xy):
 ct=Counter()
 for k in xy:
  x,a=k; b=base[k];g=second.get(k,'-')
  ct['sec_'+g+'_'+s[k]['finish']]+=1;ct[b]+=1;ct['primary_'+b+'_'+s[k]['finish']]+=1;ct['secondary_'+g]+=1;ct[s[k]['finish']]+=1
  for t in ('H800','H1600'):ct[t]+=jj[x][a][t]
 return dict(n=len(xy),**ct)
res={}
for a in 'TUF':
 ks=sorted([k for k in s if k[1]==a])
 sel=[k for k in ks if jj[k[0]][a]['repair']]
 if second:assert set(sel)<=set(second)
 r={'all':stats(ks),'repair':stats(sel),'rep_correct':stats([k for k in sel if base[k]=='C']),'rep_other':stats([k for k in sel if base[k]!='C']),'ids':{k[0]:[base[k],second.get(k,'-'),s[k]['finish'],jj[k[0]][a]['vote']] for k in ks}}
 for name,opt in [('correct','VG'),('justified','V'),('wrong','W'),('unfinished','I')]:
  r['repaired_'+name]=stats([k for k in sel if second[k] in opt])
 res[a]=r
def difference(a,b,fn):
 return effect([int(fn(i,a))-int(fn(i,b)) for i in sorted(jj)])
for a,b in ('FU','FT','UT'):
 res[a+b]=dict(primary=difference(a,b,lambda i,w:base[i,w]=='C'),joint=difference(a,b,lambda i,w:base[i,w]=='C' and jj[i][w]['repair']),primary_cross=Counter(base[i,b]+base[i,a] for i in jj),transition=Counter(str(int(base[i,b]=='C'))+str(int(base[i,a]=='C')) for i in jj))
 for name,accept in [('numeric','VG'),('rigorous','V')]:
  res[a+b][name]=difference(a,b,lambda i,w:second[i,w] in accept)
  res[a+b][name+'_joint']=difference(a,b,lambda i,w:second[i,w] in accept and jj[i][w]['repair'])
res['mismatch']={i+'_'+a:[base[i,a],v] for (i,a),v in second.items() if base[i,a]!=('C' if v in ['V','G'] else v)}
save('answers.json',res)
