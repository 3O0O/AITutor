"""Figure 4. Only frozen estimates. Left-right positions are tagged for PDF readback."""
import json,os,math
from paperplot import Paper, BLUE, VERM, GREEN, INK, MUTED, HAIR, ROOT, check,digest
def load(p):
 f=check(p)
 return json.loads(f.read_bytes())
old=ROOT.parent.parent/'route1_wave2/results/matrix.json'
a,b,c=[ROOT.parent/'results'/f for f in ('a1.json','a2.json','bridge.json')]
data=load(old)['systems'];pr=load(a);ll=load(b);real=load(c)['systems']
assert all(ll[s]['strict']['overall']==data[s]['strict']['overall']for s in ll)
def link(f,path):return os.path.relpath(f,ROOT)+'#'+path
def pct(v):return f'{v*100:.1f}'
def sign(v):return f'{v*100:+.2f}'.replace('-','−')
labels={'lrec':'LREC 0.5B','native':'Native 1.5B','prm':'PRM 7B','Llama':'Llama 8B','J2':'Mistral 24B','J1':'Qwen3 32B','J4':'32B + SymPy','I1':'PRM · I1','I2':'PRM · I2','I3':'PRM · I3'}
roster=['lrec','native','prm','Llama','J2','J1','J4']
methods=roster[:2]+['I1','I2','I3']+roster[3:]
assert set(roster)==set(data) and set(methods)==set(real)
n=len(pr['records']['I1']);N=data['J1']['strict']['overall']['N']
p=Paper('fig4_judge_prm_matrix',560,'Verdict delivery, mathematical validity and transfer on paired classroom replies')
def title(x,y,t):p.text(x,y,t,size=10.6,bold=True)
def center(x,y,t,**kwargs):p.text(x,y,t,align='center',**kwargs)
def note(x,y,t):p.text(x,y,t,color=MUTED,align='right')
def heads(xs,y,ts):
 for x,t in zip(xs,ts):center(x,y,t,bold=True)
title(7,10,'(a)  Strict votes on controlled dialogues')
note(478,10,f'{n} families   ·   {N:,} votes per judge   ·   %')
xs=(118,197,272)
heads(xs,28,['Delivered','Right if valid','Right overall'])
p.text(7,28,'Judge',bold=True)
axis=p.axis(322,471,38,140,0,100,(0,50,100))
for i,s in enumerate(roster):
 y=45+14.7*i
 if s in ('Llama','J2'):p.line(6,y-7.35,306,y-7.35)
 r=data[s]['strict']['overall']
 assert math.isclose(r['C_over_N'],r['C_over_D']*r['D_over_N'])
 p.text(7,y,labels[s])
 for j,k in enumerate(['D_over_N','C_over_D','C_over_N']):
  center(xs[j],y,pct(r[k]),color=BLUE if j==2 else INK,bold=j==2)
 p.point(axis,y,100*r['C_over_N'],key='strict_'+s,unit='%',source=link(old,'systems.'+s+'.strict.overall.C_over_N'))
p.line(6,158,480,158)
title(7,171,'(b)  Endorsement · all four votes')
title(254,171,'(c)  PRM · content pairs')
heads([95,145,206],189,['Strict','Tolerant','Structured'])
heads([370,443],189,['All four','Follows'])
p.line(243,166,243,248)
for i,s in enumerate(['J2','J1','J4']):
 y=205+15*i
 if i%2==1:p.rect(5,y-7,231,14,'#EFF5F9');p.rect(251,y-7,229,14,'#EFF5F9')
 p.text(7,y,dict(J2='J2 · 24B',J1='J1 · 32B',J4='J4 · tool')[s])
 for j,k in enumerate(['strict','tolerant','main']):
  v=ll[s][k]['endorsement']['four']
  center([95,145,206][j],y,str(v),color=BLUE if j==2 else INK,bold=j==2)
 t=['I1','I2','I3'][i];u=pr['counts'][t]
 p.text(254,y,['I1 · joined','I2 · separated','I3 · isolated'][i])
 center(370,y,str(u['correct']),color=BLUE,bold=True)
 center(443,y,str(u['follow'])if i<2 else 'n/a',color=VERM if i<2 else MUTED,bold=i<2)
p.text(7,253,f'Counts out of {n} families. I3 omits the student claim, so following it cannot be tested.',color=MUTED)
p.line(6,264,480,264)
title(7,277,'(d)  Which reply wins on the same classroom prefix?')
n_real=load(c)['systems']['J1']['outcomes']['P']['n']//3
note(478,277,f'{n_real} discovery families')
targets=('SE','L','P')
ns=[real['J1']['targets'][t]['all']['eligible']for t in targets]
p.text(7,297,'Judge',bold=True)
heads([110,166,218],297,['Math','L','P'])
for i,d in enumerate(ns):center([110,166,218][i],309,'n = '+str(d),color=MUTED)
center(365,297,'P vs equal odds within pair (pp)',bold=True)
mx=max(abs(y)*100 for u in real.values()for y in u['outcomes']['P']['lift_ci'])
span=max(1,math.ceil(mx))
ax=p.axis(271,424,316,445,-span,span,(-span,0,span))
for i,s in enumerate(methods):
 y=322+14.5*i
 p.text(7,y,labels[s])
 u=real[s]
 if s in ('I1','Llama','J2'):p.line(6,y-7.25,245,y-7.25)
 for j,t in enumerate(targets):
  z=u['targets'][t]['all']
  assert z['eligible']==ns[j] and z['strict']==z['correct']/z['eligible']
  center([110,166,218][j],y,pct(z['strict']),color=INK if j!=0 else BLUE,bold=j==0)
 o=u['outcomes']['P'];v=o['lift'];lo,hi=o['lift_ci']
 p.point(ax,y,100*v,100*lo,100*hi,color=VERM,shape='diamond',key='lift_'+s,unit='pp',source=link(c,'systems.'+s+'.outcomes.P.lift & lift_ci'))
 note(479,y,sign(v))
p.text(7,472,'Strict agreement (%) on eligible pairs. Bars show 95% intervals from resampling whole families.',color=MUTED)
p.line(6,483,480,483)
title(7,496,'(e)  New accuracy by prior vote availability')
note(478,496,'Controlled dialogues   ·   %')
sel=ROOT.parent/'results/selection.json'
sh=load(sel)
heads([213,290,369,451],513,['J1','J2','J4','Pooled'])
for i,key in enumerate(['was_delivered','was_missing']):
 y=530+16*i
 if i:p.rect(5,y-7,474,14,'#EFF5F9')
 p.text(7,y,['Previously valid','Previously missing'][i])
 for x,k in zip([213,290,369,451],['J1','J2','J4','pooled']):
  v=sh[k]['combined'][key]
  center(x,y,pct(v['conditional']),color=INK if not i else VERM,bold=bool(i))
p.finish(sources=[ROOT/'fig4.py',old,a,b,c,sel],caption=(
 'Panels a–c use identical controlled dialogues. Overall correctness equals the share of delivered votes times accuracy among delivered votes. The three columns of b use the original strict parser, the prespecified tolerant parser and the new structured run. '
 'PRM success requires a preference for the true claim under both student assertions and both orders. In c, following requires the verdict to track the student on both assertions. '
 'Panel d uses new anonymous pairwise judgments of the original discovery replies. Math compares two blind S labels against two E labels. L and P use empirical non-ties, with unresolved judge pairs retained as misses. '
 'Policy lift averages all pairs, including transfer ties. Unresolved judge choices receive the pair mean. Intervals resample families, not votes. Panel e gives accuracy conditional on a vote in the new structured run, by delivery status in the original strict run. Pooled rates are descriptive and share cases and model weights.'),
 alt='Controlled votes and real replies use different targets. PRM all-four counts are '+', '.join(str(pr['counts'][s]['correct'])for s in ['I1','I2','I3'])+' from joined to isolated. Real reply policy effects in pp are '+', '.join(labels[s]+' '+sign(real[s]['outcomes']['P']['lift'])for s in methods)+'.')

