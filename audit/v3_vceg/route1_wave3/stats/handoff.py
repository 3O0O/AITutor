"""Descriptive only, fixed pairs. Never evaluate a new action or replace a vote."""
from common import *
def grade(a):
 x,y=(z['math'] for z in a['raters'])
 return x if x==y else '-'
def differences(rows,kind='math'):
 st={}
 for pair in ['AB','AC','BC','all']:
  units=[]
  for t in rows:
   u=t['arms'];v=[]
   for p in t['pairs']:
    if pair not in (p,'all'):continue
    a,b=p
    def key(l):
     r=u[l]['raters']
     if kind=='math':return grade(u[l])
     if all(z['student']=='E'for z in r):
      if all(z['repair'] in 'DW'for z in r):return 'S'
      if all(z['repair'] in 'MF'for z in r):return 'E'
     return '-'
    if {key(a),key(b)}!={'S','E'}:continue
    hi,lo=(a,b)if key(a)=='S' else(b,a)
    v.append((hi,lo,{n:u[hi][n]-u[lo][n]for n in ['L','P','long']}))
   units.append(v)
  pairs=[y for v in units for y in v];it=dict(n=len(pairs),families=sum(bool(v)for v in units),direction=dict(Counter(a+'>'+b for a,b,_ in pairs)))
  for endpoint in ['L','P','long']:
   sums=[sum(d[endpoint]for a,b,d in v)for v in units];ns=list(map(len,units))
   if not sum(ns):continue
   diffs=[d[endpoint]for a,b,d in pairs]
   rng=random.Random(17032026);z=[]
   for _ in range(20000):
    sel=rng.choices(range(64),k=64);n=sum(ns[i]for i in sel)
    if n:z.append(100*sum(sums[i]for i in sel)/n)
   z.sort();it[endpoint]=dict(adv=100*sum(sums)/sum(ns),positive=sum(q>0 for q in diffs),zero=diffs.count(0),negative=sum(q<0 for q in diffs),ci=[z[int(.025*len(z))],z[-int(.025*len(z))-1]],bootstrap=len(z))
  st[pair]=it
 return st
def parts(rows):
 result={}
 for p in ['AB','AC','BC']:
  g=defaultdict(list);a,b=p
  for row in rows:
   v=row['arms'];g[grade(v[a])+grade(v[b])].append([v[a][k]-v[b][k]for k in ['L','P','long']])
  result[p]={m:dict(n=len(v),L_net_points=100*sum(x[0]for x in v)/64,P_net_hits=round(sum(x[1]for x in v)*16),long_net_hits=round(sum(x[2]for x in v)*16))for m,v in sorted(g.items())}
 return result
def main(rows):
 assert len(rows)==64
 return dict(math=differences(rows),repair=differences(rows,'repair'),stratified=parts(rows))
if __name__=='__main__':
 r=main(get(sys.argv[1]));save(sys.argv[2],r);print(r['math']['all'],r['repair']['all'],r['stratified']['AC'])

