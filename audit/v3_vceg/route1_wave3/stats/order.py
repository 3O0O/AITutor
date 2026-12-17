"""Post-hoc characterisation of order ambiguity on B. No vote replacement in the main test."""
from common import *
from bridge import PAIRS,decision,reference,Blocks,SYSTEMS
def analyze(p):
 rows=get(p/'B_join.json')
 d=get(p/'bridge.json')
 b=Blocks(20000)
 result={}
 for name in SYSTEMS:
  subsets=defaultdict(Counter);hits=[];ns=[];net=[];adv=[];perP=[];raw=[]
  for r in rows:
   ref=reference(r['arms'],'SE');z=r['arms'];t=m=j=gain=0
   for pair in PAIRS:
    a,c=pair
    x,y=r['pairs'][pair][name]
    select,category=decision([x,y])
    label='SE' if ref[pair]else 'SS' if all(all(q['math']=='S'for q in z[h]['raters'])for h in pair)else'other'
    for group in ['all',label]:
     kind=category if category!='conflict'else 'always_first' if x==a else 'always_second'
     subsets[group][kind]+=1
    fixed=min(pair,key='ACB'.index)
    if ref[pair]:
     t+=1;m+=(1 if select is None else 2*int(select==ref[pair]))
     j+=2*int(fixed==ref[pair])
    gain+=z[select]['P'] if select else (z[a]['P']+z[c]['P'])/2
   ns.append(2*t);hits.append(m);net.append((m-j)/6);perP.append(gain/3)
   adv.append(gain/3-(2*z['A']['P']+z['C']['P'])/3)
  a=dict(by_subset=subsets,math_halfcredit=sum(hits)/2,over_fixed=statistics.mean(net),over_fixed_ci=b.mean_ci(net),P_over_fixed=statistics.mean(adv),P_over_fixed_ci=b.mean_ci(adv),P_over_R=statistics.mean(perP),P_over_R_ci=b.mean_ci(perP))
  b.ratio(a,'expected_SE',hits,ns)
  assert abs(a['P_over_R']-d['systems'][name]['outcomes']['P']['policy'])<1e-12
  assert sum(subsets['all'].values())==192 and sum(subsets['SE'].values())==58
  assert subsets['all']['valid']==d['systems'][name]['decisions']['all']['valid']
  result[name]=a
 return result
if __name__=='__main__':
 p=Path(sys.argv[1]);s=analyze(p);save(p/'order.json',s)
 for k,y in s.items():print(k,round(y['expected_SE'],4),[round(v,4)for v in y['expected_SE_ci']],round(y['P_over_fixed'],4),[round(v,4)for v in y['P_over_fixed_ci']])

