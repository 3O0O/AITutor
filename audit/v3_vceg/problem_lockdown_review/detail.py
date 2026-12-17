from history import *
r=read("answers.json");ff=read(p/'follow/scores.json')
out={}
for z in 'FU':
 for accept in ('VG','V','I','W'):
  ss=[i for i,v in r[z]['ids'].items() if v[1] in accept and v[-1]=='Y']
  out[z+accept]=dict(n=len(ss),cap=sum(r[z]['ids'][i][2]=='length' for i in ss),
   H={t:{**{a:sum(w['y'+t]=='H' for w in ff if w['arm']==a and w['id'] in ss) for a in 'DE'},
         **{a:sum(jj[i][a]['H'+t] for i in ss) for a in 'TUF'}} for t in ['800','1600']})
out["D800"]={}
for name,roster in [('all',ids),('TR_C',c),('hist_E',e),('live_E',en)]:
 ss=set(roster)&set(ids)
 out["D800"][name]=[sum(w['y800']=='H' for w in ff if w['arm']=='D' and jj[w['id']]['T']['idx'] in ss),len(ss)*4]
out['concordance']={}
for z in 'TUF':
 for pool in ['all','repair']:
  group=[v for v in r[z]['ids'].values() if pool=='all' or v[-1]=='Y']
  out['concordance'][z+pool]=Counter(v[0]+'_'+v[1] for v in group)
save('detail.json',out)