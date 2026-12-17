"""Planning ruler only. No held-out data are accessed, no significance tests on 192."""
from common import *
from bridge import PAIRS,decision,reference
def plan(p):
 x=get(p/'B_join.json');d=get(p/'bridge.json');g=d['systems']['J4']
 old=get(L/'results/ledger.json')
 costs=get(p/'ledger.json')
 # Static A, C, B ranking fixed before asking for confirmation. No held-out values.
 v=[];a=[];w=[];nv=[];correct=0;bad=0;valid=0
 for y in x:
  family_point=math_point=0
  refs=reference(y['arms'],'SE')
  values={k:z['P']for k,z in y['arms'].items()}
  for pair in PAIRS:
   h,j=pair
   pick=decision(y['pairs'][pair]['J4'])[0]
   value=values[pick]if pick else (values[h]+values[j])/2
   control=min(pair,key='ACB'.index)
   family_point+=value/3
   if refs[pair]:
    credit=float(pick==refs[pair]) if pick else .5
    math_point+=(credit-float(control==refs[pair]))/3
    valid+=1;correct+=credit;bad+=control==refs[pair]
  static=(2*values['A']+values['C'])/3
  a.append(100*family_point)
  v.append(100*(family_point-static))
  w.append(100*math_point)
 assert abs(statistics.mean(a)-100*g['outcomes']['P']['policy'])<1e-8
 def ruler(z):
  sd=statistics.stdev(z)
  return dict(mean=statistics.mean(z),sd=sd,normal_95_half_192=1.96*sd/math.sqrt(192),normal_95_half_149=1.96*sd/math.sqrt(149))
 teach=next(x['seconds']for x in old['jobs']if x['id']=='116517')
 judge=next(x['seconds']for x in costs['jobs']if x['stage']=='bqr')
 final=get(V/'results/ledger.json')['seconds']['T1']
 return dict(stage='unapproved proposal',judge='J4',development_only=dict(policy_minus_fixed_P_pp=ruler(v),policy_vs_R_pp=ruler(a),unconditional_SE_advantage_pp=ruler(w),math_den=valid,expected_math_J4=correct,expected_math_static=bad),
             seconds=dict(teach=3*teach,judges=3*judge,test=3*final,total=3*(teach+judge+final)),
             warning='linear projection, no queue, no guarantee of equal runtime, normal half-width heuristics only, actual clusters unobserved')
if __name__=='__main__':
 p=Path(sys.argv[1]);r=plan(p);save(p/'planning.json',r);print(r)
