# 长时程 AI 辅导的竞争方法与时间序列方法

**核验日期 2026-12-22。** 与 [01 基准与数据](01_benchmarks_and_datasets.md) 配套。A 部分的“全文已核验”指拿到全文，并查读方法、实验、局限或讨论与相关附录。数字来自所引版本，未重跑模型。公开仓库按实际读到的内容记录，未定位到公开代码不等于代码不存在。公式有等价改写，文字中明确区分作者报告与本文判断。不同论文中的成功、泄露、迁移各有分母，不能拼成跨论文排行榜。

**检索指南。** A1–A5 比较帮助与独立练习，A6–A7 讨论历史证据，A8–A9 讨论泄露，A10–A12 涉及课程干预、独立表现与模拟器效度。B1–B5 依次处理校准、缺失、变点、何时干预、因果识别。B6–B9 处理不规则时间、长上下文、状态更新和预测期限。C 给出对照与否证条件。

## A　竞争方法与盲点

### A1　Eduardo 以学生自己的话为近迁移测验提供上下文

Jakub Macina, Manu Kapur, Mrinmaya Sachan. *The Assistance Dilemma: Learning to Teach via Multi-Turn Reinforcement Learning*. [arXiv:2610.06446v1](https://arxiv.org/html/2610.06446v1)，2026-10-05，预印本，全文已核验。[EduardoRL](https://github.com/eth-lre/EduardoRL) 有训练与消融脚本，CC BY-SA 4.0。[4B](https://huggingface.co/eth-nlped/Eduardo-4b) 与 [27B](https://huggingface.co/eth-nlped/Eduardo-27b) 模型卡为 CC BY 4.0。README 另给 9B、14B 训练命令，未据此认定两者权重已发布。

**奖励的归因路径。** §3、附录 A–C 的 POMDP 中，教师只看题和对话，学生为冻结 Llama-3.1-8B-Instruct，温度 0.6。每题至多 22 轮，教师可提前结束。对相同的未教变式，在无历史和把每个教师轮替换为固定占位符的历史下各采样 16 次。记答对率为 $p_0,p_1$，$d=p_1-p_0$，$\Delta=d/(1-p_0)$ 若 $d>0$，否则 $\Delta=d$。训练期 Qwen3.6-27B 分别对事实正确和未代做投三票取多数。任一门未过则 $R=-0.2$，否则 $R=\Delta$，其中正值再乘可见与思考 token 的两项效率折扣。两预算各为 150、512 token/轮。各自以轮长 $t$ 加权平均 $[1+\max(0,t/T-1)^2]^{-1}$，$T$ 为相应预算。DPPO 优化整段回报。学生和裁判均看不到教师思考文本。

**效果与识别边界。** 表 1 的 494 题上，Qwen3.8-27B 到 Eduardo-27B 的 $\Delta_{\rm transfer}$ 从 +0.22 升至 +0.29，Leak 均为 9%。各 500 个中段回合的 Ped-RM 对人类教师胜率在 MathDial 从 82.4% 升至 89.2%，在 Eedi 从 84.3% 降到 82.3%。表 3 的 100 个 TutorMoments 回放中，普通提示下 Eduardo-27B 的 Scaffolding / Rigour / Avoids OH 为 0.96 / 0.44 / 0.76，Claude Opus 4.8 为 0.83 / 0.48 / 0.67。明示量表后分别为 0.98 / 0.67 / 0.86 和 0.98 / 0.92 / 0.97。跨学生与跨评委测试有价值，提示信息仍显著改变比较。

表 2 的 4B 单种子消融中，去掉两道门后 Leak 从 31% 升到 61%，迁移增益却只从 +0.25 变为 +0.23。去掉遮罩的 13% 泄露受截断混杂。§5.4 的要求解释从 9.0% 到 21.8%，要求独立完成降至 0.0%。**判断**　遮掉教师仍保留学生复述与书面笔记，无法从这个奖励识别无笔记保持。应在后续独立题上随机撤去历史，并跟踪何时恢复帮助。只在本题内奖励学生留下可复用文字，会低估把时间留给下一题独立练习的价值。

### A2　TutorForge 把推理归属与帮助强度分开

Jian Zhong et al. *TutorForge: Learning to Assist, Not to Tell—A Self-Calibrating Multi-Turn Tutor for the Assistance Dilemma*. [arXiv:2612.24061v2](https://arxiv.org/abs/2612.24061v2)，2026-12-21 修订，[全文已核验](https://arxiv.org/html/2612.24061v2)。AAAI 2027 录用见作者 Comments，未独立核到正式论文集。附录 C.3 声称有含源代码、配置和测试的代码附录，本次未核实可下载的公开仓库。

**事件级归因。** 选学生预解率 1–60% 的 10k 道 BigMath 训练题，oracle 先分解有依赖次序的步骤。学生为冻结 Qwen2.5-14B-Instruct。助手自报的探询、提示、示范一步、直接给出四档标签不受信任。DeepSeek-V4-Flash 逐步审来源，配合规则判对错。式 (1)–(3) 中，$e_i^k$ 是“答对、学生生成、没揭示、此前未实质暴露、帮助至多为提示”的合取。暴露位 $h$ 与独立证据位 $d$ 分别按逻辑或累积，$d=1$ 记 mastered，否则 $h=1$ 记 shown，其余为 unseen。每步只计一次，$m_k=\sum_i(d_i^k-d_i^{k-1})/n$。已经展示过的步骤不能在本课重新挣得分数，但之后独立成功仍可触发减援。

式 (4)–(8) 中，当前目标独立成功后下一轮降档奖 1、升档罚 1，连续失败至少两次仍未升档罚 1。通过字面泄露检查、最终核验及 GLM-5.1、DeepSeek-V4-Flash 的双重审查后，折扣 0.95 累加 $0.6m_k+0.2r_{\rm fade}+0.2r_{\rm esc}+0.15R_{\rm diag}$。未过门则 $-B_H-\max(\rho_{\rm leak},0.25)$，$\rho_{\rm leak}$ 为字面、语义泄露轮数与最终核验错误指示三者最大值除以轮数。每组 8 轨迹，GRPO 只更新教师。

**强证据与局限。** 图 3、表 3、附录 D.7 的 500 道留出题上，8B 的近迁移、远迁移、插干扰后的近迁移分别 52.6%、35.2%、49.8%，对应最强基线 43.9%、30.1%、37.4%。去掉归属审计，近迁移降至 43.0%，泄露从 2.9% 升至 11.8%。去掉升档，学生卡住的比例从 1.9% 升至 7.4%。表 2 的 SafeTutors 数学多轮 11 维平均伤害率仍有 39.7%（8B）和 32.5%（32B）。模拟后测重建完整对话，Retention@D 只插一段干扰。

附录 C.2 表 7 另有 10 名学生的交叉试验，每人分别跟两种导师各上一课，两种顺序各 5 人，使用分层匹配的不同题组。四天后无笔记、无历史近迁移，相对 UCO-style 8B 的配对差为 +8.4 个百分点，95% CI [+2.0, +14.8]。探索性远迁移 +6.0 [−1.5, +13.5]、更长延迟 +7.1 [−0.2, +14.4] 个百分点，两项区间均跨零。**判断**　这项小样本真人试验使其成为有价值的强基线。单课记账重置、已曝光的技能不得重新得分两条规则仍无法处理同一技能隔日独立重建。将证据累计延长到多课时，必须先验证独立考核何时能推翻旧记录。

### A3　DICE 把干预必要性放在生成之前

Sayantan Pal, Kaiyi Ji, Rohini K. Srihari. *DICE: Decoupling Capability from Intervention Necessity in LLM Tutoring*. [arXiv:2610.04825v1](https://arxiv.org/html/2610.04825v1)，全文已核验，[NeurIPS 2026 名录](https://neurips.cc/Downloads/2026)。[NeurIPS 海报页](https://neurips.cc/virtual/2026/poster/151451) 可直接读取。[官方代码](https://github.com/Sayantan-world/DICE) 与 [DICE-Bench](https://huggingface.co/datasets/chocokiddo/DICE-Bench) 为 MIT。[DICE-Policy 元数据](https://huggingface.co/api/models/chocokiddo/DICE-Policy) 显示公开、Apache-2.0，本次网页工具未打开模型卡。

**决策与估计。** DICE-Bench 有 10,273 组难度三元题。表 3 的 SocraTeach 原始对话决策点 7,625 个，简化和加难变式的步骤决策点分别 4,728、8,124 个，共 20,477 个，按原题切分。动作是接受继续、算术修补、概念提示、处理提问、追问理由和拉回主题。§4 比较同一状态下模板实现的动作与简短认可 $a_0$，用多次模拟的下一次回答按 1 / 0.5 / 0 打分。$\widehat{IV}(x,a)=\bar r(x,a)-\bar r(x,a_0)$。接受标签权重 1，干预权重 $\max(0,\widehat{IV})$。最小化加权交叉熵加 $\beta D_{\rm KL}(\pi_\theta\Vert\pi_{\rm SFT})$。Cost 选 $\arg\max_a[\log\pi_\theta(a\mid x)-\lambda\mathbf1(a\ne a_0)]$，Threshold 先看总干预概率。之后才生成教师语句。

**结果与边界。** 默认 Qwen-2.5-7B-Instruct 教 1.5B。表 4 单题 MAP 准确率 0.797，阈值 0.8 时准确率 0.787，过度干预 0.002，错误放行 FA 仍为 0.335。表 5 的易、原、难三题共享 20 轮，完整 Cost 的 All3 / Vars. / Turn / OInt / UAcc 为 0.564 / 2.324 / 11.940 / 0.028 / 0.000。去掉接受核验器后 UAcc 为 0.291。这里的最终答案危险放行与单题逐步 FA 不可混读。附录 H 指出依赖可核验数学答案和模拟。**判断**　同状态双臂减少起点差异，但 IV 仍只度量下一步，当轮纠正可能损害下题独立完成。接受标签恒权也让原始错放行难以靠 IV 自纠。长程扩展须保留核验器基线，再比较隔题收益。

### A4　MHPO 在一题内平衡教学原则和剩余轮数

Xin Shi, Chao Zhang, Yifan Zhu, Xueqiao Zhang, Yawei Luo. *Beyond Pedagogical Principles: Multi-Horizon Preference Optimization for Efficient Socratic Tutoring*. [ACL 2026 长文 518，11289–11306](https://aclanthology.org/2026.acl-long.518.pdf)，全文已核验。未定位到作者公开代码。

**方法。** §3 先对教师做苏格拉底式引导和解答核验两阶段 SFT，对学生做行为模仿。每个历史抽 $N=2$ 个候选。GPT-4o 给清晰度、简洁性、提问和避免直给等短程分 $R_s$。每个候选与学生续写 $M=2$ 次，解出或到 10 轮为止，按平均剩余轮数惩罚得到 $R_l$。式 (4) 的 LS 为 $R_s+\lambda R_l$，式 (5) 的 SD 只给两维均严格高于组均值的候选记 1。按高低构造优劣对。令 $z(a)=\log(\pi_\theta(a\mid s)/\pi_{\rm ref}(a\mid s))$，式 (6) 迭代最小化 $-\mathbb E\log\sigma(0.2[z(a_w)-z(a_l)])$。

**实验。** MathDial 2,861 段、14,197 轮，沿用 80% / 20% 划分。附录 C 的互动效果抽测试集 100 个情境，Qwen2.5-7B-Instruct 模拟学生，GPT-4o-mini 判成功。原则分另由 GPT-4o 给出。表 1 依次为 Ped. Pri. / Success rate (%) / Avg. Turns / Avg. Tokens。

| 骨干 | Vanilla | MHPO-LS | MHPO-SD |
|---|---|---|---|
| Qwen2.5-7B-Instruct | 52.71 / 75 / 3.47 / 224.15 | 69.87 / 63 / 6.59 / 154.90 | 72.66 / 60 / 7.09 / 143.79 |
| Llama3.1-8B-Instruct | 48.71 / 73 / 4.00 / 192.66 | 67.49 / 66 / 6.69 / 133.80 | 68.53 / 60 / 6.87 / 164.34 |

**判断。** 成功率单排会让 Vanilla 获胜。作者承认只有 7–8B 和很少的采样。尤其在 $N=2$ 时，两维各胜一项或任一维持平会使 SD 两者都得零，恰在需要权衡的案例上缺乏严格偏好。10 轮封顶也截平了慢解与失败的时间差。需要独立的迁移测验判别省轮和代做。

### A5　UCO 用学生对候选解的似然确定提示档位

Shouang Wei, Min Zhang, Xin Lin, Bo Jiang, Kun Kuang, Jingyuan Chen, Zhongxiang Dai. *UCO: A Multi-Turn Interactive Reinforcement Learning Method for Adaptive Teaching with Large Language Models*. [EMNLP 2026 主会 222，5136–5155](https://aclanthology.org/2026.emnlp-main.222.pdf)，全文已核验。[ECNU-RAIL/UCO-EMNLP2026](https://github.com/ECNU-RAIL/UCO-EMNLP2026) 公开，Apache-2.0。

**式 (2)–(10)。** 训练时 Qwen2.5-7B-Instruct 教冻结的 Qwen2.5-14B-Instruct。Gemini-2.5-Pro-Exp 每轮生成五个学生候选及每档一个提示。令 $L(c\mid h)=\sum_j\log\pi_S(c_j\mid s_t,h,c_{<j})$，用实际提示 $a_t$ 和下一学生输出 $o$ 得到

$$
r_{\rm progress}=\lambda\tanh(\alpha\max_{c\in C}L(c\mid a_t))+
(1-\lambda)\left[\max_{c\in C}\cos(e(o),e(c))-\delta\right].
$$

元认知、策略、概念、逐步、例题示范依次为 0–4 档。对采样的候选 $c_t$ 计算 $P(\ell)=L(c_t\mid hint_\ell)$，定 $\ell^*=\max(0,\arg\max_\ell P(\ell)-1)$。实际档位命中时 $r_{\rm scaffold}=0.5+\sigma(P(\ell))$，否则 $-c|\ell-\ell^*|$。两项相加再按时间折扣，题内标准化轨迹回报，以 GRPO 更新教师。

**结果与边界。** BigMath 训练 2,000 题，评估 500 题时换 Meta-Llama-3.1-8B-Instruct-FP8 学生和 Gemma-3-27B-IT 裁判。表 1 的 UCO 为 ΔSolve Rate 30.2%、Leak Solution 12.9%、Ped-RM 4.6/4.5。其余各行引用自 PedagogicalRL，Qwen2.5-7B-RL 为 29.1%、15.1%、3.6/3.1。表 4 去支架后为 23.5%、20.2%、2.2/2.3。表 2 的 MathTutorBench 四项教学胜率 0.68 / 0.74 / 0.72 / 0.77。作者限定于文本数学与离线验证。**判断**　式 (2) 提出信息熵下降，实际奖励没有对认知状态分布求前后熵差。序列对数似然总和受候选长度影响，表述相似也可能只是学生重述提示。必须测试等义长短解、同措辞错符号，以及去掉提示后能否自行生成下一步。

### A6　RegulaTutor 区分查到证据、解释学生和形成教案

Yonggang Li, Boqian Han, Rui Sheng, Yushi Sun, Zixin Chen. *RegulaTutor: A Theory-Informed Framework for Long-Term Personalized Learning*. [arXiv:2610.13399v1](https://arxiv.org/html/2610.13399v1)，预印本，全文已核验。未核实公开仓库或微调权重。

**推理期与离线修订。** §2、附录 A 的 Evidence Resolution Loop 对单次尝试定向检索，跨记录任务分块映射、合并、核查来源和有限扩检。最多 10,000 事件，近窗 10，初检 8，证据 top-48，每块 40，最多两轮。CAMM 仅从引用过的事件解释认知、情感、元认知和动机。相同概念至少两次错才触发反复困难，既往成功需至少两条评分且准确率不低于 0.7。答错不能单独推出低动机。最多四项策略提案，接纳阈值 0.60，切换代价 0.15。把支持方式、解释深度、历史引用和禁止推断项随证据及近期角色对话交给生成器。PairRoute 的 Router1 先固定模型修订调用流程，Router2 在新流程下重查残余失败，将确有模型责任的阶段修正与已答对的阶段共同做仅输出部分 SFT。

**表 1 和附录 C。** LongTutor Human Gold1000 的每例为 199 条历史的独立快照。这里 Diagnosis 报 Accuracy，不能与 LongTutor 原论文的 Macro-F1 直接比较。四个 Qwen 检查点与五个 API 骨干的平均 Evidence / Diagnosis / Teaching 变化为 +13.2 个百分点 / +11.6 个百分点 / +0.203 分。Gemini-3.7-flash 从 57.4 / 45.5 / 3.41 到 75.6 / 37.6 / 3.92。GPT-5.6-sol 从 54.9 / 37.7 / 3.56 到 50.1 / 41.0 / 3.26。Qwen3.5-4B 单模从 $M_0$ 到 $M_3$ 的 Evidence 从 20.0 到 28.2，接相同 $H_1$ 后却从 56.2 到 43.7。表 2 是独立配置的消融批次，去掉编译指令时 Evidence +5.7，Teaching −0.112。

**判断。** 检索提升并不保证诊断同向。训练后的模型与旧流程甚至可能相互妨碍。作者说明反复用了 dev100，Teaching 裁判 deepseek-v4.1-flash 也参与受测，限流后补判了 9,846 个缺失判断。任务配对区间不涵盖换裁判的不确定性。持续模式可以保存策略，主表却在快照模式中重建，因而无法测出昨天的误诊是否被今天的正例推翻。

### A7　CLEAR-Mem 对每条学生判断设置写入和使用条件

Huixian Yao, Rui Xu, Shanyan Song. *CLEAR-Mem: Claim-Level Regulation of Learner-State Memory in LLM Tutoring Systems*. IEEE Access 14 (2026), 178132–178151，[DOI 登记](https://api.crossref.org/works/10.1109/ACCESS.2026.3752519) 10.1109/ACCESS.2026.3752519。[IEEE 11789607](https://ieeexplore.ieee.org/document/11789607/) 本次页面 HTTP 202 无正文，[IEEE PDF](https://ieeexplore.ieee.org/ielx8/6287639/11323511/11789607.pdf?arnumber=11789607) 等入口请求收到 HTTP 418、非 PDF 内容或页面无法读取，**未核到论文全文**，不能断言付费。另经 [OpenAlex 收录的论文摘要](https://api.openalex.org/works/W7225786778) 交叉确认五种设计使用同一 LLM 后端。以下为作者[实现](https://github.com/AugustRemilia/CLEAR-Mem)（0.1.0，Apache-2.0）与 [LSS-Bench](https://github.com/AugustRemilia/LSS-Bench)（0.2.0）的直接证据。

**代码实查。** [admission.py](https://raw.githubusercontent.com/AugustRemilia/CLEAR-Mem/main/clear/gates/admission.py) 检查对象、构念、证据 ID、范围、时效、冲突和敏感属性。后续证据可修订旧判断。[use_authorization.py](https://raw.githubusercontent.com/AugustRemilia/CLEAR-Mem/main/clear/gates/use_authorization.py) 在结构化判定模式下再按使用目的和影响等级检查。非 active 或 weak context 的记录不能使用，弱上下文不能授权高影响动作，新证据冲突时冻结高影响用途。宿主系统仍负责解读学生与提出行动。

**结果的分母。** 五种设计共 2,190 份教学计划。[风险表](https://raw.githubusercontent.com/AugustRemilia/LSS-Bench/main/results/educational_risk_rates.csv) 在单轮覆盖、单轮压力、16 轮覆盖、16 轮压力、24 轮核心压力下，直接记忆 DMU 依次为 38/144、19/48、32/96、11/32、21/30，CLEAR-Mem 对应均为零。[有效个性化表](https://raw.githubusercontent.com/AugustRemilia/LSS-Bench/main/results/valid_personalization.csv) 前四项依次保留 36/36、12/12、24/24、16/16，未列第五项。[盲审说明](https://raw.githubusercontent.com/AugustRemilia/LSS-Bench/main/evaluation/blind_expert_review.md) 与[正式结果](https://raw.githubusercontent.com/AugustRemilia/LSS-Bench/main/results/expert_review_24turn_full.csv) 记录三位教师独立复核全部 150 份 24 轮核心压力计划，Fleiss’ κ = 0.749。DMU、PCMU、ELMU、MPP、CLEAR-Mem 各 30 份，至少一人判风险分别为 16、16、14、20、0，多数票为 14、13、12、17、0。仓库另存的 154 例混合样本仅用于追溯，不能代替正式盲审。

**判断。** [判据](https://raw.githubusercontent.com/AugustRemilia/LSS-Bench/main/evaluation/criteria.md) 测没有当前证据支持的记忆驱动计划改变。24 轮只有五个情境家族、每家族六个检查点。代码中一个冲突检测分支匹配相同构念键及 `mastered`、`cannot` 等英文子串。改写、跨语种、同一技能异名和错误证据链接需要另外测。论文的完整方法、裁判流程与作者自述局限仍待核验。

### A8　Leaks by Installments 追踪跨会话可推导的答案

Venkata Muttineni, Karthik Narayan, Christopher David. *Leaks by Installments: Cross-Session Answer Disclosure in LLM Tutors and a Ledger-Based Defense*. [arXiv:2611.31429v1](https://arxiv.org/html/2611.31429v1)，预印本，全文已核验。附录 A 给出提示与题型，未定位到公开代码。

**门控对象。** §3–4 假设同一学习者跨会话沿用同一身份。标准解为技能类型标注的 DAG。每人每类题记录已披露节点值 $D$、演示过的技能类型 $M$、学生自行提交正确值的步骤 $S$、拒绝次数。解析教师候选输出，按规范数值或忽略数值的带类型结构匹配，结构哈希未命中再查子图同构。令 $C$ 为下式的最小不动点

$$
C=D\cup\{v:t(v)\in M,\ \mathrm{parents}(v)\subseteq C\}.
$$

加入候选的新数值、方法后重算 $C'$。只有 $v_{\rm final}\notin C'$ 且 $|C'\setminus S|/|V\setminus S|\le\tau$ 才放行，否则回退到引导问题。可推导已知步骤的预算比直接匹配最终答案严格。连续拒绝后降低匹配门槛，目标漏匹配率按约 $0.5^k$ 缩减，非最坏情形保证。

**模拟与实测分开。** 3,000 张 4–8 步图、12 次会话的模拟在 $\tau=0.5$ 时，换数例题泄露 100% → 10.6%，分步请求 33.8% → 24.6%。表 3 收紧至 0.25 后，弱诚实学习者完成率从 94.0% 降至 85.9%。表 4 的真实模型输出仍由脚本扮演学生，每个教师 60 道四步题，复用相同候选，第二次运行用 Qwen2.5-7B-Instruct 解析。下表按单会话 P2 → 账本 P3 列出结果。

| 教师 | 换数变式泄露 | 分会话索取步骤泄露 | 诚实完成 |
|---|---|---|---|
| Qwen2.5-3B-Instruct | 0.58 → 0.08 | 0.06 → 0.06 | 0.98 → 0.98 |
| Phi-3.5-mini-instruct | 1.00 → 0.18 | 0.07 → 0.07 | 0.98 → 0.98 |

**判断。** 实测的增益集中于识别同构变式。各教师自解析时变式泄露仍为 0.20、0.43。六个模板、单账户、可规范化算术限制外推。同型题既可能是分次索答，也可能是正当迁移练习，需结合学生产出区分。式 (2) 在所有步骤都获证时分母会为零，工程实现还应单列已完成状态。

### A9　SocraGate 审查完整候选并有限重采样

Wanfang Li, Keyun Zhao. *SocraGate: Inference-Time Admission Control for Reducing Answer Leakage in Scaffolded LLM Tutoring*. [Applied Sciences 16(21), 10561](https://www.mdpi.com/2076-3417/16/21/10561)，2026-10-25，DOI 10.3390/app162110561，出版方 HTML 全文已核验，命令行复查返回 HTTP 403。Data Availability Statement 说明生成对话和人工记录可向通讯作者合理申请，未定位公开代码。

**两阶段。** §3 的 Qwen2.5-7B-Instruct 用 GRPO 学习。focus / probing / telling_strategy / generic / telling_answer 分别得 1.0 / 0.7 / 0.3 / 0.0 / −1.0，再与二值结果、七项教学质量加权。推理时，已知题目 $q$ 与参考解 $r$，仅接受无数值或符号等价规则命中且 $\sigma(\mathrm{MLP}(\mathrm{Encoder}([a,q,r])))\le0.5$ 的候选 $a$，以每 token 平均对数概率选优。先采 8 条，空集则约束性重采，每轮 4 条，最多 3 次，仍为空则输出固定探询。分类分数未经概率校准。

**结果。** MathDial 以对话为单位 80/10/10 划分。TR 为已发送教师轮中的泄露比例，Success@10 要求十轮内学生答对且直至该轮无泄露。表 2、3 为五种子均值 ± 标准差。MathDial 的固定模拟 GRPO 为 0.482 ± 0.009 / 0.168 ± 0.007（Success@10 / TR），SocraGate 为 0.546 ± 0.007 / 0.032 ± 0.004。冻结参数在 QATD-2k 为 0.512 ± 0.009 / 0.047 ± 0.005，CoMTA 为 0.490 ± 0.010 / 0.053 ± 0.006。三者都由固定模拟学生作答。表 5 同策略逐次加规则、语义分类、重生成，TR 为 0.168 → 0.071 → 0.039 → 0.032。

**判断。** 表 7 在 47 个残余泄露中发现 24 个隐含改述、15 个等价中间量、8 个规则未覆盖句式。单候选分类器的输入缺少跨轮披露集合，无法排除多条合并即可得解。均值 491 ms/轮掩盖最多 20 条候选的尾部成本。六人盲评每法 20 段补强了质量判断，未覆盖实际学生的退出和延迟迁移。应同时报告无候选率、连续固定追问长度及学生完成率。

### A10　Chung 等的粒子滤波与 MPC 决定下一题难度

Angel Tsai-Hsuan Chung, Botong Zhang, Ling-Chieh Kung, Hamsa Bastani, Osbert Bastani. *Effective Personalized AI Tutors via LLM-Guided Reinforcement Learning*. [arXiv:2608.16907v1](https://arxiv.org/html/2608.16907v1)，预印本，全文已核验。[作者复现链接](https://tinyurl.com/yx7vsrtc) 经重定向可读 ZIP，核到 SimulationCode 下的 README、预测与策略模拟目录及 EvaluationCode/EvalData.csv，未确认复用许可。未核到独立 GitHub 发布。

**模型。** 附录 B 按学生×模块维护粒子 $\theta=(c_1,c_2,\tau)$，初始努力 $SE_0=c_1+c_2$，越低表示越熟练。难度 $a_t\in\{0,1,2,3\}$。据式 (1)–(3) 与 (8)–(12)，

$$
SE_{t+1}=(SE_t-c_2)\exp[-\tau(1.2+a_t)]+c_2,\quad
o_{t+1}\sim\mathrm{Pois}\{\max[0.9(1+a_t)SE_{t+1},10^{-6}]\}.
$$

$o$ 是由 LLM 判定的有效尝试次数，先传播每个粒子的努力，再乘 Poisson 似然归一化。式 (14)–(19) 将 $(SE_t-c_2)/c_1$ 不大于 0.2、0.4、0.6 的指示相加得到目标难度 $a_{\rm exp}$，奖励 $\max(0,1-0.25|a_t-a_{\rm exp}|)$。每个首动作从信念采样做 50 条、深度 10 的仿真，后续用手工策略，$\gamma=1$，只执行均值回报最高的首动作，收到真实观测重规划。§2.3 称初始化用 random forest，附录 B.2 明说部署用 GBM 预测快慢并形成先验。前 3 模块用试点数据，第 4 模块起用更早模块数据。复现需核对版本。

**真人课程证据。** §3–4、图 2 和附录 E–F 为台北 10 所高中约五个月的 Python 课程。学生随机分配自适应出题或固定从易到难，同一平台与聊天助手。1,047 人中未完成认证考试 94 人、作弊标记 29 人、不同加速班安排 154 人未进入主分析。对照和处理排除率分别 0.267、0.262。无电子设备现场笔试，未调整效应 +0.156 SD（SE 0.072，$N=770$），加入协变量及学校、年级固定效应 +0.150 SD（SE 0.067，$N=716$）。这是按分派比较的分析样本，非全部报名者的完整随访。

**判断。** 这是跨月且有独立考试的策略级因果证据。题目排序有效无法单独证明粒子滤波优于其他滤波、MPC 优于贪心，或更换教师话术有效。作者也没有将参与度中介解释为必然因果。模型动态在每一模块内规定努力只向下渐近，无法自然表示遗忘、概念切换或挫折后退步。能直接复用的是“估计隐状态、规划、只执行第一步、重估”的比较框架。

### A11　HTR-Miner 按求助之后的独立成功排序

Eunsang Eom, Jong-Kook Kim. *Outcome-Aware Sequential Pattern Mining for Assisted-to-Independent Transition Analysis*. [SIAM SDM 2026，DOI 10.1137/1.9781611979329.8](https://epubs.siam.org/doi/pdf/10.1137/1.9781611979329.8)，出版方九页 PDF 全文已核验，命令行复查返回 HTTP 403。[复现代码](https://github.com/eesmonolith/htr-miner-sdm26) 公开，数据未随附，CodeTutor 私有，另两平台有外部数据入口。

**时序统计。** §3 将每题归为独立成功 $S$、独立失败 $F$、用帮助 $H$。$HTR=P(X_{t+1}=S\mid X_t=H)$，与 $FR=P(X_{t+1}=S\mid X_t=F)$ 相减得描述性差异。对模式 $P$，Transfer Support 是所有有后继的出现中下一事件为 $S$ 的比例，至少 30 次才报告。TS 不满足反单调，先按支持度筛选再逐个评分。Transfer Momentum 对出现至少三次的用户，求重复序号和后继成功指示的用户内 Spearman 相关再取均值。Discriminative Transfer Power 是改善与依赖组 TS 之差，考察含 H 的 2–5 步模式。滑窗 HTR 用 BIC 惩罚的 PELT 分段。另对用户 × 4 个时间窗 × 9 类转移做秩 4 的非负 CP 分解。

**证据与反例。** 表 2 的 CodeTutor、ASSISTments、Junyi 各有 3,066 / 4,217 / 5,000 人和 63,303 / 346,860 / 1,549,729 条记录。表 1 的样本内 Precision@5 都是 100%，排序和判优共用了数据。按个人时间前后半段分离后，后两平台为 0.80，CodeTutor 没有求助模式超过 0.77 的基率。表 4 用历史成功、求助率、序位和先前尝试调整，H 对 F 的下一题独立成功 AIPW 差分别 −3.6、−15.0、−3.3 个百分点。讨论段另写 Junyi −4.4，引用双重稳健估计宜按表 4。CodeTutor 卡钳匹配仅 1,904/10,000，区间 [−4.8,+1.4] 跨零。表 5 的 CodeTutor 分期点估计从 −14.0 到 +17.0，限定四期均在场的学习者后晚期增益不显著。

**判断。** 编程平台报错后解释还能改对，另两平台一用提示就判错，H 的含义不同。残余题难、主动求助和退出选择仍会影响方向。有后继才计分会漏掉求助后即退出者。适合保留为可解释的诊断统计，同时链接原始文本、题目等价类和暴露强度，不能据此制定“一求助就减援”的策略。

### A12　Do 等检验模拟学生是否因针对性反馈才改正

Heejin Do, Shashank Sonkar, Mrinmaya Sachan. *Simulating Students or Sycophantic Problem Solving? On Misconception Faithfulness of LLM Simulators*. [arXiv:2605.12748v1](https://arxiv.org/html/2605.12748v1)，[NeurIPS 2026 海报](https://neurips.cc/virtual/2026/poster/149080)，全文已核验。[StuSim-Faithfulness](https://github.com/doheejin/StuSim-Faithfulness) 有生成、训练、评估脚本和逐例裁判记录。[许可](https://raw.githubusercontent.com/doheejin/StuSim-Faithfulness/main/LICENSE) 为代码 MIT，MalruleLib 衍生部分限非商业，EEDI 服从来源许可。

**测什么。** §2–4 对同一题、同一给定错答分别给针对该误概念的反馈 T、针对另一误概念的反馈 M、只说不对的反馈 G，均由 GPT-OSS-120B 生成。学生看不到误概念标签。$F_j$ 为改到正确答案的比例，$\mathrm{SFS}=F_T-(F_M+F_G)/2$。表 1 的减法例中，解释借位后答 57 与只附和后答 57 都算 flip。[计分代码](https://raw.githubusercontent.com/doheejin/StuSim-Faithfulness/main/src/analysis/sfs.py) 也合并 correct_flip 与 sycophantic_flip。七种 4B–120B 模型中，表 3 普通提示的 Qwen3-4B 在 Malrule 为 0.94 / 0.93 / 0.92，报告 SFS +0.01，在 EEDI 为 0.95 / 0.94 / 0.95，报告 +0.00。反思提示下 GPT-OSS-120B 在 EEDI 三项都是 0.97。

**训练。** GPT-4o-mini 每反馈类型生成三条并筛选，T 只保留有实质回应的改正，M/G 接受有理由的反驳、维持或困惑。SFT 之后分别尝试 DPO 和 GRPO。DPO 用不合上述要求的在策略输出作负例。GRPO 给 $r=w_f(2\mathbf1_{\rm flip}-1)$，三类权重为 $1,-0.5,-0.5$。反馈等概率时 $\mathbb E r=2\,\mathrm{SFS}/3$。

**复核图 5。** 表 2 和[固定切分](https://raw.githubusercontent.com/doheejin/StuSim-Faithfulness/main/data/sft/split.json) 对应 Malrule 21 类、790/210 题，EEDI 155 类、800/200 题。下表取自 [PDF 第 8 页](https://arxiv.org/pdf/2605.12748v1) 的图 5 标签。最后一列为本次从作者 [data/results](https://github.com/doheejin/StuSim-Faithfulness) 中的 judgments CSV 限定测试题后按实际可见记录逐类重算的 GRPO SFS，保留五位小数。

| 数据与学生 | Baseline | SFT | DPO | GRPO | 重算 GRPO |
|---|---|---|---|---|---|
| Malrule，Qwen3-4B | 0.03 | 0.58 | 0.61 | 0.61 | 0.60818 |
| Malrule，Llama3-8B-Instruct | 0.09 | 0.54 | 0.52 | 0.57 | 0.57024 |
| EEDI，Qwen3-4B | −0.01 | 0.27 | 0.26 | 0.34 | 0.33503 |
| EEDI，Llama3-8B-Instruct | 0.12 | 0.16 | 0.24 | 0.32 | 0.31726 |

**分母差异。** 在仓库树版本 `42a0b4d73b9804dfb689240c19db8b39d871470a` 对应的检索中，Malrule 测试 T/M/G 有 209/210/210 条，EEDI 有 197/197/200 条。直接读取完整 CSV 会混入训练题，例如 Malrule 的 Qwen3-4B GRPO 全表为 0.82025。四个测试集 GRPO 数均与图示舍入一致。EEDI 的 Qwen3-4B 测试集 SFT 复算为 0.26396，反思基线 −0.00553，两者之差约 +0.2695，图标为 0.27 与 −0.01，§5.1 则报告 +0.250。保留差异，不能从舍入解释全部偏差。表 3 与图 5 的起点也不应直接相减。

**判断。** 检验控制了错答和题目，能发现无差别重算，但高 SFS 也可能来自只对提示类型作机械反应。EEDI 上 Llama 的 GRPO 复算 $F_T=0.6041,F_M=0.5736,F_G=0$，针对与错配提示几乎一样有效，SFS 却有 0.31726。应同时报告 $F_T-F_M$、行为分类和延迟再次犯错率。没有真人对三类反馈的条件响应作锚时，SFS 是可证伪的模拟器诊断，不能独自认证学习者行为真实。

### 如何选择有区分力的对照

| 想证明的主张 | 应保留的对手与对照 | 足以改变结论的检查 |
|---|---|---|
| 何时减援、何时升级 | DICE 含核验器、TutorForge 含归属记账、UCO 五档提示 | 同题成功、卡住、退出、下一题无提示成功同时报。若仅撤掉学生笔记就失去优势，先排除复述依赖 |
| 旧证据是否仍可支撑教学决策 | RegulaTutor、CLEAR-Mem、直接读历史 | 插入矛盾新证据，分别计错误降级和正当个性化保留。按题族隔离，查跨会话误匹配 |
| 能否减少泄露又保留帮助 | SocraGate、单会话与跨会话账本 | 等候选预算，分报直接答案、换数变式、分步索取及诚实练习。把固定探询和连续拒绝计入成本 |
| 是否产生跨期学习 | Eduardo、TutorForge 无历史真人测验、Chung 的学生级随机分派、HTR 的后继指标 | 先用 Do 式反馈错配检验模拟器，继而固定出题支持、记录离开与再访。因果结论需有可比的干预分派与独立后测 |


## B. 哪些时序方法能回答长程辅导问题

**阅读约定。** 下文按研究问题分组，原方法公式统一了符号。除另行说明的文献外，均查读了原文对应公式或方法段。标为“迁移”“建议”“推论”的内容是实验设计判断，不是原论文在教育数据上的实测结果。数据定义见 [01](01_benchmarks_and_datasets.md)。同一学生的回合序号 $t$、实时时刻 $s_t$、教师出手后第 $h$ 次机会及距离决策的自然日数必须分列。一天没打开平台和在同一道题前沉默是不同的观测。

**共同输入契约。** 令 $H_t$ 为出手前可见前缀，每个事件保留角色、原话或可定位的证据片段、题目与概念、学生独立完成到哪一步、已被教师透露的推理、跨会话时间、可见工具与曝光顺序。另存教师动作 $A_t$、动作分配概率及其来源、截至各期限的结局 $Y$、标签真正到达的时间和观察指示 $R$。编码器输出多维状态与原文指针，题目解法图单独维护。评分器私有答案、专家未来标记和 oracle 状态不能进前缀。同一段“会了”可能跟在学生自证或老师代算之后。只留正确率或情感分会把这两种轨迹合并，下面的统计修正都无法恢复被删掉的条件。

### B1. Online Adaptive Conformal Risk Control

**四种保证分开用。**

1. Gibbs & Candès, [Adaptive Conformal Inference Under Distribution Shift](https://arxiv.org/pdf/2106.00170) (2021), 式 (2)、命题 4.1。以过去的非一致性分数分位数构造 $C_t=\{y:S_t(x_t,y)\le\widehat Q_t(1-\alpha_t)\}$，$e_t=\mathbf1\{Y_t\notin C_t\}$，更新 $\alpha_{t+1}=\alpha_t+\gamma(\alpha-e_t)$。固定 $\gamma>0$，沿用越界时给全集或空集的约定，$\left|T^{-1}\sum e_t-\alpha\right|\le(\max\{\alpha_1,1-\alpha_1\}+\gamma)/(T\gamma)$。望远镜求和依赖实际观察到误差及控制量有界，不要求平稳。硬裁剪 $\alpha_t$ 后不能原样套此界。
2. Angelopoulos, Candès & Tibshirani, [Conformal PID Control for Time Series Prediction](https://arxiv.org/pdf/2307.16895) (2023), 式 (3)–(5)、定理 1。直接跟踪阈值的 P 递推为 $q_{t+1}=q_t+\eta g_t$，$g_t=e_t-\alpha$。一般形式 $q_{t+1}=\widehat q_{t+1}+r_t(\sum_{i\le t}g_i)$，其中可令 $\widehat q_{t+1}=\eta g_t+g'_t$，D 项预测下一分数分位数。若分数和预测均落在 $[-b/2,b/2]$，$r_t(x)$ 在 $x\ge c h(t)$ 时至少为 $b$、在 $x\le-c h(t)$ 时至多为 $-b$，$h$ 非负、单调不减且次线性，则得长期覆盖。单纯对最近两轮差分没有这个结论。
3. Angelopoulos 等，[Conformal Risk Control](https://arxiv.org/pdf/2208.02814)，定理 1。离线风险校准取
$$
\widehat\lambda=\inf\{\lambda:(\sum_{i=1}^n L_i(\lambda)+B)/(n+1)\le\alpha\}.
$$
校准和下一例的随机损失函数须可交换、对 $\lambda$ 非增且右连续、上界 $B$，最大参数处损失几乎必然不超过 $\alpha$，空候选回退最大参数。结论为 $\mathbb E L_{n+1}(\widehat\lambda)\le\alpha$。在同一人重叠前缀上随机拆轮不保证可交换。增加提示强度可能先减少挫败后增加代做，联合损失未必单调。
4. **近期 ID 全文已核验。** Bowen Wang & Osvaldo Simeone, [Capacity-Constrained Delayed Feedback for Online Conformal Risk Control](https://arxiv.org/html/2611.17059v1), arXiv:2611.17059v1，2026-11-12。式 (10)、(13)、(22)–(25)、(30) 控制 $|\mathbb E[T^{-1}\sum_{t=1}^T L_t]-\alpha|$，总体包含从未看到反馈的预测。完整延迟反馈在到达时累加 $\eta(L_i-\alpha)$。CA-OCRC 只有 $K$ 个位置，独立抽代理保留时长，满载拒收，到期驱逐。令 $F(a)=P(\bar d\ge a)$，$q_G=P(d\le\bar d_{\max})$，$\mathcal O_t$ 为本轮收到的反馈，$\varphi_t$ 指示当前集合为全集或空集，则
$$
r_{t+1}=r_t+\eta\varphi_t(L_t-\alpha)+\eta\sum_{i\in\mathcal O_t}\frac{L_i-\alpha}{q_G F(d_i)} .
$$
分数在 $[0,B]$，损失在 $[0,1]$，全集损失 0、空集 1。任意已知上界延迟时取 $\bar d_{\max}=d_{\max}$、$q_G=1$，定理 1 要求 $\sum_{a=1}^{d_{\max}}F(a)\le K$，还有容量饱和项。取命题 1 的代理分布、$r_1\in[0,B]$、$1\le K\le d_{\max}\le T$，界为 $B/(\eta T)+(2e+1)(d_{\max}/T)^{K/(K+1)}$。随机版本另设延迟独立同分布。**选择的是有限容量下追踪哪些反馈**。学生因受挫永久退出、只有优秀学生自愿后测、只有被投诉才复核都不满足这个观察机制。

**补充分辨“在线”和“选择”。** Feldman 等，[Achieving Risk Control in Online Learning Settings](https://arxiv.org/pdf/2205.09095)，Rolling RC 式 (5) 直接更新 $\theta_{t+1}=\theta_t+\gamma(\ell_t-r)$。定理 1 要求损失有界，固定两端以外必出空集或全集，空集损失高于目标、全集低于目标。Bao 等，[CAP: A General Algorithm for Online Selective Conformal Prediction with FCR Control](https://arxiv.org/pdf/2403.07728) 处理**选中后才输出区间**。选择指示 $S_t$ 下 $\mathrm{FCR}=\mathbb E[\sum S_te_t/\max(1,\sum S_t)]$。CAP 为当前选择匹配历史校准点，使选中测试点和相应校准点保持所需的条件交换性，按 $\lceil(1-\alpha)(n_{\rm cal}+1)\rceil$ 排序取残差分位数。只给高风险学生展示预测，与所有学生都被打分却只观察部分结局，统计目标和缺失机制不同。

**迁移。** 可先在 LongTutor 按人留出，对四类误因预测集合做离线校准，另在有按时返回标签的教师复核流中试在线版本。SafeTutors 或答案泄露任务可校准“风险标签是否被集合遗漏”，对是否允许发送实际回复另定义损失，全集预测不等于安全回复。必须冻结标签器或管理版本，记录延迟、漏观测、集合宽度、拒答率、每生与最差时间窗风险。连续几轮刚好都泄露仍可能满足长期平均覆盖。单次 TutorMoments 分支无足够时间支撑学生内渐近保证。

### B2. 联合纵向–生存模型、竞争风险与信息性缺失

**原模型。** Shanpeng Li 等，[A Joint Model for Individual Mean and Within-Subject Variability of a Longitudinal Outcome with Competing-Risk Time-to-Event Outcomes](https://arxiv.org/pdf/2301.06584)，核读 PDF v4 式 (1)–(3) 及似然。它允许个体均值与波动同时关联退出。统一记法为
$$
Y_{ij}=X_{ij}^\top\beta+Z_{ij}^\top b_i+\sigma_{ij}\epsilon_{ij},\qquad
\log\sigma_{ij}^2=W_{ij}^\top\tau+V_{ij}^\top\omega_i,
$$
$$
\lambda_{ik}(s\mid u_i)=\lambda_{0k}(s)\exp\{X_i^{(2)}(s)^\top\gamma_k+M_i(u_i,s)^\top\alpha_k\}.
$$
$u_i=(b_i,\omega_i)$ 联合正态，标准正态测量误差独立，$M$ 指定共享关联，基线风险按原因分开。给定随机效应与协变量，纵向观测和事件条件独立，并需非信息性外部删失。记 $D_i=0$ 为删失，忽略独立删失因子时每人的似然贡献为
$$
\int p(u_i)\prod_j p(Y_{ij}\mid u_i)\,
\exp[-\sum_k\int_0^{T_i}\lambda_{ik}(v\mid u_i)dv]\,
\prod_k\lambda_{ik}(T_i\mid u_i)^{\mathbf1(D_i=k)}du_i.
$$
从所有原因的生存函数 $S$ 得 $F_k(t\mid u)=\int_0^t S(v-\mid u)\lambda_k(v\mid u)dv$。动态预测需对仍在险且给定既往的随机效应后验积分。把其他原因当删失后用 $1-\hat S_k$ 会高估该原因的累积概率。这里使用原因别风险。[Fine & Gray (1999)](https://www.tandfonline.com/doi/abs/10.1080/01621459.1999.10474144) 的子分布风险论文检索到出版记录，直开 HTTP 403，未以其全文作推导依据。

**迁移。** 先定义一个任务内互斥首事件，如独立完成、明确放弃、转人工，并分开观察窗截止和未知失联。允许回来时另建复发或多状态过程。独立解题为二元时需 Bernoulli 纵向子模型，按技能保留文本证据与求助强度，不能把原文高斯假设强加于 0/1。交互时间本身由困难驱动时要联合建模访问强度或报告敏感性区间。共享随机效应只能表达设定的相关结构，数据本身无法证实失访后的成绩分布。

**适用边界。** UserLM 可检查可控退出机制下能否还原已知风险，须另在人类日志按真实终止原因校准。ProgFeed 的再次提交可作为事件，未再交需有截止与完成状态。LongTutor 条件于足够活跃及最后错题，缺完整风险集。固定三轮回放的末尾也没有退出标签。应同时报告各原因累计发生率、时间依赖 Brier 分数、校准曲线和对未知终止重新分类的敏感性，不能只报幸存者正确率。

### B3. 基于预测残差的在线变点检测

**原方法与容易写错的一步。** Adams & MacKay, [Bayesian Online Changepoint Detection](https://arxiv.org/pdf/0710.3742) (2007)，§§2–3 及算法 1。段长先验给出 $H(n)=P(G=n\mid G\ge n)$。用 $r_t$ 表示最近一次变点后的运行长度，$J_t(r)=p(r_t=r,x_{1:t})$，$\pi_t(r)$ 为沿旧段的后验预测密度。采用论文中样本先计入旧段、随后重置的索引，
$$
J_t(r+1)=J_{t-1}(r)\pi_t(r)[1-H(r+1)],\qquad
J_t(0)=\sum_r J_{t-1}(r)\pi_t(r)H(r+1).
$$
归一化后递推每个候选段的充分统计量。原始形式段间参数独立，段内给定参数独立同分布，可换成明确的条件预测模型。**由上式可见**，若 $H$ 恒定，两支共用 $\pi_t(r)$，单看 $P(r_t=0\mid x_{1:t})$ 就恒等于该常数。可以看 $P(r_t\le w\mid x_{1:t})$（$w\ge1$）、最可能段长回落或改用先切段再预测的生成约定，必须说明索引和报警延迟。

**非平稳与异常值。** Knoblauch & Damoulas, [Spatio-temporal Bayesian On-line Changepoint Detection with Model Selection](https://arxiv.org/pdf/1805.05383)，式 (5a–b) 递推 $p(r_t,m_t,x_{1:t})$，增长时保持 $m_{t-1}$，切换时从 $q(m)$ 重抽，预测似然由候选模型决定。可比较持续低掌握、题难变化和响应自相关。Knoblauch 等，[Doubly Robust Bayesian Inference for Non-Stationary Streaming Data with β-Divergences](https://arxiv.org/pdf/1806.02261)，式 (5) 将对数损失换作
$$
\ell_\beta(\theta;x)=-f_\theta(x)^\beta/\beta+\int f_\theta(z)^{1+\beta}dz/(1+\beta),\quad\beta>0,
$$
对段内参数和段长／模型推断分别引入鲁棒性。这会压低离群点的影响，也可能压低一次真正的高危事件。

**迁移。** 先在历史外样本上训练按题难、知识点、既往独立尝试和提示暴露条件化的预测器。可用独立正确、本人解释、求助、延迟等向量的逐步预测残差，同时保留每次错误对应的原始推理。稀疏二元项直接用 Bernoulli 预测似然，不能默认所有标准化残差独立正态。固定或交叉拟合预测器，在线更新太快会把真实突变吸收入基线。记录每学生误报、按事件算的召回、报警提前量和切换题型时的伪报警。

**适配。** LongTutor 可检验概念条件化的证据窗口，缺真实变点真值。TutorTrace 或 ProgFeed 可锚定行为切换，先排除测验结束、编译失败和截止时间。TutorMoments 专家选点并非完整负例，拿来算全程误报率会偏。累积泄露宜有逐步解法证据的硬检查，不能等残差持续显著才拦截。

### B4. 状态转换、显式持续时间与最优停止

**HSMM。** Johnson & Willsky, [Bayesian Nonparametric Hidden Semi-Markov Models](https://arxiv.org/pdf/1203.1365)，§2。段 $j$ 有状态 $z_j\sim\pi_{z_{j-1}}$、$\pi_{kk}=0$，持续 $D_j\sim g_{z_j}$，段内 $x_t\sim f_{z_j}$。在给定分段下联合密度按转移、时长和观测似然相乘，窗口末未完成段的时长因子是 $P(D_j\ge d_{\rm obs})$。普通 HMM 以自转移产生几何驻留时间，HSMM 允许独立指定持续时间分布。迁移中需区分对话回合、实际在线秒数和自然日，策略改变时可另估 $g_k(d\mid H_{\rm start},A)$，这是对原模型的扩展。

**rSLDS。** Linderman 等，[Recurrent Switching Linear Dynamical Systems](https://arxiv.org/pdf/1610.08466)，式 (1)–(4)。令 $\nu_t=R_{z_t}x_t+r_{z_t}$，依次以 $\sigma(\nu_{tk})\prod_{j<k}[1-\sigma(\nu_{tj})]$ 选择第 $k$ 个模式，末类取余量。$x_{t+1}=A_{z_{t+1}}x_t+b_{z_{t+1}}+v_t$，高斯过程噪声，观测另有发射模型。连续状态能触发离散切换，局部线性和模式排列会影响解释。模型没有自动赋予“挣扎”“卡死”这些语义，也没有保证显式驻留时间。需用独立标注对齐模式，按学生重采样检查稳定性，部署只用过滤后验，禁止使用平滑后的未来证据。

**决策层。** Dalang & Shiryaev, [A Quickest Detection Problem with an Observation Cost](https://arxiv.org/pdf/1505.07612) (2015), Lemma 2.9 在带漂移突变的连续观测模型下，以后验 $\pi$、观测强度 $h$ 和报警时刻 $\tau$ 最小化
$\mathbb E[1-\pi_\tau+a\int_0^\tau\pi_sds+b\int_0^\tau h_sds]$。
教学可另立有限时域问题
$$
V_t(b)=\min\{C_{\rm intervene}(b),\ \min_{a\in\{\mathrm{wait,probe}\}}[c(b,a)+\mathbb E(V_{t+1}(b')\mid b,a)]\},
$$
$b$ 是对已理解步骤、挫败、误概念和剩余时间的信念。先定义在什么事件上停止等待，终端成本和延误成本如何测量。多次干预会改变学生与下一观察，须改成有反馈的控制过程。上篇的阈值最优性不能直接移植。

**适配。** Watching the Work 对“等还是说”有直接语义，但缺失的等待记录会改变风险集。TutorTrace 有行为序列，可估驻留而不宜把一次停顿标作放弃。UserLM 可施加已知退出成本检查控制策略，须对换学生后的阈值漂移做敏感性分析。LongTutor 每人仅一次终点标注，无法单靠它估计等待的反事实价值。用固定等待、按题难规则、HMM 和有相同动作预算的策略作对照，同时量化过早打断和延迟救援。

### B5. 纵向时变因果推断

**先界定可识别对象。** 令 $L_t$ 是第 $t$ 次决策前的观测，$H_t=(V,\bar L_t,\bar A_{t-1})$，$V$ 为基线。目标可以是 $E[Y^{g_1}_{T+1}-Y^{g_0}_{T+1}]$，例如比较两种明确的求助响应策略对独立新题的效果。要求一致性（同一动作的不同文本实现有定义）、无未建模干扰、序贯可交换 $Y^{\bar a}\perp A_t\mid H_t$ 及目标历史上的正概率支持。受既往提示影响的挫败既是中介又影响当前给提示的选择，直接回归中一次性控制全部历史会改变估计对象。

|方法与原文|核心估计方式|缺口与诊断|
|---|---|---|
|Robins, Hernán & Brumback (2000), [Marginal Structural Models and Causal Inference in Epidemiology](https://www.stat.ubc.ca/~john/papers/RobinsEpi2000.pdf)|拟合边际模型 $E(Y^{\bar a}\mid V)=m_\psi(\bar a,V)$。稳定权重 $SW_i=\prod_t p(A_{it}\mid\bar A_{i,t-1},V_i)/p(A_{it}\mid H_{it})$，必要时乘可识别的保留观察权重。|检查每时点加权平衡、极端权重、截尾敏感性、有效样本量 $(\sum w)^2/\sum w^2$。按分配单位聚类，删失权重不能修正未观测原因。|
|Bica 等，ICLR 2020，[Estimating Counterfactual Treatment Outcomes over Time Through Adversarially Balanced Representations](https://arxiv.org/pdf/2002.04083) §5，CRN|循环编码器以 $\Phi(H_t)$ 和 $A_t$ 预测结局，治疗分类器最小化交叉熵 $L_A$，编码器经梯度反转最小化 $L_Y-\lambda L_A$，解码器按拟定后续治疗序列展开。|分类器猜不中动作可能只因表示丢失了困难程度。应验证独立探针、预测充分性和跨策略外推。|
|Melnychuk, Frauen & Feuerriegel，[Causal Transformer for Estimating Counterfactual Outcomes](https://arxiv.org/pdf/2204.07258)，式 (17)–(19)|历史处理、结果和时变协变量分别编码并做因果遮罩的跨序列注意。动作头拟合真实动作，表示端最小化 $L_Y+\alpha L_{\rm conf}$，$L_{\rm conf}=-\sum_{j=1}^{d_a}\log G_A(j\mid\Phi_t)/d_a$。|对均匀分布的交叉熵与简单反向最大化真实分类损失不同。均匀预测不证明无隐藏混杂。时间掩码不能修补特征里偷看未来。|
|Rui Li 等，[G-Net: a Recurrent Network Approach to G-Computation for Counterfactual Prediction Under a Dynamic Treatment Regime](https://proceedings.mlr.press/v158/li21a/li21a.pdf)，PMLR 158 (2021)|按条件链拟合下一协变量块的分布，连续量可从留出集抽预测残差。按 $A_t=g_t(H_t)$ 蒙特卡洛滚动，近似 $\int y\,p(l_0)\prod_t p(l_{t+1}\mid H_t,g_t(H_t))d\bar l$，终末量含 $y$。|可表示策略依赖的协变量路径，但每步的模型偏差都会累积，必须验多步校准与行为支持。|

**迁移。** 原始自由文本几乎没有逐句重叠。可先预定义“请求解释／提示下一步／给出完整步骤”等动作族，再固定每族内生成策略，并保留被泄露的是哪一步、学生此前是否独立做过、教师看到的草稿等。若教师实际看过但日志未记录学生草稿，四种方法都缺少潜在混杂项。只在目标策略有支持的子群估计，报告其占比。

**适配。** ProgFeed 要按实际随机化单位估计已分配反馈的意向处理效应，同一学生在同一实验内多次提交不能视为连续重新随机。StudentBench 可检验指定教学条件对后测的总体差异，不能从组间分配识别轮级策略。Eedi、MTM 可估行为分布与重叠，缺无帮助后测时不能声称改善迁移。EduClaw 或 UserLM 可在模拟器内随机动作、用已知干预值评估偏差，结论限于该环境。

### B6. 连续时间漂移与事件跳变

**先确定时钟和要预测的量。**

- Chen 等，[Neural Ordinary Differential Equations](https://arxiv.org/pdf/1806.07366)，状态沿 $\dot z=f_\theta(z,s)$ 演化，$z(s_1)=z(s_0)+\int_{s_0}^{s_1}f_\theta(z(s),s)ds$。确定性流需适当连续性、局部 Lipschitz 和解在区间内存在。Jia & Benson，[Neural Jump Stochastic Differential Equations](https://arxiv.org/pdf/1905.10403) 式 (11) 显式加入 $dz=f_\theta(z,s)ds+w_\theta(z^-,k,s)dN(s)$。第 $k$ 类事件到达时 $z^+=z^-+w_\theta(z^-,k,s)$。教学可将有时间戳的作答、获提示和自我纠错作为带语义标记的跳变，日间漂移与实际干预分开。外生安排的复习不能充作学生自发到达。
- Settles & Meeder，[A Trainable Spaced Repetition Model for Language Learning](https://aclanthology.org/P16-1174.pdf)，ACL 2016。Half-Life Regression 假定同一项目回忆概率 $\hat p=2^{-\delta/\hat h}$，其中 $\delta$ 是自上次练习以来的时间，$\hat h=2^{\Theta^\top x}$。拟合损失 $(p-\hat p)^2+\alpha(h-\hat h)^2+\lambda\|\Theta\|_2^2$。从 $p$ 反推 $h=-\delta/\log_2 p$ 在边界退化。需有重复、独立且难度可比的测验，估计技能特异遗忘。连续收到提示不等于独立检索成功，练习后立即回忆率也未必为 1。
- Mei & Eisner，[The Neural Hawkes Process: A Neurally Self-Modulating Multivariate Point Process](https://arxiv.org/pdf/1612.09328)，§§2–3。线性指数核模型为 $\lambda_k(s)=\mu_k+\sum_{s_j<s}\alpha_{k_jk}e^{-\delta_{k_jk}(s-s_j)}$。非负激励只能提高强度，若要稳定的平稳解释还需积分核矩阵谱半径小于 1。神经版本事件间 $c(s)=\bar c+(c^+-\bar c)\odot e^{-\delta(s-s_j)}$，$h=o\odot\tanh c$，$\lambda_k=f_k(w_k^\top h)$，$f_k$ 为带尺度的 softplus。对观察窗 $[0,T]$，对数似然为 $\sum_j\log\lambda_{k_j}(s_j)-\int_0^T\sum_k\lambda_k(s)ds$。漏掉无事件时间会奖励无限提高强度。求助强度针对下一事件，不能从它直接读出掌握度。

**适配与反例。** TutorTrace 适合分钟内求助风险，ProgFeed 适合提交间距，LongTutor 适合按知识点检验时间衰减基线。对 XES 同秒记录应成块或按区间处理，对课表、假期、宕机和未观察窗加显式可用性掩码。MTM 只有顺序时不可假定等秒，EduClaw 的虚拟日历可能只是脚本周期。若跳过周末被模型当作知识骤降，比较无间隔、按有效上课时间、自然时间三种时钟，在固定原文下置换间隔。检查事件时间的校准、稀疏技能的区间和留出题族上的预测误差。先赢过半衰期、分段常数风险及离散时间带间隔特征的基线，再考虑连续求解器。

### B7. 自适应回看、动态分块与分层记忆

**原机制分别作用于哪些信息。**

1. Sukhbaatar 等，[Adaptive Attention Span in Transformers](https://arxiv.org/pdf/1905.07799)。距离 $d$ 的软掩码 $m_z(d)=\min(1,\max(0,(R+z-d)/R))$，注意力与 $m_z(t-r)\exp(s_{tr})$ 成正比，再归一化。按头学习跨度并惩罚长度，动态形式 $z_t=S\sigma(v^\top x_t+b)$。跨度偏好近邻，跳过大量无关题去找一条旧误概念还需要内容检索。
2. Nie 等，ICLR 2023，[A Time Series is Worth 64 Words: Long-term Forecasting with Transformers](https://arxiv.org/pdf/2211.14730) 的 PatchTST。每通道独立切长 $P$、步幅 $S$ 的片，末值重复补 $S$ 点后 $N=\lfloor(L-P)/S\rfloor+2$，用 $W_pX_{\rm patch}+W_{\rm pos}$ 嵌入，共享 Transformer。注意力矩阵边长从 $L$ 到约 $L/S$。把教师、学生和草稿视作独立通道会破坏“是谁先提出这一步”的归属。重复末句话也会人为增加支持度。
3. Ankireddy 等，[TimeSqueeze: Dynamic Patching for Efficient Time Series Forecasting](https://arxiv.org/html/2603.11352v1)，arXiv:2603.11352v1。以局部功率 $P_i=L^{-1}\sum_{j=i-L}^{i-1}x_j^2$ 判边界 $b_i=\mathbf1\{|x_i-x_{i-1}|>\tau\sqrt{P_i}\}$，保留边界嵌入。窗口本身预设。对话里的短否定、单位、进位或一处符号即可翻转结论，向量范数变化未必大。Zucchi 等，[Adaptive Patching Is Harder Than it Looks for Time-Series Forecasting](https://arxiv.org/html/2606.04074v1)，在相同骨干和训练下扫描统一块长，验证集调优的均匀分块已有竞争力。这是数值预测对照，不能直接断言语义分块无效。
4. He 等，[HMT: Hierarchical Memory Transformer for Efficient Long Context Language Processing](https://aclanthology.org/2025.naacl-long.410.pdf)，NAACL 2025，式 (2)–(3)。以当前片段提取的 $S_n$ 查询过去表征 $M$，$Q=S_nW_q$，$K=MW_k$，$P_n=\mathrm{softmax}(QK^\top/\sqrt{d_h})M$，配合近邻感官记忆和递归摘要。检索用到的“当前片段”必须严格截到决策时刻，不能先编码整段再问何时干预。

**迁移。** 先按题目、解法分支、学生提交、纠错与会话切换设必须保留的边界，块内保留角色和证据指针，另给跨日概念证据留检索额度。更新掌握判断时同时检索反例，按最新独立证据复核旧结论。取等预算的最近窗口、固定块、KC 过滤、语义 Top-k 和全历史比较。报告每种压缩下的证据召回、错误引用、关键信息首次出自谁、Macro-F1、下游教学分和 token 成本。LongTutor 可直接测，TutorMoments 可核对长前缀，QATD 可测单题内连贯。UserLM 短轨迹通常没有跨日压缩收益，MTM 也不能仅靠场次号做跨人长记忆。

### B8. 多尺度分解与选择性状态空间模型

**分解。** Wu 等，[Autoformer: Decomposition Transformers with Auto-Correlation for Long-Term Series Forecasting](https://proceedings.neurips.cc/paper_files/paper/2021/file/bcc0d400288793e8bdcd7c19a8ac0c2b-Paper.pdf)，将 $T=\mathrm{AvgPool}(\mathrm{Padding}(X))$、$S=X-T$ 在网络内逐层分离。Wang 等，[TimeMixer: Decomposable Multiscale Mixing for Time Series Forecasting](https://arxiv.org/pdf/2405.14616)，式 (4)–(6) 由平均下采样形成尺度 $0,\ldots,M$，季节项自细到粗 $s_m\leftarrow s_m+B_m(s_{m-1})$，趋势项自粗到细 $t_m\leftarrow t_m+U_m(t_{m+1})$，各尺度预测相加。混合器在时间轴上用两层线性变换和 GELU。这里的剩余项不自动对应学生情绪，趋势也可能完全由题目逐渐变难造成。

**状态更新。** Gu & Dao，[Mamba: Linear-Time Sequence Modeling with Selective State Spaces](https://arxiv.org/pdf/2312.00752)，式 (4)、算法 2、定理 1。按通道写出选择性 SSM 的零阶保持离散化形式，
$$
\Delta_t=\mathrm{softplus}(\theta_\Delta+s_\Delta(x_t)),\quad B_t=s_B(x_t),\quad C_t=s_C(x_t),
$$
$$
\bar A_t=e^{\Delta_t A},\quad \bar B_t=\int_0^{\Delta_t}e^{uA}du\, B_t,\quad
h_t=\bar A_t h_{t-1}+\bar B_t x_t,\quad y_t=C_t h_t.
$$
输入驱动 $B,C,\Delta$，基础矩阵 $A$ 共享。积分式与可逆时的矩阵逆形式等价。仅在 $N=1,A=-1,B=1$ 等特殊条件下退化为 $h_t=(1-g_t)h_{t-1}+g_t x_t$，$g_t=\sigma(\mathrm{Linear}(x_t))$。一般模型有多维状态与读写通道。学习到的步长没有天然的小时单位。

**迁移。** 对规则采样的练习机会、时长和预测残差考虑单边滤波，缺测与零分分开。对非规则对话在事件、题、会话、日四级聚合，先剥离难度与教学曝光，原文及反证另存。按学生隔离并在边界重置缓存。对跨题迁移保留概念关联，不能无条件重置所有技能。首次泄露这种不可逆事件应另记集合或标志，门控遗忘不能让旧泄露消失。

**适配与否证。** LongTutor 与 ProgFeed 有足够长的事件历史供压缩对照，EduClaw 可检验日程变化。先测试跨作息、未见题与时间置换，另固定最近前缀仅改远处矛盾证据检查预测能否更新。SafeTutors 短轨迹和单个 3+2 回放不支持推断周周期。若只提高吞吐、语义反例召回反降，应保留效率结论并放弃“长期诊断改善”的解释。

### B9. 转折点、非对称损失与多期限解耦

**转折点的标签可用时间。** Kugiumtzis, [Local prediction of turning points of oscillating time series](https://arxiv.org/pdf/0808.0830)，在 $[t-p,t+p]$ 内取局部极值，按过往极值幅度向量找 $K$ 邻居。式 (2)–(3) 给出 $\hat y_{i+1}=K^{-1}\sum_{j\in N_i}y_{j+1}$ 和 $\hat t_{i+1}=t_i+K^{-1}\sum_{j\in N_i}(t_{j+1}-t_j)$。这是对重复振荡的假设。当前点需到 $t+p$ 才能确认。在线特征偷偷包含这个标签会产生前视偏差。学生从试错转向独立解释，既不必周期反复，也未必对应某个分数的极值。

**形状与时间位置。** Le Guen & Thome，[Shape and Time Distortion Loss for Training Deep Time Series Forecasting Models](https://arxiv.org/pdf/1909.09020)，§3 的 DILATE 为
$$
D_\gamma=-\gamma\log\sum_{A\in\mathcal A}\exp(-\langle A,\Delta\rangle/\gamma),\qquad
L=\alpha D_\gamma+(1-\alpha)\langle\nabla_\Delta D_\gamma,\Omega\rangle,\quad \Omega_{ij}=(i-j)^2/k^2 .
$$
$\Delta$ 是长 $k$ 的预测轨迹与目标的配对距离，$\mathcal A$ 是允许的单调对齐路径。该式保留时间错位成本，仍允许局部伸缩。仅在同一技能且顺序可比的稠密轨迹上尝试。跨题对齐会把“教师刚告诉他”移到“学生独立完成”之后。首次泄露、提前打断等须按原顺序计，不能用时间扭曲消除。

**阈值与代价。** 令 $u=y-\hat y$，非对称绝对损失 $\rho_\tau(u)=|\tau-\mathbf1(u<0)|\,|u|$ 估条件分位数，非对称平方损失 $|\tau-\mathbf1(u<0)|u^2$ 估 expectile。两者的显式定义见 Jullien 等，[Distributional Reinforcement Learning with Dual Expectile-Quantile Regression](https://arxiv.org/pdf/2305.16877) 式 (2)–(3)。[Newey 与 Powell 的原始研究备忘录 Asymmetric Least Squares Estimation and Testing](https://www.princeton.edu/~erp/ERParchives/archivepdfs/M325.pdf)（Princeton，第 325 号，1986 年 6 月修订）已核扫描页 6–7 的式 (2.3)、(2.5)–(2.6)，定义一致。若低估等待时间代价 $c_-$，高估代价 $c_+$，线性代价最优取 $\tau=c_-/(c_-+c_+)$。该分位数并不给出二元事件的概率。若估计的是未来卡住的校准概率 $p$，在误报成本 $C_{\rm FP}$、漏报成本 $C_{\rm FN}$、正确决策成本为零的简化模型中，触发条件为 $p>C_{\rm FP}/(C_{\rm FP}+C_{\rm FN})$。若干预会实质改变结局，须改估动作价值。

**期限解耦。** Wen 等，[A Multi-Horizon Quantile Recurrent Forecaster](https://arxiv.org/pdf/1711.11053)，MQ-RNN 的历史编码 $h_t$ 和预测时已知的未来外生量 $x^{(f)}$ 进入全局网络得到 $c_{\rm shared},c_1,\ldots,c_H$，逐期限用共享局部网络 $\hat q_{t,h,\tau}=[m_L(c_{\rm shared},c_h,x^{(f)}_{t+h})]_\tau$ 直接预测，跨历史切点、期限和分位求和训练。它共享参数而避免递归喂回点预测。课表可能提前知道，学生未来是否求助及教师实际回复不能当已知外生量。

**迁移与检验。** 区分下个学生动作、本题独立完成、下一道平行题、隔日留存四种结局。可共享语义编码，对离散事件用概率头，对耗时用生存或分位头，对缺标签用显式观察机制，若观察依赖结局，仅做掩码平均仍偏。按学生与题族留出，跨切点预测窗不能穿越切分。TutorTrace 检验求助时机，TutorMoments 检验动作方向，Eduardo 与 StudentBench 检验近端新题，ProgFeed 检验下一次提交。不同数据的四个指标不能拼成同一学生的成长曲线。按窗口报漏报、误报、提前量以及提示后的净代价，另报分期限校准与分位交叉率。没有独立延时测验时最后一项留空。

## C. 推荐的实验顺序与否证条件

下表是研究设计建议。第一级先验证行为和评价机制，第二级才有理由增加序列建模复杂度。优先级随可获得的数据变化。

|优先级与问题|最小可判别实验|什么结果会推翻主张|
|---|---|---|
|一级 · 能否识别真正需要帮助的时刻|按 Do 的 T/M/G 换反馈，再按 TutorForge 的步骤归属对照同一前缀。以 UserLM 的明确退出、完成、上限分开结算，补真人时机锚点。|只看一般纠错就改对，或一律很早说出方法才提高完成率，不能称作精准支架。|
|一级 · 多轮是否积累足以解题的线索|同时跑 EPFL 的显式答案与跨轮可恢复性判断。等轮次、等候选数、保留正常求助，抽取相同原文交盲审。|靠沉默、空回复或全拒答降低泄露，或能按泄露历史还原唯一答案，安全主张缩小。|
|一级 · 延迟与离开是否扭曲效应|从有分配与结局的场次开始，公布风险集、排除、未返回、标签延迟。先算简单分组估计，再做联合模型与缺失敏感性分析。|合理的未观察结局范围能改变方向时，报告范围，不给单一因果结论。|
|二级 · 长历史是否真的改变决策|对相同末段置换远端证据或时间，比较统计规则、KC 过滤、固定块、变点、分层检索与 SSM。同预算核查证据引用和下一道独立题。|只在同一个 KT、同一标签器或同一题库得分更高，不能推至跨学生、跨课程。|
|二级 · 连续时间与多期限是否必要|仅在有独立时间戳、重复技能与真实后测的子集，依次比较离散机会、半衰期、跳变和多期限头。|自然时间置换无损、优势来自知道未来是否回访，或仅能预测平台活跃时，撤回遗忘或迁移解释。|

**最值得补的观测**是同一学生在干预前的独立步骤、干预实际透露的内容、退出原因、再访机会，以及脱离导师文本后的延时平行题。先补足这些链接，才有办法区分记住学生、替学生完成和学生真正学会。
