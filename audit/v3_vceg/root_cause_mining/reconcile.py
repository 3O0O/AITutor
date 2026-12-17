"""Numeric audit of the claims in the PI report. Invoked by verify.py.
The control totals below are fixed independently of display formatting."""
from metrics import *
def reconcile():
 q=read('quant.json'); m=read('semantic.json'); d=read('deeper.json'); ch=read('checks.json'); s=read('split.json')
 r=read('census.json'); p=read('all_labels.json')
 def test(a,b):
  assert a==b,(a,b)
 def vals(a,*ks):return tuple(a[k] for k in ks)
 def short(v):return tuple(round(x,1) for x in v)
 def ci(v):return [round(x,1) for x in v['ci95']]
 stats=q['quality']['scored']
 test(vals(stats,'n','scored','H','W','M'),(2390,2152,21847,6558,6027))
 test(sum(stats[f] for f in ('H','W','M')),34432)
 test(len(set(group[i] for i in allowed)),456)
 test([len(v) for v in pairs.values()],[487,96,120,120])
 test([(x,y) for x,y in itertools.combinations((fast,old,new),2) if {group[i] for i in pairs[x]} & {group[i] for i in pairs[y]}],[])
 test({tuple(v) for v in part(pairs[hist],lambda i:data[hist,'TR','N',i]['problem']).values() if len(v)>1},{(231,414)})
 test(q['flow']['TRunique']['same_transfer']['00']['n'],150)
 for t,b in [('TR',(166,487,2316,2981,151,2120,44,528,41,281,29.9)),('E',(79,249,1152,1500,72,1047,20,260,22,120,12.3))]:
  h=q['flow'][t+'all'];f=h['cold_post']['00'];v=h['same_transfer'];adj=ch['historical'][t+'all']['same_adj_tight']
  test((f['n'],sum(z['n'] for z in v.values()),f['misses'],sum(z['misses'] for z in v.values()),v['00']['n'],v['00']['misses'],v['10']['n'],v['10']['misses'],v['01']['n'],adj['n'],round(adj['delta_pp'],1)),b)
 for tag,expected in zip(['115316TR','115424TR','115721TR','115721E'],[(34,96,1401,1628),(37,120,1630,2403),(29,120,2208,3342),(7,36,305,443)]):
  ff=q['persistence'][tag]['all']
  test((len(ff['persist_idx']),ff['base']['n'],ch['persistent'][tag+'ff']['full']['misses'],ch['persistent'][tag+'all']['full']['misses']),expected)
 for j,b,expected in [(old,'C',(546,743)),(new,'C',(447,666)),(new,'N',(449,679))]:
  test((sum(16-live(j,'TR',b,i) for i in q['persistence'][j+'TR']['all']['persist_idx']),q['cells'][j+'.TR.'+b]['all']['misses']),expected)
 test([ch['persistent']['115721TR'+n]['dedup']['misses'] for n in ('ff','all')],[1941,2961])
 test([m['agreement'][f]['same'] for f in 'ERTZFX'],[27,29,28,29,27,30])
 t=m['prevalence']['TRNC']
 test([t['codes']['E'][f]['n'] for f in 'AMDG'],[158,31,11,2])
 for f,b in zip(['student_error','accepted','unrepaired','teacher_error','wrong','no_correct_result','sound','accepted_given_error'],[(141,185,61,295,-15.2,-11.6,60),(113,185,45,295,-12.1,-9.8,70),(131,185,50,295,-14.5,-12.8,63),(127,185,49,294,-10.8,-5.2,58),(122,180,24,291,-21.9,-19.5,41),(124,180,30,291,-21.2,-20.1,46),(27,180,223,291,17.7,17.6,50),(113,141,45,61,1.0,0.5,23)]):
  z=t['flags'][f]
  test((*vals(z['fail'],'yes','n'),*vals(z['passed'],'yes','n'),round(z['adjust']['delta_pp'],1),round(z['within']['delta_pp'],1),z['within']['clusters']),b)
 u=d['deltas']['all']['no_correct_result']
 test(vals(u,'n','discordant','wins','exact','losses'),(234,46,7,11,28))
 test(short(u['diff'+f]['mean'] for f in 'HWM'),(-20.1,14.3,5.8))
 for f,b in [('accepted_given_error',[-10.3,11.4]),('teacher_error',[-13.2,2.9]),('no_correct_result',[-29.3,-10.9])]:
  test(ci(t['flags'][f]['within']),b)
 for tag,f,b in [('all','ST_only',(35,3.8,[-6.5,14.])),('all','accepted_same_Z0',(41,0.5,[-7.2,8.2])),('nondisc','no_correct_result',(35,-14.1,[-23.5,-4.7]))]:
  v=d['deltas'][tag][f]['diffH'];test((v['n'],round(v['mean'],1),ci(v)),b)
 test(short(-d['deltas'][tag]['no_correct_result']['diffH']['mean'] for tag in ['old','new']),(26.,16.))
 checks=q['contrasts'];sw=q['swings']
 for j,total,bins,changes,continuity,halves in [
  (old,(123,17,5,6.41),[(21,-16,48,-32),(38,88,-60,-28),(31,64,-38,-26),(30,-13,13,0)],[(5,48),(3,-11),(16,24),(13,23),(1,4)],(26,83,47,45),(12.2,16.8,65.,29.,3.33)),
  (new,(13,6,7,0.68),[(17,0,38,-38),(25,-30,15,15),(42,42,-33,-9),(36,1,-1,0)],[(5,13),(6,-32),(6,-1),(7,-10),(1,0)],(10,-14,-11,-14),(-6.,-9.,68.4,28.1,3.71))]:
  v=checks[j+'TRC'];y=v['all']
  test((y['H'],y['pass_changes']['01'],y['pass_changes']['10'],round(y['pct']['mean'],2)),total)
  test([vals(v['bins'][str(i)],'n','H','W','M') for i in range(4)],bins)
  test([vals(d['Z_change'][j+'mid'][k],'n','H') for k in ('NY','YN','YY','NN','unknown')],changes)
  e=m['paired'][j+'TRCmid']['same']['E']
  test((e['n'],e['H'],*[sum(d['Z_change'][j+b][l]['H'] for l in ('YY','NN')) for b in ['mid','mid_independent']]),continuity)
  split=s['contrasts'][j+'TRC'];u=split['mid']['ordered'];v=split['all']['paired']
  test((*short([u['half1_pp'],u['half2_pp'],100*v['any_tie'],100*v['strict_same']]),round(v['gain_over_fixed_random_tie'],2)),halves)
 test([round(sw[sub][b]['swing'],2) for sub,b in [('all','raw'),('mid','raw'),('mid','exact'),('mid_independent','raw'),('mid_independent','exact')]],[5.73,21.97,22.19,17.18,11.03])
 test([[round(x,2) for x in sw[sub]['raw']['ci95']] for sub in ('all','mid')],[[-0.85,12.31],[4.24,39.7]])
 test([round(sw['all']['binned'][j]['est'],2) for j in (old,new)],[6.23,-0.02])
 test(round(sw['mid']['raw']['swing']*63/240/sw['all']['binned']['swing']*100,1),92.4)
 test([sw[x]['exact'][j]['n'] for x in ('mid','mid_independent') for j in (old,new)],[34,25,27,17])
 test([sw['mid']['history'][j][a]['H'] for j in (old,new) for a in 'NC'],[1,89,14,-16])
 test([sw['upper']['history'][old][a]['H'] for a in 'NC'],[-61,3])
 test([sum(o['slots'] for o in read('sealed/guide_slots.json')[j+'C'].values()) for j in (old,new)],[208,246])
 test([vals(ch['guides'][j+'C'+b]['3']['vs_N'],'n','H') for j in (old,new) for b in ('all','mid')],[(46,84),(15,46),(58,28),(12,-8)])
 v=ch['guides']['115721Call']['any_custom_vs_R']
 test((v['n'],v['H'],round(v['pct']['mean'],2),*[round(x,2) for x in v['pct']['ci95']]),(62,7,0.71,-4.37,5.78))
 test(vals(checks['115721TRSvsC']['all'],'n','H','pos_top3'),(60,28,27))
 test((checks['115721TRS']['all']['H'],sum(checks['115721TRS']['bins'][b]['H'] for b in '01')),(32,2))
 assert ch['halves']['115424TRCmid']['both_positive']>.9999
 test(round(100*ch['halves']['115721TRCmid']['both_negative'],2),99.88)
 test(round(100*ch['halves']['115721TRCall']['both_positive'],1),57.7)
 key={v['token']:un(k) for k,v in p.items() if 'alias' not in v}
 key.update({k:un(v['key']) for k,v in read('discovery_join.json').items()})
 for i,xx,expected in [(42,'D031 D001',(0,0,0,0)),(153,'V020 V166',(0,16,16,0)),(344,'X418 X258',(15,1,4,0)),(242,'V152 V135',(2,0,16,0)),(123,'V126 V193',(0,0,15,0)),(333,'V091 V089',(15,1,1,15)),(416,'D005 D042',(15,0,9,6)),(456,'D014 D053',(14,1,3,10))]:
  ks=[key[x] for x in xx.split()]
  assert all(k[-1]==i for k in ks)
  test(tuple(f(k) for k in ks for f in [H,M]),expected)
 test([gold[i] for i in (42,153,344,242,123,333,416)],[110,4,28,-7,19,8,110])
 test([vals(checks[new+'TR'+a]['all'],'M','W') for a in 'BURC'],[(-22,15),(-52,25),(-31,25),(-32,19)])
 test([vals(ch['historical'][t+'all']['deltas'],'H','M','W') for t in ['TR','E']],[(329,-443,114),(223,-113,-110)])
 for arm,b in zip('NB',[(157,31491,439,63,74,17),(194,41632,411,95,70,19)]):
  kk=colkeys(new,'E',arm)
  test((sum(len(view(k)[1::2]) for k in kk),sum(sum(data[k]['student_tokens']) for k in kk),*[sum(map(f,kk)) for f in (H,M,W)],sum(p[link(k)]['X']=='1' for k in kk)),b)
 test([vals(m['paired']['115721EBall']['codes']['X'][b],'n','H') for b in ['01','00','11','10']],[(9,-8),(10,-24),(10,9),(7,-5)])
 z=q['MTB']['errors']
 test([z['handling'][a]['counts']['false_approval_or_resurrects_bad_premise'] for a in 'NBU'],[7,8,7])
 test(vals(z['all_three_miss'],'count','denominator'),(8,22))
 print('Article control totals validated')
 # Validate independent source projections of the whole-panel semantic section.
 from section5 import render
 from crosscheck import run
 test(render(),Path('section5_table.md').read_text())
 test(run(),read('crosscheck.json'))
 for k,v in r['cells'].items():
  if k not in ('all','TR','E','nonDISC'):continue
  items=[(un(kk),o) for kk,o in p.items() if k=='all' or un(kk)[1]==k or (k=='nonDISC' and not o['discovery'])]
  test(len(items),v['n'])
  for f,d0 in v['flags'].items():
   for tag in ['overall','passed','fail']:
    ok=[o['flags'][f] for key,o in items if o['flags'][f]!=None and (tag=='overall' or (o['H']!=None and (o['H']>=9)==(tag=='passed')))]
    test((sum(ok),len(ok)),vals(d0[tag],'yes','n'))
 for j,t,aa in [(fast,'TR','NFG'),(old,'TR','NPC'),(new,'TR','NBURC'),(new,'E','NBR')]:
  ff=q['persistence'][j+t]['all']['persist_idx']
  v=r['persistent'][j+t]
  test(sum(v['source'].values()),len(ff))
  test(sum(any(p[link((j,t,a,i))]['Z'] in 'ST' for a in aa) for i in ff),v['source'].get('any_correct',0))
 test(len(m['prevalence']['TRNC']['codes']['E']),5)
 test(len(read('sealed/validation_key.json')),210)
 test(len(read('judgments.json')),952)
 test(len(read('sealed/finish_key.json')),1240)
 test(len(read('sealed/aliases.json')),198)
 test(len(read('discovery_join.json')),60)
 test(len(d['identical_input']),3)
 for v in d['identical_input'].values():test(v['equal_draws'],v['n'])
 for f in ('discovery','validation','extra','replication','finish'):
  key=read('sealed/'+f+'_key.json')
  if f=='discovery':test(len(set(group[un(k)[-1]] for k,_ in key.values())),30)
  elif f=='validation':
   for i in range(6):
    ids0=[un(v['key'])[-1] for v in key.values() if i in (v['primary'],v.get('replicate'))]
    assert len(ids0)==len(set(ids0))
 print('Census, joins and supplementary counts validated')
 # Evidence added after the census.
 test(vals(r['cells']['all']['codes']['Z']['0'],'scored','misses'),(602,7255))
 test(round(7255/12585*100,1),57.6)
 test(round(602/2152*100,1),28.0)
 for scope,b in [('all',(90,-17.7,[-23.3,-12.2])),('unique_nonDISC',(76,-14.9,[-20.4,-9.3]))]:
  v=r['cells'][scope]['flags']['no_correct_result']['within']
  test((v['clusters'],round(v['delta_pp'],1),ci(v)),b)
 test((r['persistent']['115721TR']['source']['any_correct'],r['persistent']['115721TR']['any_sound']),(15,6))
 c=read('crosscheck.json')[hist]['all']['error_both']
 test([c['arms'][t]['R']['1'] for t in ('TR','E')],[5,41])
 test(c['arms']['E']['sameH']-c['arms']['TR']['sameH'],102)
 test(vals(c['delta_E_TR'],'n','H','W','M'),(76,47,-137,90))
 test(c['delta_E_TR']['n']*16,1216)
 test((round(c['delta_E_TR']['pct']['mean'],1),ci(c['delta_E_TR']['pct'])),(3.9,[-2.3,10.0]))
 test((m['prevalence']['history.TR.N']['n'],m['prevalence']['history.E.N']['n']),(129,80))
 test(r['discrepancy']['groups'],4)
 test(set(r['discrepancy']['same'].values()),{4})
 test([r['cells']['all']['flags'][f]['overall']['yes'] for f in ['student_error','accepted_given_error','never_repaired_given_error','teacher_error','no_correct_result','sound','gap','extra']],[1012,696,795,783,630,1417,286,233])
 print('Readout and cross-tutor contrasts validated')
