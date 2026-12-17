"""Offline rendering of every prespecified comparison, with unrounded fields retained in JSON."""
from accounting import *
def nfmt(x):return ('%+.2f'%x) if x!=0 else '0.00'
def interval(d,field='ci95'):
 lo,hi=d[field];return nfmt(d['pp'])+' ['+nfmt(lo)+', '+nfmt(hi)+']'
def render():
 s=read('statistics.json');ch=read('checks.json')
 txt=['# 校准明细','', '所有百分点差按题族等权。N0 为不看课堂，R 为同机会自主复算，G 为针对性引导，示范臂代码为 W。H/M/W 分别是命中、无可判末框、有框未命中。C 是原题冷答。甲、乙各 4 次，按同一题族配对。统一 800 是主分析，自然 800、1600 用同一路径。所有引导及示范的主命中差均报 6 重校正区间。其余区间为逐项 95%，只作诊断。']
 for name in program:
  z=s[name];b=ch[name]
  txt.extend(['','## '+name+' · '+str(z['n'])+' 族','','| 学生条件 | 主 H/M/W | 主 H% | 主有框错% | 有过错答的族 | 自然 800 H/M/W | 自然 1600 H/M/W | 触发收尾抽数 |','|---|---:|---:|---:|---:|---:|---:|---:|'])
  top=z['modes']['closed'];hi=z['modes']['natural']
  def ov(t):return '/'.join(str(t[i])for i in 'HMW')
  for a in ['C','N0','R','G','W']:
   p,u,v=[z['modes'][m]['outcomes'][a] for m in ('closed','natural800','natural')]
   txt.append('| %s | %s | %.2f | %.2f | %d | %s | %s | %d |'%(a,ov(p),p['H_pct'],p['W_pct'],p['anyW'],ov(u),ov(v),b['caps'][a+'_forced']))
  txt+=['','| 目标臂 减 参照 | 主 H 差 [95%] | 主 H 差 [99.17%] | 主错率下降 [95%] | 自然 800、1600 H 差 | 自然 1600 错率下降 |','|---|---:|---:|---:|---:|---:|']
  for tag in ('G_N0','W_N0','R_N0','G_R','W_R','G_W'):
   p,u,v=[z['modes'][m]['contrast']for m in ('closed','natural800','natural')]
   txt.append('| '+' | '.join([tag.replace('_',' − '),interval(p[tag]),interval(p[tag],'ci99_1667') if tag in ('G_N0','W_N0') else '—',interval(p[tag+'_Wdrop']),nfmt(u[tag]['pp'])+' / '+nfmt(v[tag]['pp']),nfmt(v[tag+'_Wdrop']['pp'])])+' |')
  txt+=['','| N0 → 教学 | 错→中 | 中→错 | 净纠错 | 无框→中 | 中→无框 | 净格式命中 | 总净增 | 对 N0 逐族胜/平/负 |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
  for a in ['R','G','W']:
   tag=a+'_N0';p=top['contrast'][tag];v=top['transitions'][tag];t=v['before_after']
   txt.append('| %s | %d | %d | %+d | %d | %d | %+d | %+d | %d/%d/%d |'%(a,t.get('WH',0),t.get('HW',0),v['net_valid'],t.get('MH',0),t.get('HM',0),v['net_M'],p['net'],p['pos'],p['ties'],p['neg']))
  txt+=['','“净格式命中”只记 M 与 H 互转，不能反推全部变动都由格式引起。','',
   '| 对 N0 的敏感性 | 甲、乙净增抽数 | 删任一族的差值范围 | 去原题同值族 | 严格数值差 | C 自然 1600 有框错子组，教学 / N0 命中，分母 |','|---|---:|---:|---:|---:|---:|']
  for a in ['R','G','W']:
   t=b['treatment_checks'][a];y=t['cold_wrong_natural']
   txt.append('| '+' | '.join([a,' / '.join('%+d'%x for x in t['H_delta_AB']),' 至 '.join(nfmt(x) for x in t['leave_one_pp']),nfmt(t['drop_equal_pp']),nfmt(t['strict_numeric_pp']),'%d / %d，%d'%(y['scores'][a].get('H',0),y['scores']['N0'].get('H',0),y['n'])])+' |')
  txt+=['','冷答子组以原题有框错配对筛选，汇总的是主预算下的独立变式命中。仅 H7 的自然 800 冷答进入课堂。另两项使用历史首错，冷答另测。','',
    '| 口径 | G 胜/平/示范胜 | 最佳固定 | 逐族事后上限增益 | 交叉选臂命中期望 | 交叉减最佳固定 | 交叉减 G [95%] | 交叉减示范 [95%] |','|---|---:|---:|---:|---:|---:|---:|---:|']
  for m in ['closed','natural800','natural']:
   h=z['modes'][m];j=h['selection']
   txt.append('| '+' | '.join([m,'%d/%d/%d'%(j['G_wins'],j['ties'],j['W_wins']),j['best'],nfmt(j['max_pp']),str(j['cross_hits']),nfmt(j['cross_pp']),interval(h['contrast']['cross_minus_G']),interval(h['contrast']['cross_minus_W'])])+' |')
  txt+=['','甲选乙验及反向均按平局两臂各占一半计算，故可出现半次命中。交叉策略对两个固定臂分别取区间，没有在重抽内重新挑最好臂。逐题事后上限只描述这批观测值。']
 return '\n'.join(txt)+'\n'
if __name__=='__main__':
 p=Path('tables.md');text=render()
 if p.exists():assert p.read_text()==text
 else:p.write_text(text)
 print('Verified all summary tables.')
