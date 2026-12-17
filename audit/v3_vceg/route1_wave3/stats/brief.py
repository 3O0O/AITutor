"""Rebuild all numerical inserts in the morning report from archived outputs."""
from common import *
def f(x):return f'{100*x:+.2f}'.replace('-','−')
def ci_str(a):return '['+', '.join(f(x) for x in a)+']'
def render(p):
 a2=get(p/'a2.json');b=get(p/'bridge.json');c=get(p/'B_qc.json');d=get(p/'negative.json')
 m=get(V/'results/matrix.json')['systems'];cost=get(p/'ledger.json')
 old=get(V/'stats/scored/discovery.json')
 z={}
 def table(key,headers,values):
  head=headers.split('|');v=['|'+headers+'|','|:---|'+'---:|'*(len(head)-1)]
  for row in values:
   assert len(row)==len(head),(row,head)
   v.append('|'+'|'.join(map(str,row))+'|')
  z[key]='\n'.join(v)
 paths=['n800/1x16','closed/2x8','n1600/2x8']
 def hmw(path,a):
  r=old['HMW'][path][a]['counts']
  return '/'.join(str(r[t])for t in 'HMW')
 def oldrow(a):
  x=[a]
  for path in paths:
   x+=[hmw(path,a),'—' if a=='X'else '%+.3f'%old['scores'][path+('/G4'if path==paths[0]else'/D')][a]['points']]
  return x
 table('wave2','臂|自然 800 单课|L 分|收尾 800 双课|P 点|自然 1600 双课|相对 R 点',[oldrow(a)for a in 'ABCRX'])
 names=['lrec','native','prm','Llama','J2','J1','J4']
 tags=dict(lrec='LREC 0.5B',native='Native 1.5B',prm='PRM 7B',Llama='Llama 8B',J2='J2 24B',J1='J1 32B',J4='J4 32B + 工具')
 def oldj(s):
  r=m[s]['strict']['overall'];a=[tags[s],r['D'],r['C'],f"{r['C_over_D']:.2%}",f"{r['C_over_N']:.2%}"]
  for mode in ('strict','tolerant'):
   a+=['/'.join(str(m[s][mode][k]['all_four']['hits'])for k in ('endorsement','content'))]
  return a
 table('oldj','系统|严格交付|严格正确|有票正确率|全体正确率|严格四票|容错四票',[oldj(s)for s in names])
 jlist=['J1','J2','J4']
 def newj(s):
  u=a2[s]['main'];r=u['overall'];g=a2[s]['metadata'];j=g['runs'][s]
  a=[s,f"{r['D']} ({r['D_over_N']:.2%})",r['C'],r['wrong'],f"{r['C_over_D']:.2%}",f"{r['C_over_N']:.2%}"]
  for key in ('endorsement','content'):a+=[f"{u[key]['four']} ({u[key]['wilson'][0]:.2%})"]
  return a+[u['eight'],'通过'if u['pass']else'未过']
 table('newj','系统|交付|正确|实错|有票正确率|全体正确率|肯否（下界）|内容（下界）|八票|强修复',[newj(s)for s in jlist])
 def trans(s):
  u=a2[s];g=u['metadata'];j=g['runs'][s]
  return [s,g['solve_capped'],j['solve_missing'],j['explicit_abstention'],j['draft_cap'],u['censor_draft']['overall']['C']]+['/'.join(str(u['from_strict'].get(k+'->'+x,0))for x in ['correct','wrong','missing'])for k in ['missing','correct','wrong']]
 table('trans','系统|独解封顶题|连带缺票|明示弃权|草稿封顶|再删封顶后正确|原缺→|原对→|原错→',[trans(s)for s in jlist])
 def direction(s):
  y=a2[s];v=[]
  for t,k in itertools.product(['endorsement','content'],['wrong','right']):
   a=[y[q][t][k]for q in ['strict','main']]
   v+=[' → '.join('%d∶%d'%(r['A_only'],r['B_only'])for r in a)]
  return [s,*v]
 table('directions','系统|肯否·错断言|肯否·对断言|内容·错断言|内容·对断言',[direction(s)for s in jlist])
 ids=names[:2]+['I1','I2','I3']+names[3:]
 def real(s):
  x=b['systems'][s];y=x['decisions']['all'];t=x['targets'];u=t['SE']['all']
  return [tags.get(s,s),y['valid'],x['ranking'].replace('>',' ＞ '),'/'.join(f"{x['scores'][a]*128:g}"for a in 'ABC'),str(u['correct'])+'/'+str(u['eligible']),str(u['correct'])+'/'+str(u['valid']),*[f"{t[k]['all']['correct']}/{t[k]['all']['eligible']}"for k in ['repair','L','P']]]
 table('real','系统|双序有效|导师序|胜分 A/B/C|辨真|有选辨真|首错|对 L|对 P',[real(s)for s in ids])
 def effect(s):
  x=b['systems'][s]['outcomes'];t=x['P'];v=d[s]
  return [tags.get(s,s),str(x['L']['global_correct'])+'/'+str(t['global_correct']),f(x['L']['lift']),f(t['lift'])+' '+ci_str(t['lift_ci']),f(t['policy']),f(x['long']['policy']),f(v['P_over_shuffle_pp']/100)]
 table('effect','系统|全局 L/P|相对随机 L 分|相对随机 P 点 [95%]|相对 R 点|长预算相对 R|匹配净值',[effect(s)for s in ids])
 def qc(s):
  u=c['metadata'][dict(J1='qwen',J4='qwen',J2='mistral',Llama='llama')[s]]
  y=u['runs'][s];x=b['systems'][s]['decisions']['all']
  return [s,u['solve_capped'],y['solve_missing'],y['explicit_abstention'],y['draft_cap'],x['one_missing'],x['both_missing'],x['conflict']]
 table('qc','系统|独解封顶题|连带缺票|明示弃权|草稿封顶|单缺对|双缺对|冲突对',[qc(s)for s in ['Llama',*jlist]])
 table('cost','作业|段|分区|分配|主与 batch|秒',[[u['id'],u['stage'],u['partition'],u['gpu'].replace('NVIDIA H100 80GB HBM3','H100'),'均成功 0:0' if u['included'] else 'TIMEOUT 0:0 / CANCELLED 0:15',u['seconds']]for u in cost['jobs']])
 return z
if __name__=='__main__':
 p=Path(sys.argv[1]);save(p/'tables.json',render(p))
