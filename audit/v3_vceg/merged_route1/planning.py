"""Prospective arithmetic only. No power guarantee for the conjunctive gate."""
import json,math
from pathlib import Path
from statistics import NormalDist
z=NormalDist().inv_cdf
D,V,K=64,192,6
alpha=(D+V)*(16+8+4*(16+8))
beta=V*5*K
assert (alpha,beta)==(30720,5760)
# Times include model loads, pilot, logs and checks within the corresponding tranche.
run_sec={'pairs_and_prefix':840,'alpha_D':1280,'alpha_V':3840,'beta_V':960,
         'judges_and_prm':2160,'safety':900}
cap=sum(run_sec.values())
assert cap==9980 and cap<=3*3600
out=dict(trials={'alpha':alpha,'beta':beta,'alpha_lessons':256*4*2,'beta_lessons':192*4*6},
 planned_seconds=run_sec,expected_hours=round((cap-run_sec['safety'])/3600,5),cap_hours=round(cap/3600,5),
 balance_when_capped=round(6.7214-cap/3600,5),
 student_rate_floor=(alpha+beta)/(6080+900),marginal_80pct={},decision_note='Effect for 80% marginal power to reject zero (positive tail, alpha=.025). Does not include minimum point estimate, joint criteria, or interim stop.')
for sd in [15,20,25,35,43]:
 a=sd*(z(.975)+z(.8))
 out['marginal_80pct'][sd]={'at_192':round(a/math.sqrt(V),3),'n_for_3':math.ceil((a/3)**2)}
# Bonferroni interval half widths via Wilson for 4 judges and 2 success tasks.
def wil(k,n):
 q=z(1-.05/16)
 u=q**2/n
 p=k/n
 v=q*math.sqrt(p*(1-p)/n+q*q/(4*n*n))
 return [round((p+u/2+x*v)/(1+u),5)for x in [-1,1]]
out['wilson_example_128']={k:wil(k,128) for k in [85,90,100,110,115,116,120,124]}
f=Path(__file__).resolve().parent/'logs/planning.json'
data=json.dumps(out,indent=2)
if f.is_file():assert f.read_text()==data
else:f.write_text(data)
print('OK: design arithmetic (no experiment).')
