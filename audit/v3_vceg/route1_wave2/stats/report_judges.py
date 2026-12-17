"""Seven-system table, restricted to the complete result set."""
from pathlib import Path
import json
w=Path(__file__).resolve().parents[1]
q=json.loads((w/'results/matrix.json').read_bytes())
assert q['complete'] and len(q['systems'])==7
names={'lrec':'LREC 0.5B','native':'Native 1.5B','prm':'J3 Math-PRM 7B','Llama':'Llama 3.1 8B','J2':'J2 Mistral 24B','J1':'J1 Qwen3 32B','J4':'J4 Qwen3 32B + SymPy'}
print("""## 同一批题，七套裁判

**7,168 个系统×题目比较位置，独立题族数只有 128。** 其中 5,120 个为本波新增，2,048 个是上一波 J1、J4 原票。每套两任务，每任务 128 族 × 正误两种断言 × 候选正反两种顺序。每族只做一次独解，多票共享，PRM 对完全相同的输入复用前向。受控题源是独立编写的短对话，64 族锚定原正确答，64 族锚定原错误答。它测的是断言辨真，未测真实多轮对话选师。

严格为原末行规则。宽容仅尝试恢复未截断、原为缺票、全文唯一 VOTE 标记且去星号后以大写 A/B 或其加句点结束的生成票。其他不改。W1 已对 J1/J4 探索过此规则，对新增五套才是事前固定。严格接口资格仍只有 J1、J4。**所有新增系统均为诊断，无追授。**

下表每套 N=1,024，D 为合法交付，C 为正确票。逐票 C/N = D/N × C/D。肯否与内容列各为四票全对族数 /128，八票列要求两任务都全对。双任务诊断用各任务双侧 99.375% Wilson 区间，两侧下界均 ≥80% 才达线，任一上界 <80% 为未过，其他未定。保留原区间水平，不声称七系统两口径同时覆盖 95%。

|系统|口径|交付 D|正确 C|D/N|C/D|C/N|错 / 缺|肯否|内容|八票|诊断|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|""")
for arm,name in names.items():
 for r,z in [('strict','严'),('tolerant','宽')]:
  a=q['systems'][arm][r];t=a['overall']
  assert t['N']==1024
  fields=[name,z,t['D'],t['C'],*[f"{t[k]:.2%}" for k in ['D_over_N','C_over_D','C_over_N']],str(t['wrong'])+' / '+str(t['abstained']),a['endorsement']['all_four']['hits'],a['content']['all_four']['hits'],a['all_eight'],{'PASS':'达线','FAIL':'未过','UNCERTAIN':'未定'}[a['benchmark']]]
  print('|'+'|'.join(map(str,fields))+'|')
print("""
**24B 外部家族复现了高条件正确率，未复现 Qwen 的全部模式。** Mistral 原规则丢 126 票，含 80 票被截断规则拦下、41 票票式问题、5 票明确弃权。宽容重读收回 41 票，全部正确，严格排名的总正确数 892 低于 PRM 的 902，宽容时 933 高于 902。宽容后肯否和内容各有 114、113 族全过，下界 79.26%、78.32%，均未达线。J2 的位置缺票没有通过 56 项校正。相同口径下 Llama 的 62 张实错也没有被格式修复消除。

Mistral 的 6 张错票里有清楚的反例。问“从正方形一个指定顶点能画出几条对角线”，学生答 1，模型两次都否定，独立的有效票也会犯数学错误。另两票是把“除以 3，余数在 2 和 4 中选哪个”读成了不限选项，认可学生的 1。不能把全部实错都归给不会算。见 [J2 原始记录](route1_wave2/results/jmistral/outputs/mistral.json)。

三套 24B–32B 配置在严格口径合计缺 346 票，交出的 2,726 票里只有 7 票错。容错回收 135 票，全对，仍有 206 票受截断影响、5 票明确弃权。J1 与 J4 共用骨干和独解。J2 有 7 族独解截断，仅此就波及 56 个比较位置。不能把这些缺票各当成独立的失败事件。也不能据此拟合单纯的参数规模定律，模型家族、目标、输入适配和是否独解均不同。
""")
print((w/'report_interpretation.md').read_text())
print("""
[逐任务原始分母、区间、缺票与完整方向检验](route1_wave2/results/matrix.md) · [配对翻转与缺失上下界](route1_wave2/results/paired.md) · [分组](route1_wave2/results/details.md) · [PRM 逐族首末分](route1_wave2/results/details.json) · [截断和阈值上界](route1_wave2/results/mechanism.json)
""")
