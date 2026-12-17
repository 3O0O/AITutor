from metrics import *
m=read('semantic.json')
q=read('quant.json')
r=read('census.json')
d=read('deeper.json')
s=read('split.json')
ch=read('checks.json')
scr=read('screens.json')
text=[]
def title(x):text.append('\n## '+x+'\n')
def table(headers,matrix):
 text.append('|'+'|'.join(headers)+'|')
 text.append('|'+'|'.join(['---']*len(headers))+'|')
 for row in matrix:text.append('|'+'|'.join(map(str,row))+'|')
def frac(v):return str(v['yes'])+'/'+str(v['n']) if v['n'] else '—'
def show(u):
 if not u:return '—'
 mu=u.get('mean',u.get('delta_pp'))
 return ('%+.1f'%mu+' ['+(', '.join('%+.1f'%x for x in u['ci95']) if u['ci95'] else '—')+']，'+str(u['clusters'])+' 族')
def pct(f):return '%.1f%%'%(100*f) if f!=None else '—'
nm=dict(student_error='学生有明确错误',accepted='沿用或赞同首错',unrepaired='首错未明确修复',teacher_error='导师另引错误',teacher_first='导师先给正确结果',student_first='学生先给正确结果',extra='已得结果后另起题',sound='解答完整正确',wrong='末态错解',gap='结果对但论证有缺口',no_correct_result='全程无正确结果',bad_math='首错未修或导师另引错',accepted_given_error='出现首错后沿用',never_repaired_given_error='出现首错后未修复')
text.append('# 轨迹全量统计附表\n\nTR 为 TutorRL-7B，E 为 Eduardo-4b。历史与现场源题重叠。不同臂按暴露计数，不当作独立题。表中 n 由实际可判子集决定，含问号的字段单独排除。差值为迁移命中率百分点，方括号为题族聚类正态近似 95% 区间。只有一族时不报区间，极小样本不作推断。')
title('每臂终测与盲审')
def row(k,v):
 f=r['cells'][k]['flags']
 return [k,v['n'],v['scored'],v['H'],v['W'],v['M'],v['pass9'],*[frac(f[a]['overall']) for a in ('no_correct_result','sound','accepted_given_error','teacher_error','extra')],pct(s['single'][k]['discordance'])]
table(['面板','对话','可评','H','W','M','过半','无正确结果','完整正确','首错沿用/有首错','导师新错','另起题','对半过半分歧'],[row(k,v['all']) for k,v in q['cells'].items()])
for tag,name,dd in [('TRNC','两个 120 题面板的 N、C',m['prevalence']),('all','全部对话',r['cells']),('unique','完全相同对话只计一次',r['cells']),('nonDISC','剔除发现题族',r['cells']),('TR','TutorRL 全部',r['cells']),('E','Eduardo-4b 全部',r['cells'])]:
 title(name)
 text.append('同 Cold 还固定了面板、导师和臂。同题固定面板、导师和题号。仅有组内变化的分层贡献差值。未通过指 16 次中命中至多 8 次。\n')
 table(['事件','全体','未通过','通过','同 Cold 差','同题差'],[[nm[f],frac(v['overall']),frac(v['fail']),frac(v['passed']),show(v['adjust']),show(v['within'])] for f,v in dd[tag]['flags'].items()])
title('抽样到全量的核对')
text.append('首批 210 条和扩充 952 条均对剔除发现题族的 2,164 条作估计。全量列为该总体直接盲审值。等题权按全部 487 个索引先等分，再在题内按不同文本等分。条件比例的分母始终仅含对应可判子集。\n')
table(['事件','首批设计加权','扩充设计加权','非发现全量','全部等题权'],[[nm[f],*[pct(obj['flags'][f]['overall']['rate']) for obj in (m['prevalence']['initial_HT'],m['prevalence']['expanded_HT'],r['cells']['nonDISC'],r['balance'])]] for f in nm])
title('各条件同题配对')
text.append('只在左右两臂该事件可判且状态不同的题上，计算有此事件的一臂减无此事件的一臂。跨导师和历史复跑的对比不保证其他条件不变。\n')
table(['配对','全程无正确结果','完整正确','首错被沿用','导师新错'],[[k,*[show(v['flag'][f]['contrast']) for f in ['no_correct_result','sound','accepted','teacher_error']]] for k,v in r['pairs'].items()])
title('按 Cold 分解相对 N 的变化')
def drow(k,b,y):
 return [k,b,y['n'],y['H'],y['M'],y['W'],y['plus'],y['minus'],y['equal'],show(y['pct'])]
table(['对比','Cold','源题','ΔH','ΔM','ΔW','提高','下降','不变','Δ 命中率'],[drow(k,b,v) for k,z in q['contrasts'].items() for b,v in [('全部',z['all']),*[(b,z['bins'][str(i)]) for i,b in enumerate(['0','1–8','9–15','16']) if str(i) in z['bins']]]])
title('终测随机对半的精确条件分布')
text.append('同题各臂使用同序号子集。前后为按原序前后各八次的候选臂减 N。严格同号、反号、至少一半平局为逐题平均。组同向为两半汇总与原效应都同号的概率。首半选优为逐题按首半命中挑臂，平局各半，次半相对其自身期望较好的固定臂的期望优势。此计算使用终测反馈，不是可部署的策略。\n')
def srow(k,b,v):
 u=v['paired'];o=v['ordered'];prob=ch['halves'][k+b]
 return [k,b,u['n'],'%+.2f'%o['half1_pp'],'%+.2f'%o['half2_pp'],pct(u['strict_same']),pct(u['opposite']),pct(u['any_tie']),pct(prob['both_positive']+prob['both_negative']),'%+.2f'%u['gain_over_fixed_random_tie']]
table(['对比','范围','题','前','后','严格同号','反号','含平局','组同向','选优次半'],[srow(k,b,z[b]) for k,z in s['contrasts'].items() for b in ['all','mid']])
title('规则筛查与盲审质检')
table(['筛查','对照','一致阳性','规则独有','盲审独有','一致阴性'],[[u,v,*[r['proxy'][u]['mechanical_semantic'].get(k,0) for k in ['11','10','01','00']]] for u,v in [('positive','沿用首错'),('practice','另起题'),('numAbsent','无正确结果'),('numS','学生先给'),('numT','导师先给')]])
table(['复读字段','一致','总数','κ'],[[f,v['same'],v['n'],'%.3f'%v['kappa'] if v['kappa']!=None else '—'] for f,v in m['agreement'].items() if len(f)==1])
Path('TABLES.md').write_text('\n'.join(text)+'\n')
