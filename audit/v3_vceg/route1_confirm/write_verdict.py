"""Assemble the PI report from the frozen release, without another unblinding."""
from report_parts import W,get,sha,appendix
import sys
def txt():
 d=get('results/decision.json'); t=get('results/tables.json')
 a=d['groups']['all']; ab=d['groups']['AB']; q=get('results/review.json')
 g=get('checks_release.json')['descriptive']
 ledger=get('logs/ledger.json')
 assert d['decision']['verdict']=='Narrow'
 assert q['raters']['math']['agree']==568 and q['pairs']['all']['SE']['correct']==68 and a['math']['eligible']==154
 assert ledger['seconds']==7192 and int(g['CBA'])==151 and int(g['ACB'])==29 and g['J4']==97
 def pp(y):return f'{100*y:+.3f}'.replace('-','−')
 def diff(ep,k,group=a,bon=False):
  z=group[ep]['contrasts'][k];ci=z['bonf3' if bon else 'ci95']['envelope']
  return f"{pp(z['estimate'])} [{pp(ci[0])}, {pp(ci[1])}]"
 cmp=a['closed']['contrasts']['ACB']; math=a['math']['contrasts']['ACB']
 r=f"""# 192 族一次性确认判决书｜数学选择改善，学生独立迁移未达实用门槛

2026-12-17 · Route 1 · 预注册样本外确认 · **Narrow，缩窄主张，现在动笔。**

**给 PI 的决定**　把论文写成一篇教学评测与决策验证研究。冻结的强裁判 J4 相对开发阶段固定选择顺序 A＞C＞B，数学选择净增 **{pp(math['estimate'])} 个百分点**，学生在未见 β 上的迁移只增 **{pp(cmp['estimate'])} 点**。主差的同时上界为 **{pp(cmp['bonf3']['envelope'][1])} 点**，已低于预设的 +3 点。相对等机会自查也没有可靠优势。保留这项负结果，停止在本确认集上换裁判、调提示或重新选冠军。

## 1　为什么合约判 Narrow

{t['primary']}

所有数字为百分点，正值利于 J4。三项主量按各自 98.3333% 双侧区间做 Bonferroni 校正，目标是三者同时覆盖 95%。判据只看最后一列及未舍入点估计。数学下界 **{pp(math['bonf3']['envelope'][0])} > 0**，且相对固定顺序的迁移上界 **{pp(cmp['bonf3']['envelope'][1])} < +3**，两项同时满足 Narrow。迁移点估计不到 +3，对固定顺序和对自查的下界都低于零，Go 不成立。区间允许小幅获益或损害，不能宣称精确零效应或等效。

### 三个最有判别力的对照

**1. 换一个固定顺序，数学结论会改变。** 在 576 对中，只有 154 对来自一条双评正确与一条双评错误的组合，覆盖 79 个题族。J4 在其中稳定选对 68、选错 28，另 58 对按各半计，合计 97 个期望正确选择。A＞C＞B 选对 29 个，固定数学参照 C＞B＞A 选对 151 个。主终点的数学净增是 (97 − 29) / 576，不能报成全体 576 对上的准确率提升。相对 C＞B＞A，J4 的数学净差为 **{diff('math','CBA')}**，迁移净差为 **{diff('closed','CBA')}**。能改善一个固定基线的数学选择，不足以证明逐题选择能力。

**2. 拿掉逐题匹配，大部分数学收益仍在。** 片内错配保留 J4 对各类导师的偏好频率，允许八分之一概率落回本题。其期望正确数为 {g['within_shard']:.4f}，相对 A＞C＞B 仍保留 **{g['retained_math_gain_fraction']:.2%}** 的数学点估计增量。J4 超过错配的部分仅为数学 **{diff('math','permuted')}**、迁移 **{diff('closed','permuted')}**。这个保留比例是描述性算术，不能解读为因果解释比例。全样本未证明 J4 具有超越固定偏好的逐题优势。

只看两名生成式导师 AB，方向也有重要例外。J4 相对片内错配的数学净增 **{diff('math','permuted',ab)}**，辅助区间排除零。不过 53 个明确正误对里有 50 个是 B 正确。J4 对固定 B 的数学净差为 **{diff('math','CBA',ab)}**，对固定 A 的迁移净差为 **{diff('closed','ACB',ab)}**。该局部信号不满足预定的逐题优势要求。以上辅助区间均为逐项 95%，不替代主检验。

**3. 自查对照改变了“教会”的解释。** 在自然 1,600 这一辅助口径，J4 比完全无课 X 高 **{diff('n1600','X')}**，换成同样有两次作答机会的纯自查 R，差值变为 **{diff('n1600','R')}**。同批题上 R 比 X 的点估计高 {pp(g['n1600_R_minus_X'])} 点。相对无课的正差不能全记为导师的贡献，R 与 X 也同时改变了历史和作答机会。收尾 800 和自然 800 的结果见下表，不把自然 1,600 升为主终点。

**一次描述性分母核查。** 数学指标只有明确正误对能贡献差值，迁移指标覆盖所有对。解盲后按原本的正误资格分组，J4 相对 A＞C＞B 在 154 个明确正误对的收尾迁移点差为 {pp(g['eligible_transfer_delta'])} 点，在其余 422 对为 {pp(g['remaining_transfer_delta'])} 点。这里只核对算术，不新增显著性检验，也不据此断言纠正错误对学习无用。

[图 5 矢量原版](route1_confirm/figures/fig5_confirm_192.pdf) · [300 DPI PNG](route1_confirm/figures/fig5_confirm_192.png) · [印刷版 PDF](route1_confirm/print_view/figures/fig5_confirm_192.pdf) · [图注及替代文本](route1_confirm/print_view/figures/qa/fig5_confirm_192/caption.md)

"""
 body=appendix()
 body=body.replace("每族只测一次全新 β","每族仅使用一个全新 β 变式").replace("主要迁移量取长课堂预定 8 抽加另一课堂 8 抽","主要迁移量取预定 16 抽那堂课中的固定 8 抽，加另一堂课的 8 抽").replace("抽样覆盖新课堂和终测随机性","重抽固定每个题族已实现的整组课堂与终测，不单独估计同题内的方差分量")
 body=body.replace("“有效选择”仅计", "全部 1,152 个投票位置有记录。576 对中 313 对双序稳定，169 对在换序后改变实际人选，94 对至少一次弃权。后两类共 263 对，均按各半期望计。\n\n“有效选择”仅计")
 body=body.replace("每条回复独立编码。", "每条回复独立编码。8 条非一致标签都未强制仲裁。C 全部为双 S，两评无类别变异，κ 未定义。")
 body=body.replace("## 5　顺序、算力与验证","""双评明确首错的 84 族中，A、B、C 同获定点纠正 D 的各有 25、48、42 条，同获沿错 F 的各有 36、14、0 条。另有 96 族冷答已正确，12 族未完成。主结论适用于全体入组题族，不能换成只对初始错误学生的断言。

## 5　顺序、算力与验证""")
 body=body.replace("上轮结余", "本轮还低于 10,800 秒硬上限 3,608 秒，无失败或重跑。上轮结余")
 return r+body+f"""

本地监听最后一次状态时间为 18:32:19，最后一个文件签收于 18:32:22。表内时刻来自集群，主作业计费统一按 sacct 计算，不用两台机器的时钟相减。自 6.7214 起点已用 13,182 秒，即 {ledger['stage_s']/3600:.9f} H100-h，精确余额按 6.7214 − 13,182 / 3,600 计为 **{ledger['remaining_h100h']:.9f} H100-h**。

### 复算与图形验收

- 放行清单 [ready.sha256](route1_confirm/protocol/ready.sha256) 的 SHA-256 为 `{sha('protocol/ready.sha256')}`。11 份主作业和 11 份 batch 均经本地归档与最终集群记录交叉校验。首片教学预算预测 8,307 秒，首片终测后更新为 7,811 秒，均通过，实际 7,192 秒。
- [独立算术核查](route1_confirm/check_release.py)以逐对有理数和按域求和的另一套实现复核三项点估计及 24 个分层、分量区间端点，与冻结分析绝对差小于 10⁻¹²。两套算法复用同一批数据和固定抽样序列，未增加新的独立实验。描述性拆分见 [checks_release.json](route1_confirm/checks_release.json)。
- 图 5 从 PDF 读回 17 个点及其区间两端、+3 线、156 个文本元素和条件分数，逐一与源表核对。单页 6.75 × 8.33 英寸，嵌入两套 TrueType 字体，最小 9 bp，零栅格图层。PNG 为 2,025 × 2,500，300 DPI。原色、灰度、红色觉和绿色觉模拟下均未发现文字遮挡或裁切。原版 b 前三条短区间易被圆点遮住，建议正文用[印刷版](route1_confirm/print_view/figures/fig5_confirm_192.pdf)。只缩小 b 中迁移圆点、延长端帽，补全图注，所有标签、点和端点坐标表逐字节相同。
- 完整离线复算命令为 `bash reproduce.sh`。附加核查用同一 Python 环境运行 `python -B check_release.py`、`python -B print_copy.py` 和 `python -B final_hash.py --verify`。封存清单见 [SHA256SUMS](route1_confirm/SHA256SUMS)。离线重算不需要 SSH、GPU 或任何未释放变式。

## 6　论文裁决

**以缩窄后的问题写 Methods、Results 和 Discussion，预注册数据已经齐全。若“100%”指整篇可直接投稿，答案是否。** 这份上界补足了[晨报第 5 节](MORNING_CCFA_PROGRESS_REPORT.md)提出的样本外决策检验。建议标题为 *Can a Math Judge Select a Better Tutor? Measuring Transfer Beyond Student Self-Review*。

|证据|可写进论文的主张|应撤回的外推|
|:---|:---|:---|
|公式、筛题与课堂抽样审计|分开报告指标偏移和不确定性，说明为何按题族推断|评分偏移必然翻转导师排名|
|受控裁判压力测试及 64 族发现|阐明接口、交付覆盖与自查对照的重要性，分开标明探索与确认|把 64 族并进 192 族增大确认样本，或重开旧冠军判据|
|本次 192 族独立确认|在本模拟协议下，J4 对开发固定策略的数学获益未兑现为至少 +3 点的独立迁移优势|所有教师、强裁判或数学正确性对学习都无效|

**最小贡献是让选师主张接受三个检查。** 同时报数学判别覆盖、相对固定偏好与错配的选择增量、以及相对同机会自查的独立迁移。三者对应不同问题。一次性方案比较把正确性、长度、教学风格和模型身份捆在一起，无法识别单独提高一句话正确性所造成的学习效应。

**投入决定**　不为当前主张增加 GPU 实验，不用这 192 族再选方法。动笔时保留显著及不显著的辅助比较，优先核对相关工作、数据与模型授权、盲评披露和匿名复现包。图 5 已完成单图技术与隔离读图检查，须待论文排版后做整页人工签收。若要把结论扩展到真人、长期教学、跨模拟器或三基准普适规律，需要真正独立的外部证据。现有同家族双盲一致率不能承担这类外推。
"""
if __name__=='__main__':
 p=W.parent/'ROUTE1_CONFIRM_192_VERDICT.md'
 if '--save' in sys.argv:
  with p.open('x') as f:f.write(txt())
 else:assert p.read_text()==txt()
 print('Report and table text matched',sha(p))

