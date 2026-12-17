from stats import *
def budget():
 checkfile('budget.sha',True)
 data=read('joined.json')
 inp={(v['id'],v['arm']):v['input_n'] for v in read('raw/final0.json')}
 out={}
 for a in 'TUF':
  vals={}
  for i,z in data.items():
   trigger=keep=reboot=prefix=extraK=extraR=base=second_prefill=0
   for t,(u,v,length) in enumerate(z[a]['draws']):
    prefix+=min(800,length);base+=int(u=='H')
    if u=='M' and length>=800:
     trigger+=1;keep+=3*int(v=='H');extraK+=length-800
     second_prefill+=inp[i,a]
     reboot+=sum(uu=='H' for j,(uu,_,_) in enumerate(z[a]['draws']) if j!=t)
     extraR+=sum(min(800,l) for j,(_,_,l) in enumerate(z[a]['draws']) if j!=t)
    else:
     keep+=3*int(u=='H');reboot+=3*int(u=='H')
   vals[i]=dict(trigger=trigger,base=base,keep=keep,restart=reboot,delta=keep-reboot,
     original_tokens=prefix,extra_keep=extraK,extra_restart=extraR/3,extra_prefill=second_prefill,panel=z[a]['panel'])
  def summary(v):
   n=4*len(v)
   sumf=lambda name:sum(e[name] for e in v)
   z=inference([e['delta'] for e in v],12);q=z['ci95']
   return dict(draws=n,triggers=sumf('trigger'),keep_hits=sumf('keep')/3,restart_hits=sumf('restart')/3,
    keep_rate=sumf('keep')/3/n,restart_rate=sumf('restart')/3/n,base_rate=sumf('base')/n,net=z,
    original_tokens=sumf('original_tokens'),extra_keep=sumf('extra_keep'),extra_restart=sumf('extra_restart'),extra_prefill=sumf('extra_prefill'),
    meaningful=(q[0]>0 or q[1]<0) and abs(z['delta_pp'])>=3)
  out[a]=dict(all=summary(list(vals.values())),drop={p:summary([v for v in vals.values() if v['panel']!=p]) for p in ('115316','115424','115721')},sources=vals)
 save('budget_stats.json',out)
if __name__=='__main__':budget()
