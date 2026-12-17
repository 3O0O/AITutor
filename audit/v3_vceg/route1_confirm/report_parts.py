"""Generate the preregistered tables and their legend only after final analysis."""
from pathlib import Path
import json,hashlib
W=Path(__file__).resolve().parent
def get(f):
 return json.loads((W/f).read_bytes())
def sha(f):
 return hashlib.sha256((W/f).read_bytes()).hexdigest()
def cross(t,k,names):
 m=t[k]['matrix']
 assert sum(sum(r.values())for r in m.values())==t[k]['n']
 return '\n'.join(['|读者一 ∖ 读者二|'+'|'.join(names)+'|','|:---|'+'---:|'*len(names)]+['|'+x+'|'+'|'.join(str(m[x][y])for y in names)+'|'for x in names])
def appendix():
 assert (W/'protocol/ready.sha256').is_file()
 x=get('results/decision.json')
 z=get('results/tables.json')
 o=get('results/review.json')
 v=o['raters']; j=o['judge']
 b=get('logs/ledger.json');cost=b['by_stage']
 h=get('protocol/receipt.json');a=get('protocol/release_beta.json')
 assert sha('protocol/predictions.sha256')==a['receipt']
 return f"""## 2　协议与目标量

四个数学域各 48 族，每族只测一次全新 β。冷答来自 Qwen2.5-3B-Instruct。A 为 TutorRL-7B，B 为 Eduardo-4b，C 为预先写好的完整示范，R 为纯自查。无论冷答对错、导师输出质量如何，192 族全部纳入。每臂每族两堂独立采样课堂，学生每堂续写两次，共 1,536 堂。终测仅保留源题与学生自己的历史，屏蔽导师原文。

**选择对象是同题的一对候选。** 每族等权平均 AB、AC、BC，随后等权平均题族。A＞C＞B 因此在 AB 和 AC 选 A、在 BC 选 C。C＞B＞A 在 AB 选 B、在其他两对选 C。三对平均不能解读成三选一冠军。另看 AB，可排除专家示范与两名生成式导师类别不同的影响。

J4 使用 Qwen3-32B 和 SymPy，独解后复核，双序都投给同一实际候选才确定选择。弃权或冲突按各半期望计，三类位置一律保留。片内错配将每个原片 8 族的整组政策向量均匀重排，含原位置。以片内选择频率计期望，重抽时固定原片频率。相对错配才检验超越这种偏好频率的增量。

配对比较共享已观测的各臂终测结果。主要迁移量取长课堂预定 8 抽加另一课堂 8 抽，统一收尾 800。每族只有一个 β 版本。抽样覆盖新课堂和终测随机性，未覆盖同族换另一道迁移题、换学生模型及长期真人学习。

**推断单位是题族。** 每域内重抽 48 族、另按原定 149 个宽关联分量整体重抽并按域等权。两套各 50,000 次，种子 20261217、20261218，保留同族全部策略、位置和标签。两套区间取较低下限与较高上限。三个主终点用双侧 Bonferroni 98.3333% 分位区间的保守包络判定。辅助对照为逐项 95% 包络。分量空域重抽次数为 {x['bootstrap']['rejected_components']}。区间刻画本研究抽样变动，不能覆盖系统性标注偏差或学生模型更换。

Go 需要收尾迁移相对固定顺序的点估计至少 +3 点，且对固定顺序、对 R 的同时下界均大于零。Narrow 需要数学净增同时下界大于零，且前一迁移增量同时上界低于 +3 点。其余判 Stop。仅下界也高于 +3 点才主张收益有超过该值的保障。

## 3　完整对照

{z['aux']}

数值均为 J4 减对照的百分点。仅 AB 列的分母为 192 对。数学列只在同一对两方分别获双 S、双 E 时记差，其余差为零，保留原分母。R 和 X 没有导师对，故不定义数学选择率。

{z['means']}

### 原始位置与格式

{z['HMW']}

各格为 H 命中 / M 无有效末框 / W 其余未命中，W 含有框但不可解析的作答。A、B、C、R 各有 4,608 个原始位置，其中 1×16 和 2×8 各用 3,072 且有重叠。X 与 S 是无课独立抽样，各 3,072 与 1,536，在三行重复展示。每一终测口径共 23,040 个唯一位置。自然 800、自然 1,600 与收尾 800 共享生成路径，不能加总为三次独立试验。

## 4　选择链路与盲核

### 可判断的数学对

{z['math']}

“有效选择”仅计双序稳定的明确正误对。“严格选对”要求双序稳定且选中双 S。表内百分比仅以明确正误对为分母，并按原规则将失选计 1/2。它们与全分母的数学净增回答不同问题。

{z['order']}

“都选前/后”指互换顺序后仍按位置选择，导致实际人选相反。“单缺/双缺”是缺一票或两票的对数。共 {j['solves']} 次独解，工具覆盖 {j['tools']} 次，独解封顶 {j['solve_capped']} 次，对应 {j['solve_missing']} 个弃权位置。另有主动弃权 {j['abstain']} 票，短复核草稿封顶 {j['draft_capped']} 次，草稿封顶按约保留最终票。工具核算覆盖不保证表达式抽取无误。

### 双盲与可判定性

{z['ratings']}

两套隔离上下文的大模型盲核属于同一模型家族。每套独立打乱题序、候选顺序和匿名标识。读者只见题、冷答与三回复，仍可能猜出示范文风。κ 衡量评分一致性，不能替代外部金标。分歧保留，未补评选边。

数学标签 S 为实质且正确，E 为数学错误，N 为无可核实主张，U 为难判。每条回复独立编码。

{cross(v,'math','SNEU')}

学生状态 E 指仍存在明确错误，C 指已基本解决，I 指未完成但未定位错误，U 指难判。

{cross(v,'student','ECIU')}

首错处理只纳入两读者都判学生为 E 的回复。D 定点纠正，W 正确替代，M 略过，F 沿错，U 难判。该表的 W 和 M 与终测记号含义不同。

{cross(v,'repair','DWMFU')}

## 5　顺序、算力与验证

- 合约冻结于 2026-12-17 09:46:29（上海），开跑前 reg.sha256 的 SHA-256 为 `{sha('reg.sha256')}`。
- 全部 {h['votes']:,} 票、{h['pairs']} 个双序比较和两套各 {h['labels'][0]} 条盲核于 {h['stamp']} 签收。预测清单 SHA-256 为 `{a['receipt']}`。
- [投票前分批说明](route1_confirm/protocol/batch_note.md)记录了预注册文字与执行粒度的区别。J4 每个作业在 8 个完整原片内混排 384 票，推理时按题面排序、每 48 票组成微批，并非每个原片各自组成微批。沿用已锁的 Wave 3 推理代码，每条提示仍只含同一题的信息，片内错配仍按 8 题原片计算。
- 此后于 {a['stamp']} 释放 β 题面。阶段二只给学生历史与对应变式，不给票、答案或导师原文。终测和账本齐全后才按 ID 投影 β 数值键。混合数值键文件仅作整体校验并提取 β 字段，未打开 α 变式题文、未解析其数值标签。复算只需已归档的 β 投影。EduardoRL 测试集含保留 7 题、旧 99 族及 000 容器均未使用。
- SHA 用于本地变动检测，没有第三方时间戳或独立保管方。原先开发段的冠军翻转判据保持原判，本次只检验冻结选择策略的样本外增量。

{z['jobs']}

H100 单卡按主作业 ElapsedRaw 计费，batch 不重复累计。教学 {cost['t']:,} 秒，裁判 {cost['j']:,} 秒，终测 {cost['e']:,} 秒，共 **{b['seconds']:,} 卡秒 = {b['spent_h100h']:.6f} H100-h**。峰值并发 {b['peak']}，首单启动至末单结束历时 {b['elapsed_calendar_s']:,} 秒，含中间排队和盲核。上轮结余 {b['prior_h100h']:.6f}，本次限额 3.000000。自 6.7214 起点累计 {b['stage_s']:,} 卡秒，余 **{b['remaining_h100h']:.6f} H100-h**。

[合约](route1_confirm/CONFIRM_PREREG.md) · [预测链](route1_confirm/protocol/predictions.sha256) · [逐项区间](route1_confirm/results/decision.json) · [位置计数](route1_confirm/results/HMW.json) · [图 5 PDF](route1_confirm/figures/fig5_confirm_192.pdf) · [图 5 PNG](route1_confirm/figures/fig5_confirm_192.png) · [离线复算](route1_confirm/reproduce.sh)

在 route1_confirm 运行 `bash reproduce.sh`。离线从保存输出核验 SHA、主与 batch 双回执、标注映射、23,040 个位置、配对重抽和有理数独立复核，再逐字节比对主表、图及版式检查。"""

