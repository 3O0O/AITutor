"""Additional cross-tutor falsification and control cells. Fixed labels only."""
from metrics import *
def run():
 lab={un(k):o for k,o in read('all_labels.json').items()}
 ans={}
 for j in (hist,new):
  keys=[(k,(j,'TR','N',k[-1])) for k in colkeys(j,'E','N') if 'transfer' in data[k]]
  def record(kp):
   out={}
   for name,sub in [('paired',kp),('error_both',[(e,t) for e,t in kp if all(lab[k]['E'] in 'AMGDL' for k in [e,t])])]:
    summary={}
    for k1,t in enumerate(['E','TR']):
     v=[xy[k1] for xy in sub]
     summary[t]=dict(basic(v),E=Counter(lab[k]['E'] for k in v),R=Counter(lab[k]['R'] for k in v),F=Counter(lab[k]['F'] for k in v),Z=Counter(lab[k]['Z'] for k in v))
     if j==hist:summary[t]['sameH']=sum(same(k) for k in v)
    contrasts={}
    if j==hist:contrasts['same_task_delta_E_TR']=clust([(group[e[-1]],pp(same(e)-same(t)),1) for e,t in sub])
    for f in ['accepted','unrepaired','student_error','no_correct_result','sound','teacher_error']:
     z=lambda k:lab[k]['flags'][f]
     changed=[(a,b) for a,b in sub if z(a)!=None and z(b)!=None and z(a)!=z(b)]
     contrasts[f]=clust([(group[a[-1]],pp((H(a)-H(b))*(z(a)-z(b))),1) for a,b in changed])
    out[name]=dict(arms=summary,contrasts=contrasts,delta_E_TR=dsum(sub))
   return out
  ans[j]=dict(all=record(keys),no_discovery=record([(a,b) for a,b in keys if group[a[-1]] not in disc]))
  if j==hist:ans[j]['separate']=record([(a,b) for a,b in keys if group[a[-1]] not in livef|disc])
 totals={}
 for t in ['TR','E']:
  z=[k for k in lab if k[1]==t and 'transfer' in data[k]]
  totals[t]={u:basic(v) for u,v in part(z,lambda k:lab[k]['Z']).items()}
 ans['byZ']=totals
 return ans
if __name__=='__main__':save('crosscheck.json',run())
