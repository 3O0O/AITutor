"""Post-outcome diagnostics only. Do not use B oracle choices for training or selection."""
from analyze import *
import itertools
p=read('hidden/exam.json');split=read('inputs/split.json')
ids=sorted(k for k in split if split[k]=='test')
s=read('statistics.json');d=read('cells.json')
modes=s['modes'];out={}
def h(k,m,a,mode):return d[k]['metrics'][str(m)][a][mode].get('H',0)
armcheck=set();by=defaultdict(dict);agree=defaultdict(Counter);strict=defaultdict(Counter);duplicate=0
def last_box(t):
 i=t.rfind('\\boxed{')
 if i<0:return ''
 depth=1
 for j in range(i+7,len(t)):
  depth+=(t[j]=='{')-(t[j]=='}')
  if not depth:return t[i+7:j]
 return ''
for tag,keys in read('inputs/blocks.json').items():
 a={key(x):x for x in read('raw/'+tag+'.score.json')}
 for row in read('raw/'+tag+'.final.json'):
  k,m,j,t=key(row)
  ans=str(p[k][m]['answer'])
  for mode in modes:
   pred=last_box(row[mode])
   grade=a[key(row)][mode]; ok='H' if pred.strip()==ans else 'M' if pred=='' else 'W'
   agree[mode][ok+grade]+=1
   assert (pred=='')==(grade=='M') and not (ok=='H' and grade!='H')
   if k in ids:
    by[mode,k,m,j][t]=int(grade=='H')
    strict[mode,k,m,t]['H']+=int(ok=='H')
 for x in read('raw/'+tag+'.class.json'):
  u=(x['k'],x['a'],x['s1']['text'],x['s2']['text'])
  duplicate+=int(u in armcheck);armcheck.add(u)
for mode,v in modes.items():
 ref=v['K'];other=v['other']
 rec={}
 for m in (0,1):
  g=[h(k,m,ref,mode) for k in ids];w=[h(k,m,other,mode) for k in ids]
  besth=sum(max(a,b) for a,b in zip(g,w))
  pair=Counter(str(by[mode,k,m,r][ref])+str(by[mode,k,m,r][other]) for k in ids for r in range(6))
  rec[m]=dict(base=sum(g),other=sum(w),hindsight_hits=besth,family_max_extra=besth-sum(g),family_max_pp=(besth-sum(g))*100/594,individual_paired=pair,one_per_draw_unattainable_max=594-pair['00'],both_full=sum(a==b==6 for a,b in zip(g,w)),both_tied=sum(a==b for a,b in zip(g,w)),full_K=sum(a==6 for a in g),full_other=sum(a==6 for a in w))
 g=lambda k,m,a:strict[mode,k,m,a]['H']
 fixed=max('GW',key=lambda a:sum(h(k,0,a,mode) for k in split if split[k]=='dev'))
 assert fixed==ref
 delta=[g(k,1,other)-g(k,1,ref) if g(k,0,other)>g(k,0,ref) else 0 for k in ids]
 out[mode]=dict(samples=rec,strict_vs_native=agree[mode],strict_test_conditional_K=summary(delta))
v=modes['closed']
out['changed']={k:[h(k,m,t,'closed') for m in (0,1) for t in 'GW'] for k in ids if v['actions'][k]['diag']!=v['K']}
out['dup_12']=duplicate
out['crosschecks']={'offline_agree':sum(v['actions'][k]['offline_last']==v['actions'][k]['offline_box'] for k in ids)}
for tag in ('box','last'):
 out['crosschecks'][tag+'_W_minus_G']=summary([d[k]['original']['1']['W'][tag]-d[k]['original']['1']['G'][tag] for k in ids])
out['crosschecks']['A_fit_extra']=sum(h(k,0,v['actions'][k]['diag'],'closed')-h(k,0,v['K'],'closed') for k in ids)
out['crosschecks']['delta_B_among_changed']=Counter(str(h(k,1,'W','closed')-h(k,1,'G','closed')) for k in out['changed'])
out['crosschecks']['A_B_no_selection_overlap']=sum(h(k,0,'W','closed')==h(k,0,'G','closed') and h(k,1,'W','closed')>h(k,1,'G','closed') for k in ids)
store('headroom.json',out)
print('Post-hoc headroom check',out['closed']['samples'][1])
