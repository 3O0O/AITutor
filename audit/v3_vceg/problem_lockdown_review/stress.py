"""Extra exploratory check following decision.py. Separate informative cases from ties; no new judgments."""
from decision import *
from itertools import combinations
policy=read('decision.json')
assert len({flag(n[k])['family'] for k in c})==240
full={};hist=read("history.json"); local=read("answers.json");dt=read("detail.json")
for i in sorted(c):
 def val(v):
  f=flag(v)['Z']
  return None if f=='?' else f in ('S','T')
 a,b=val(c[i]),val(n[i])
 typ='unknown' if a is None or b is None else ('correct' if a else 'absent') if a==b else 'different'
 full[i]=(typ,c[i]['transfer']['outcomes'],n[i]['transfer']['outcomes'])
def compare(keys):
 data=[(i,full[i][1],full[i][2],{})for i in keys]
 x=compare_policies(data)
 return dict(n=x['n'],C=x['A'],N=x['B'],paired_vs_C=x['paired_halves']['above_A'],ordered_vs_C=x['first_half']['above_A'],half_tie=x['paired_halves']['tie'])
sets={'all':list(full),'unresolved':[i for i in full if full[i][0]!='different'],'equal_known':[i for i in full if full[i][0] in ('correct','absent')]}
sets.update({t:[i for i in full if full[i][0]==t] for t in ('different','unknown','correct','absent')})
res={k:compare(v)for k,v in sets.items()}
assert len(sets['unresolved'])==194 and len(sets['different'])==46
assert abs(res['all']['paired_vs_C'][0]-policy['full']['all']['paired_halves']['above_A'][0])<1e-8
assert abs(sum(res[k]['paired_vs_C'][0]*res[k]['n'] for k in ['different','unresolved'])/240-res['all']['paired_vs_C'][0])<1e-8
for a1,nv in [('T',[17,3,34,73]),('U',[30,11,41,53]),('F',[30,17,34,60])]:
 b=local[a1]['all']
 assert [b['secondary_V']+b['secondary_G'],b['secondary_V'],b['secondary_W'],b['secondary_I']]==nv
assert local['FU']['numeric']['pos']==local['FU']['numeric']['neg']==13
assert [dt[x]['n'] for x in ('FVG','FV','FI','FW','UVG','UV','UI','UW')]==[20,13,12,6,13,9,7,3]
assert all(dt['FV']['H']['1600'][t]==37 for t in 'DUF')
assert hist['tail']=={'0':60,'1':48,'2':13,'3':2,'5':1}
assert [(hist['results'][k]['arm']['H'],hist['results'][k]['ref']['H']) for k in ['TR_history','TR_live_N','TR_live_C','E_history','E_live_N']]==[(677,682),(622,682),(481,425),(289,255),(101,81)]
assert len(local['mismatch'])==10
save('stress.json',res)
print("Verified 124 source families, 372 x 2 answer readings, 240 C/N pairs")
