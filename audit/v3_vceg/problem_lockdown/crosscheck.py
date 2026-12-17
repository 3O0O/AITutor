"""Check the adjudicated numerical claims separately from raw file integrity."""
from stats import *
r=Path('../PROBLEM_LOCKDOWN_VERDICT.md').read_text()
assert r==''.join(Path('report_'+s+'.md').read_text() for s in ['top','body','mtb','end'])
a=read('trial_stats.json');j=read('joined.json');b=read('budget_stats.json')
g=read('raw/grades4.json')
p=read('follow_stats.json')
m=read('mtb_stats.json');c=read('claim_stats.json')
def vclose(x,y):
 assert round(x,2)==y,(x,y)
def check(z,d,l,h):
 for x,y in zip([z['delta_pp']]+z['simultaneous'],[d,l,h]):vclose(x,y)
t=a['overall']['arms']['T']
check(t['cap'],7.26,3.63,11.49)
fu=a['overall']['contrasts']['FU']
check(fu['repair'],12.10,2.42,21.77)
check(fu['H800'],1.41,-3.83,6.85)
check(p['history']['TE']['800']['effect'],.20,-4.64,4.64)
check(p['history']['ED']['800']['effect'],2.62,-4.03,9.27)
check(p['forced']['T']['effect'],5.44,2.42,9.07)
panel=[]
for group in ['115316','115424','115721']:
 ids=[q['id'] for q in read('sealed/cases.json') if q['panel']==group]
 panel.append([len(ids)]+[sum(j[i][z][key] for i in ids) for key in ('repair','H800','H1600') for z in 'TUF'])
assert panel==[[40,0,9,12,73,65,55,76,77,66],[36,0,4,8,32,26,30,42,41,44],[48,1,10,18,68,72,85,91,101,108]]
s=a['first2_vs_last2']['800']
for name in 'TUF':
 assert s[name]==[sum(x['y800']=='H' for x in g if x['arm']==name and x['draw']//2==h) for h in (0,1)]
claim='、'.join(f'{f-u:+d}（{f}−{u}）' for f,u in zip(s['F'],s['U']))
assert claim in r and sum(s['F'])-sum(s['U'])==fu['H800']['net']
assert [p['counts'][z+q]['H'] for q in ('800','forced','1600') for z in 'TUF']==[173,163,170,200,199,200,209,219,218]
assert [p['counts'][z+q]['H'] for q in ('800','1600') for z in 'DE']==[159,172,214,217]
assert t['moves']==dict(HH=173,WW=161,MM=18,MW=108,MH=36)
assert p['forced']['T']['original_new_hit_retained']==14
assert [sum(p['history']['TE']['800']['moves'][k] for k in ks) for ks in [('WH','MH'),('HM','HW')]]==[46,45]
assert b['T']['drop']['115721']['net']['net']==0
for z,v in zip('TUF',[3.49,8.20,7.46]):vclose(b[z]['all']['net']['delta_pp'],v)
for z,num in zip(['native','lrec'],[[6,4,5,3],[8,6,4,0]]):
 assert m[z]['main']['counts']['always_negative']==19
 assert c[z]['pairs']['0010']['result']=='match'
 assert [round(18*c[z]['family_mean'][key]) for key in ['true','false','match','oppose']]==num
assert not c['independent_check_disputes']
old=read('draft_audit/manifest_before_copycheck.json')
for f,current in [('verify.py','initial_verify.txt'),('report_body.md','initial_body.txt'),('../PROBLEM_LOCKDOWN_VERDICT.md','superseded_report.txt')]:
 assert old[f]==sha('draft_audit/'+current)
for f,h in old.items():
 if f not in ['verify.py','report_body.md','../PROBLEM_LOCKDOWN_VERDICT.md']:assert h==sha(f)
print('report verified, H800 split',claim)
