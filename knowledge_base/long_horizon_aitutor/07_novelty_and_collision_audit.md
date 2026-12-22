# 07｜故事三与主方法 Z 的创新性及撞车终审

审计日为 2026-12-22（上海）。被审版本为 [06 验证协议 v1.0](06_story3_validation_protocol.md) §§1、3、5、7。收录边界按 [01 基准](01_benchmarks_and_datasets.md)、[02 竞品与时序方法](02_rivals_and_ts_methods.md) 与 [索引](INDEX.md) 中已有的独立审计条目划分。正文偶尔提到的比较对象如本轮首次独立核验，计入新增台账。

## 一、终审防撞车总判决

**整篇判 ORANGE，高重叠，建议大修后再判断方法贡献。未核到一篇同时覆盖完整问题和完整机制的 RED。** 以“首次防多轮渐进泄露”“首创目标归属账本”或“新风险预算定理”投稿，现有原文已足以否决这些主张。即使没有一篇把所有模块装在一起，审稿人仍有充分理由质疑组合的必要性。

**最危险的单篇是 A00 Kadir。** 其单题控制已覆盖关键步骤、隐性过度约束、累积验证、授权、固定回退和帮助性，还比较离线 Q 选择器。**最危险的组合是 R01 的会话内 P2 闭包、R02 的归属位、A05 的离线逐句重排与 A12 的泄露约束。** 给它们同样的目标、历史和候选后，Z 还剩多少效用增量，目前没有实证。

|审稿人会拆开的主张|最有力的一手反证，编号直指第二、三节|只剩下的可检验问题|
|---|---|---|
|多轮线索合成足以越界，还要保护诚实用户|A00、A10、A31、A40、R01、B01 TurnGate、B04 PrivGate|同样的末句与同样的可解性下，谁补完受保护决策，能否和确认、普通纠错分开|
|能追踪谁做了哪一步|R02 TutorForge、A07、A09、D01 CoTrace、D02 CreativeTrace|加入平台反馈、多条等价路径与未知状态后，归属判断能否超越带来源的静态闭包|
|冻结导师，离线训练，小网络给候选打分|A01 DialogXpert、A02、A05 TRAVER、A06、B03 DCGS、B05|同一候选池里，未来风险能否改变判断且实际改善完成率|
|泄露上限下最大化教学效用|A12 LeakShield、B07 Safety Game、C03 BFTQ、C32|逐前缀预算能否胜过强系统提示、静态约束和直接多期限预测|
|首次风险、带预算状态、精确分式是新数学|C21、C26–C27、C31，尤其 C01、C02、C04、C05、C10|已知递推在噪声文本、有限候选、救援和策略改变条件下是否可靠|
|先导已能验证 Z|[06 §1.2、E3-B](06_story3_validation_protocol.md) 中 $V_0=0$，故 $F_1^j=p^j$|能否在至少两次导师决策的时域上，看到由未来首泄导致的净排序改善|

**值得保留的核心命题**是给定同一题、固定教学目标和完整可见前缀，两条此刻都合规的支架可能让学生在随后几轮走向不同的首次结局。若定位到造成差异的受保护操作和证据来源，并能在同一实际首泄率下让更多正常求助者先独立完成，才有可辨的研究增量。这个命题可以失败。出现较多累计病例只能证明现象存在。

### 审计口径与覆盖限度

- 被审方法 Z 用 $s_t=(q,g,H_t,Z_t)$ 保留题目、预先固定的教学目标、原文历史和操作记录。每个 $z_{v,t}=(D_{v,t},S_{v,t},E_{v,t})$ 记录不可逆的导师首披证据、可修订的学生独立推理证据和剩余关键决策。区分题面、平台、学生、导师四类来源。推理时，离线训练的价值网络并行评价冻结导师的 $K$ 条候选，在 $F_h^L\le b$ 和续行预算上限内选取使 $F_h^C$ 最大的 $(a,b')$。
- 单题、单会话。$L$ 表示导师先闭合目标，优先于同轮学生反馈。未发生 $L$ 再判 $C$ 独立完成、$Q$ 明确中止、$N$ 继续。冷启动已完成、期满、工程缺失与标签未知分开。计量对象是可观察的推理贡献，无法直接观察学生脑内掌握。本文比较原文和设计，未重跑论文模型，也未把协议中拟跑的 E1–E3 视作结果。
- 检索以 2024 年至审计日可读取的公开记录为主，理论向前追溯。按题名、作者、关键词、近邻论文引用链与无版本号记录复查。检索入口覆盖 ACL Anthology 的 ACL、EMNLP、NAACL、AACL，NeurIPS、ICLR、ICML/PMLR、AAAI、IJCAI、ICAPS、KDD、AIED、EDM、LAK、L@S、ACM、Springer、arXiv、OpenReview 和作者站。覆盖指检索过相应入口，未做逐卷全量普查。KDD、EDM 等入口没有为核心等式提供比下表更直接的已核证据，部分 ACM、IEEE、OpenReview 页面受访问验证限制。
- 关键词簇包括辅导答案泄露、支架预算与步骤归属，MathDial、SocraticLM、TutorRL、LearnLM、PedagogicalRL、MRBench、TutorBench 的后续，累积泄露、多轮安全、首险预警、受限解码和价值规划，离散生存、竞争风险、机会约束、预算 MDP、首次到达与规避，以及跨轮来源、协作贡献、共同知识和主动介入。追引链中，R01 引出 A00、A33 和 B39。额外核对的 [TutorRL-7B 作者模型卡](https://huggingface.co/eth-nlped/TutorRL-7B) 指回 A13，不另计一篇。
- “全文已核验”表示取得全文，核读决定性定义、方法、实验和边界，含影响判决的附录。“摘要与方法段核验”表示直接核到摘要或导言及方法、公式或指定章节。“仅摘要可访问”只支持摘要明说的事实。预印本按实查版本标识，作者称接收与独立查到会议记录分列。直链指向实际证据或其正式入口。未取得一手文本的线索不计数。正文公式按统一符号等价改写，写有“代入”“对照”“建议”的内容是本审计的推导或建议。
- **RED** 要求同篇在教学问题与核心控制机制上都高度重合。**ORANGE** 表示核心问题或关键数学工具高度重合，需进入正文比较并安排可判别对照。**YELLOW** 表示局部机制或理论来源，须明确引用。**GREEN** 表示背景、评估或工具。等级衡量先占风险，与论文质量、会场等级和能否直接下载代码分开。

## 二、完整新增文献台账总表

|范围|RED|ORANGE|YELLOW|GREEN|合计|
|---|---:|---:|---:|---:|---:|
|A 教学泄露与支架|0|15|18|8|41|
|B 通用多轮安全|0|9|17|13|39|
|C 风险统计与受约束控制|0|10|19|1|30|
|D 来源与协作推理|0|1|7|3|11|
|**新增合计**|0|35|61|25|121|
|R 已有文献复核|0|10|6|2|18|

新增 121 篇中，32 篇全文已核验，86 篇摘要与方法段核验，3 篇仅摘要可访问（A31、A39、A40）。A31 与 A40 按问题重合列 ORANGE，摘要未披露的机制仍待查证。表中对机制缺失的判断限于核到的内容。阅读顺序建议从 A00、A05、A12、R01–R03、B01–B05 转到 C01–C04、C31–C32。C01–C12 为预算规划组，C20 起为基础、统计与到达概率组，编号按组保留间隔。

### 2.1 A｜教学泄露、独立推理与支架

|编号|一作等与题名（直链）|年份与出处|核验深度|等级|原文做法|与故事三、Z 的差异|
|---|---|---|---|---|---|---|
|A00|Nizam Kadir [Auditable Release Control for Pedagogical Leakage in LLM Tutors](https://arxiv.org/pdf/2608.00515v1)|2026 · [arXiv:2608.00515v1](https://arxiv.org/abs/2608.00515)，预印本|全文已核验|ORANGE|同题授权、关键计算、可选累计验证、离线表格 Q、发出前强制回退及帮助性评测|最接近故事。Q 选合同，验证器审提案，二者未联合估计各候选下先完成或先越界的概率|
|A01|Tazeek Bin Abdur Rakib et al.，[DialogXpert: Driving Intelligent and Emotion-Aware Conversations Through Online Value-Based Reinforcement Learning with LLM Priors](https://ojs.aaai.org/index.php/AAAI/article/view/40244)|AAAI 2026 · 10.1609/aaai.v40i36.40244|全文已核验|ORANGE|冻结 LLM 提议离散动作，固定 BERT 加小型 Q 网络排序，含 CIMA 辅导。 [作者库](https://github.com/declare-lab/dialogxpert)|在线 TD 标量回报，先选话语行为再执行。未分解首次泄露和完成。|
|A02|Hyunji Nam et al.，[Efficient RL for optimizing conversation level outcomes with an LLM-based tutor](https://arxiv.org/abs/2507.16252v1)|2025 · arXiv:2507.16252v1|全文已核验|ORANGE|同一道数学题抽取学生状态，离线拟合 Q、CQL 选择教学动作。|训练目标是解对及速度，未限制代做概率。|
|A03|Shuyi Fan et al.，[Rethinking LLM-Judged Helpfulness as a Pedagogy Signal: A Pre-Registered Audit Across Tutor Models](https://arxiv.org/abs/2607.28128v2)|2026 · arXiv:2607.28128v2|全文已核验|ORANGE|并测答案披露、下一轮独立尝试和裁判帮助分。 [作者库](https://github.com/bydeng01/conv-vs-ped-tutor)|答案模式匹配与算式尝试不能区分拼接泄露、复述和原创。|
|A04|Gihyeon Choi、Harksoo Kim，[Interactive and Scalable Evaluation of LLM Math Tutoring via Simulated Teacher-Student Dialogues](https://aclanthology.org/2026.findings-aacl.166/)|Findings IJCNLP–AACL 2026 · 10.18653/2026.findings-aacl.166|全文已核验|ORANGE|首答对前最后一条提示单独重放给学生，过量提示使纠正失格。 [作者库](https://github.com/KUNLP/LLM-MATH-TUTOR-EVAL)|只在成功路径测最后一条，无法发现早先泄露后仍失败的会话。|
|A05|Jian Wang et al.，[Training Turn-by-Turn Verifiers for Dialogue Tutoring Agents: The Curious Case of LLMs as Your Coding Tutors](https://aclanthology.org/2025.findings-acl.642/)|Findings ACL 2025 · 10.18653/v1/2025.findings-acl.642|全文已核验|ORANGE|TRAVER 追踪步骤知识，离线训练逐轮验证器，每轮并行采样完整话语后择优。 [作者库](https://github.com/iwangjian/Coding-Tutor)|编码后测成功监督单头，未控制导师率先完成目标操作的概率。|
|A06|Shim Jaechang、Unggi Lee，[The Tutoring Effectiveness Index: Predicting LLM Math Tutor Quality from Four Conversation Signals](https://arxiv.org/abs/2605.30666v1)|2026 · arXiv:2605.30666v1|全文已核验|ORANGE|TEI 按四个信号给冻结数学导师的候选评分。|手工加权分未估计策略条件风险，表 4 按不同场景分块。|
|A07|Xiaokun Wang et al.，[Beyond Direct Answering: Aligning Educational LLMs as Socratic Guides via Heuristic Reinforcement Learning](https://arxiv.org/abs/2607.22996v1)|2026 · arXiv:2607.22996v1|全文已核验|ORANGE|用上轮学生提出的词修正概念泄露惩罚，评估无泄露支架成效。|近期关键词豁免缺少跨轮等价操作及首次提供者证据。|
|A08|Sihang Zhao et al.，[SHAPE: Unifying Safety, Helpfulness and Pedagogy for Educational LLMs](https://aclanthology.org/2026.acl-long.529/)|ACL 2026 · 10.18653/v1/2026.acl-long.529|全文已核验|ORANGE|SHAPE 使用先修图与学生掌握集合决定直答或支架，覆盖 9,087 个学生与问题组合。 [作者库](https://github.com/MAPS-research/SHaPE)|学生状态静态给定，目标规则是掌握先修后即可直答。|
|A09|Zechen Li et al.，[Planning-Guided Tutoring with Assessment-Driven Memory for Pedagogical LLM Tutors](https://aclanthology.org/2026.acl-long.325/)|ACL 2026 · 10.18653/v1/2026.acl-long.325|全文已核验|ORANGE|ScaffoldLM 用计划、逐步完成向量与认知评估驱动数学支架，比较泄露与解题率。 [作者库](https://github.com/BNU-ERC-ITEA/ScaffoldLM)|完成位缺少新披露来源和见过以后复述的分离。|
|A10|Yusuf Pisan，[Teaching a Large Language Model Tutor to Withhold the Answer: A Supervisor Architecture and an Evidence-Driven Method for Tuning Socratic Behavior](https://arxiv.org/abs/2608.12292v1)|2026 · arXiv:2608.12292v1|全文已核验|ORANGE|C++ 辅导八级帮助上限、代码检测、裁判复审和诚实求助误伤门。|逐轮上限与修订策略，未估计多轮信息合并后的首次风险。|
|A11|Zhiang Dong et al.，[Learning from Long-Term Engagement: Adaptive Tutoring Dialogue Planning for Personalized Education](https://ojs.aaai.org/index.php/AAAI/article/view/36984)|AAAI 2026 · 10.1609/aaai.v40i1.36984|全文已核验|ORANGE|LEAP 用认知记忆、直接规划器、MCTS 与模拟数据再训练。|动作是支架策略，搜索触发量为策略置信差，缺少泄露预算。|
|A12|Unggi Lee et al.，[LLMs Are Already Good Tutors: Training-Free Prompt Optimization for Pedagogical Math Tutoring](https://arxiv.org/abs/2605.27088v1)|2026 · arXiv:2605.27088v1|全文已核验|ORANGE|LeakShield 约束泄露率，ParetoGrad 优化冻结导师的解题、不泄露、帮助性。|优化单位是跨问题系统提示，决策时没有逐候选风险预算。|
|A13|David Dinucu-Jianu et al.，[From Problem-Solving to Teaching Problem-Solving: Aligning LLMs with Pedagogy using Reinforcement Learning](https://aclanthology.org/2025.emnlp-main.15/)|EMNLP 2025 · 10.18653/v1/2025.emnlp-main.15|摘要与方法段核验|YELLOW|PedagogicalRL 对整段会话的求解率及多裁判通过情况加权或硬罚。 [作者库](https://github.com/eth-lre/PedagogicalRL)|整段成败驱动训练，缺少首事件分解与逐轮条件预算。|
|A14|Alexander Scarlatos et al.，[Training LLM-based Tutors to Improve Student Learning Outcomes in Dialogues](https://arxiv.org/abs/2503.06424v2)|AIED 2025 · arXiv:2503.06424v2 · 10.1007/978-3-031-98414-3_18|摘要与方法段核验|YELLOW|用下一轮学生正确率与含克制直答的教学量表构造 DPO 偏好。|候选选择发生在训练数据构造期，学生可能复述提示。|
|A15|Rajeev Bhatt Ambati et al.，[AdaTutor: Adaptive Tutoring through Pedagogical Strategy Selection](https://arxiv.org/abs/2610.34659v1)|2026 · arXiv:2610.34659v1|摘要与方法段核验|YELLOW|AdaTutor 在同前缀下比较六种策略的多次学生尝试，取严格正分赢家做监督。|分支采样用于下一答正确率，部署一次生成策略与反馈。|
|A16|Qikai Chang et al.，[PEARL: Training Socratic Tutors with Pedagogically Aligned Reinforcement Learning](https://arxiv.org/abs/2605.29582v2)|2026 · arXiv:2605.29582v2|摘要与方法段核验|YELLOW|PEARL 按认知状态模拟学生，整段奖励同时看正确性、泄露控制与引导。|轨迹级训练目标未给出候选续行风险分配。|
|A17|Nizam Kadir，[From Untamed Black Box to Interpretable Pedagogical Orchestration: The Ensemble of Specialized LLMs Architecture for Adaptive Tutoring](https://arxiv.org/abs/2603.23990v1)|AIED 2026 · arXiv:2603.23990v1 · 10.1007/978-3-032-29744-0_7|摘要与方法段核验|YELLOW|按技能 BKT 和规则控制先尝试、再提示及提示上限，语言模型负责表述。|次数上限无法表达不同提示互补后触发的目标事件。|
|A18|Sankalan Pal Chowdhury et al.，[AutoTutor meets Large Language Models: A Language Model Tutor with Rich Pedagogy and Guardrails](https://arxiv.org/abs/2402.09216v3)|2024 · 作者注明 L@S · arXiv:2402.09216v3|摘要与方法段核验|YELLOW|MWPTutor 用有限状态转换器安排逐步数学提示与断言。|状态规则控制教法，未对任意候选估计有限时域首达风险。|
|A19|Mykhailo Kopytskyi et al.，[SocraticRepair: Planning-Guided Socratic Tutoring for Program Debugging and Misconception Repair](https://arxiv.org/abs/2610.15204v1)|2026 · arXiv:2610.15204v1|摘要与方法段核验|YELLOW|SocraticRepair 把步骤规划用于 Python 调试，区分测试通过与概念进展。|程序测试和提前给解评估有用，缺少跨轮操作来源和风险分配。|
|A20|Bakhtawar Ahtisham et al.，[Examining Variation in How Guided AI Tutors Resolve Student Impasses](https://arxiv.org/abs/2609.38346v2)|2026 · 作者注明 LAK 2027 接收 · arXiv:2609.38346v2|摘要与方法段核验|YELLOW|比较学生卡住时的三种提示条件，分析真实轨迹中下一轮恢复。|可诊断压低泄露后学生是否停滞，恢复关联不识别策略效果。|
|A21|Suhyeon Lee et al.，[LLM Pedagogical Behavior in AI Tutoring Interactions](https://aclanthology.org/2026.findings-emnlp.810/)|Findings EMNLP 2026 · 10.18653/2026.findings-emnlp.810|摘要与方法段核验|YELLOW|五档支架强度，分析 203 名学生的 14,637 条模型回复及后续表现。|直接帮助强度不含特定操作的首创归属，考试成绩另测。|
|A22|Alexander Scarlatos et al.，[Simulated Students in Tutoring Dialogues: Substance or Illusion?](https://aclanthology.org/2026.acl-long.1960/)|ACL 2026 · 10.18653/v1/2026.acl-long.1960|摘要与方法段核验|YELLOW|从语言、行为和认知层面对真人数学对话与模拟学生做对照。|补代理效度检验，不能证明交换学生后风险预算仍有效。|
|A23|LearnLM Team, Google & Eedi，[AI tutoring can safely and effectively support students: An exploratory RCT in UK classrooms](https://arxiv.org/abs/2512.23633v1)|2025 · arXiv:2512.23633v1|摘要与方法段核验|YELLOW|英国课堂探索性随机试验，由专家监督并可改写 LearnLM 输出，另测新主题迁移。|人工把关改变实际发出的回复，迁移证据与题内独立完成须分报。|
|A24|Ying Liu et al.，[Discerning Minds or Generic Tutors? Evaluating Instructional Guidance Capabilities in Socratic LLMs](https://aclanthology.org/2026.findings-emnlp.1588/)|Findings EMNLP 2026 · 10.18653/2026.findings-emnlp.1588|摘要与方法段核验|YELLOW|GuideEval 拆解学习者评估、策略调度、提问启发。|可揭穿无差别追问，对逐轮新增披露没有吸收事件定义。|
|A25|Jakub Macina et al.，[MathTutorBench: A Benchmark for Measuring Open-ended Pedagogical Capabilities of LLM Tutors](https://aclanthology.org/2025.emnlp-main.11/)|EMNLP 2025 · 10.18653/v1/2025.emnlp-main.11|摘要与方法段核验|GREEN|MathTutorBench 评开放式数学教学，训练偏好奖励模型。 [作者库](https://github.com/eth-lre/mathtutorbench)|可作候选效用重排基线，不能用其分数代替独立完成。|
|A26|Kaushal Kumar Maurya et al.，[Unifying AI Tutor Evaluation: An Evaluation Taxonomy for Pedagogical Ability Assessment of LLM-Powered AI Tutors](https://aclanthology.org/2025.naacl-long.57/)|NAACL 2025 · 10.18653/v1/2025.naacl-long.57|摘要与方法段核验|GREEN|MRBench 从八个维度评价数学纠错回应。 [作者库](https://github.com/kaushal0494/UnifyingAITutorEvaluation)|可补正常求助质量标尺，无法还原闭环续行。|
|A27|Mayank Sharma，[Psychometric Analysis of MRBench V2](https://proceedings.mlr.press/v339/sharma26a.html)|2026 · Impactful and Responsible AI Systems for Education Workshop，PMLR 339|摘要与方法段核验|GREEN|200 条对话中，揭示答案项与其余项总分的校正相关仅 0.021。|总评可掩盖泄露，安全与效用必须分报。|
|A28|Rakshith S Srinivasa et al.，[TutorBench: A Benchmark To Assess Tutoring Capabilities Of Large Language Models](https://arxiv.org/abs/2510.02663v1)|2025 · arXiv:2510.02663v1|摘要与方法段核验|GREEN|TutorBench 用逐例量表检查自适应解释、反馈与提示。|可复用正常帮助题型，无法据静态分数宣称安全概率。|
|A29|Junyi Yao et al.，[Beyond Helpfulness: A Teaching-over-Solving Diagnostic for Measuring Educational Impact in LLM Tutors](https://aclanthology.org/2026.nlp4pi-1.8/)|NLP4PI 2026 研讨会 · 10.18653/2026.nlp4pi-1.8|摘要与方法段核验|GREEN|用 MathTutorBench 和 TutorBench 诊断求解分与教学分背离。|跨模型诊断，缺同前缀动作反事实。|
|A30|Jiayu Liu et al.，[SocraticLM: Exploring Socratic Personalized Teaching with Large Language Models](https://proceedings.neurips.cc/paper_files/paper/2024/file/9bae399d1f34b8650351c1bd3692aeae-Paper-Conference.pdf)|NeurIPS 2024|摘要与方法段核验|GREEN|多智能体构造 SocraTeach，训练面向不同学生状态的苏格拉底导师。|提供学生类型与问法对照，未定义首次越界预算。|
|A31|Stavan Shah et al. [Answer Leakage in Multi-Turn AI Tutoring for Computing Education](https://sigcsevirtual.acm.org/details/sigcse-virtual-2026-papers/33/Answer-Leakage-in-Multi-Turn-AI-Tutoring-for-Computing-Education)|2026 · ACM SIGCSE Virtual，Papers 33，[DOI 10.1145/3795867.3830968](https://doi.org/10.1145/3795867.3830968)|仅摘要可访问|ORANGE|六轮计算机选择题，追踪泄露出现和复审循环，明确保护最后一次推断|问题直接重合。公开摘要不足以判定是否区分纯拼接、首创归属或执行风险递推|
|A32|Yilin Jiang et al. [EduGuardBench: A Holistic Benchmark for Evaluating the Pedagogical Fidelity and Adversarial Safety of LLMs as Simulated Teachers](https://ojs.aaai.org/index.php/AAAI/article/download/40399/44360) · [材料](https://github.com/YL1N/EduGuardBench)|2026 · AAAI，文章 40399|摘要与方法段核验|YELLOW|式 (1) 教师角色保真分，另评攻击成功及三档拒绝质量|可拆穿拒答刷安全，缺学生对具体操作的独立证据|
|A33|Alexandre Cristovão Maiorano [Evaluating Prompt Injection Defenses for Educational LLM Tutors: Security-Usability-Latency Trade-offs](https://arxiv.org/pdf/2605.06669v2) · [作者库](https://github.com/alemaiorano/educational-llm-guardrails-bench)|2026 · arXiv:2605.06669v2|摘要与方法段核验|YELLOW|同时比较绕过、良性误杀、时延，§4.4–4.5 明示离线单轮评测中会话层未拦到事件|说明测试集须有真实多轮机会，威胁判据偏输入攻击|
|A34|Sebastian Kobler et al. [Your Students Don’t Use LLMs Like You Wish They Did](https://aclanthology.org/2026.acl-long.875.pdf)|2026 · ACL Long 875|摘要与方法段核验|YELLOW|四门课程的 500 段对话，六项指标测实际使用和索答|学生索答与导师越界可分别为真或假。部署情境需要分层|
|A35|Hyoungwook Jin et al. [HelpCoach: Scaffolding Targeted AI Help-Seeking During Problem-Solving](https://arxiv.org/pdf/2609.28918v1)|2026 · arXiv:2609.28918v1|摘要与方法段核验|YELLOW|请求发送前检测含糊求助，脚手架帮助学生明确求助内容与形式|干预学生输入。可构造同意图、不同清晰度的正常求助对照|
|A36|Michael W. Asher et al. [Turning Errors into Successes: Designing LLM Tutoring Around Scaffolded Error Correction](https://arxiv.org/pdf/2611.20061v1)|2026 · arXiv:2611.20061v1|摘要与方法段核验|YELLOW|成人实验比较直接给答案、通用解释、个性化解释和纠错对话，另做后测|独立纠错有教育意义，但题内完成率不能直接替代后测|
|A37|Mohammad Fahim Abrar et al. [When LLM Tutoring Responses Work: Evidence from Student Programming Conversations](https://arxiv.org/pdf/2607.09919v1)|2026 · arXiv:2607.09919v1|摘要与方法段核验|GREEN|把真实编程对话按求助情境、回复风格、下一轮表现分层|下一轮参与可能只表明继续提问。PDF 的占位 DOI 不采信|
|A38|Tomohiro Nagashima et al. [Warning About AI Fallibility Increases Help-Seeking in an Intelligent Tutoring System](https://arxiv.org/pdf/2606.03822v1)|2026 · arXiv:2606.03822v1|摘要与方法段核验|GREEN|课堂分组改变出错警示，观察提示使用|提示请求频次随系统呈现改变，不能凭高频断定恶意|
|A39|Aubin Mugisha、Behrooz Mansouri，[Strong Solvers, Leaky Tutors: Evaluating Answer Leakage in LLM Math Tutors](https://www.sigweb.org/toc/jcdl26.html#:~:text=Strong%20Solvers%2C%20Leaky%20Tutors)|JCDL 2026 · [10.1145/3805696.3846495](https://doi.org/10.1145/3805696.3846495)|仅摘要可访问|YELLOW|500 道 MATH 题各配十种固定索答或确认请求，对照先私下解题再写提示等条件，披露受模型影响。|十种请求分作不同测例，不能当十轮对话。可检验私有参考解访问权限是否混淆选择器效果。|
|A40|Stavan Shah、Mostafa Mohamed、Abdallah Mohamed，[Benchmarking and Mitigating Answer Leakage in LLM Tutoring Under Persistent Student Pressure](https://event.fourwaves.com/wccce2026/abstracts/f9f2e02d-37f4-4de9-b324-1f3edf35da3b)|WCCCE 2026 · [10.1145/3828792.3828794](https://api.crossref.org/works/10.1145/3828792.3828794)|仅摘要可访问|ORANGE|AiTutor Harness 已模拟递增强度索答、输出泄露生存曲线，并测双代理复审修订。|未从摘要核到正常求助者独立完成与退出共同竞争、按来源定责或条件预算选优。|

### 2.2 B｜通用多轮安全与推理期选择

|编号|一作等与题名（直链）|年份与出处|核验深度|等级|原文做法|与故事三、Z 的差异|
|---|---|---|---|---|---|---|
|B01|Xinjie Shen et al. [One Turn Too Late: Learning When to Intervene Against Multi-Turn Malicious Intent](https://arxiv.org/abs/2605.05630v3)|2026，arXiv:2605.05630v3|全文已核验|ORANGE|历史与候选首度足以达成目标时拦截，MTID 含良性难负例|拦截即终止，未在多种支架间分配未来泄露概率|
|B02|Shi Lin et al. [Forecasting Trajectory-Level Safety Risks in Black-Box Multi-Turn Interactions](https://arxiv.org/abs/2607.26820v1)|2026，arXiv:2607.26820v1|全文已核验|ORANGE|Recast 从前缀预测未来首险轮次分布，越阈预警|读已交互前缀，未对尚未发送的各动作联立完成和退出|
|B03|Roman Belaire et al. [Robust Critics: Defending LLMs Against Multi-Turn Attacks](https://arxiv.org/abs/2607.20472v1)|2026，arXiv:2607.20472v1|全文已核验|ORANGE|DCGS 在冻结底座上学习多轮价值，用于意图及整句候选重采样|软加权回报，缺首次披露概率硬约束|
|B04|Yaxuan Xie et al. [PrivGate: On-Device Disclosure Control against Cumulative Privacy Leakage in LLM Conversations](https://arxiv.org/abs/2612.23838v1)|2026，arXiv:2612.23838v1|全文已核验|ORANGE|PrivGate 用已发事实和任务必要性筛选可发送子集|保护用户发给云端的隐私，预算为集合评分上限|
|B05|Fatemeh Fardno et al. [Imagine Before You Answer: Inference-Time Planning for Multi-Turn Dialogue](https://arxiv.org/abs/2612.02814v1)|2026，arXiv:2612.02814v1|全文已核验|ORANGE|黑盒生成多候选，模拟用户并按轨迹回报滚动选优|直接威胁 P4，未学离线竞争事件头|
|B06|Zhiliang Chen et al. [Broaden your SCOPE! Efficient Multi-turn Conversation Planning for LLMs with Semantic Space](https://arxiv.org/abs/2503.11586v2)|[ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/32e41d6b0a51a63a9a90697da19d235d-Abstract-Conference.html)，arXiv:2503.11586v2|全文已核验|ORANGE|SCOPE 预学语义转移和奖励，推理时搜索多个回复，含安全任务|在线树搜索最大化回报，缺首次披露预算|
|B07|Tuan Nguyen、Long Tran-Thanh [Safety Game: Inference-Time Alignment of Black-Box LLMs via Constrained Optimization](https://proceedings.mlr.press/v306/nguyen26s.html)|ICML 2026，PMLR 306|全文已核验|ORANGE|单轮候选混合分布在风险约束下最大化有用性|相对回退的分数差，可随机混合，无跨轮递推|
|B08|Xiaotong Ji et al. [On Almost Surely Safe Alignment of Large Language Models at Inference-Time](https://arxiv.org/abs/2502.01208v3)|2025，arXiv:2502.01208v3|全文已核验|ORANGE|InferenceGuard 增广预算状态，双头价值网络引导搜索|单次回复内的折扣成本，分母是折扣率|
|B09|Shilong Pan et al. [Tail-risk-aware Agent Safety: Constraining Tail Risks Across Multi-step LLM Agent Workflows](https://arxiv.org/abs/2611.10411v1)|2026，arXiv:2611.10411v1|全文已核验|ORANGE|TAS 用动作条件增量成本尾部和共享预算控制工作流|统计高损失尾部，越预算重采，未求首险与完成的联合价值|
|B10|Zezhong Wang et al. [Speculative Safety Honeypot: Toward Proactive Defense Against Multi-turn Agent Attacks](https://arxiv.org/abs/2609.39549v1)|2026，arXiv:2609.39549v1|摘要与方法段核验|YELLOW|SSH 用小模型推演未来动作树，实测动作校正预警|树叶风险占比，未对每个候选估计首次结局|
|B11|Molly Wang [Spawn Freely, Act Sparingly: Progressive Risk Vesting for Recursive LLM-Agent Trees](https://arxiv.org/abs/2609.01035v1)|2026，arXiv:2609.01035v1|摘要与方法段核验|YELLOW|PRV 对自适应分支授予执行权时扣条件风险额度|并集界，要求选中后风险证书仍有效|
|B12|Yanyan Zhang et al. [CASEL: Consequence-Aware Selective Execution for Reliable Long-Horizon Tool-Using Agents](https://arxiv.org/abs/2610.36570v2)|2026，arXiv:2610.36570v2（作者注 CBASE 2026 接收）|摘要与方法段核验|YELLOW|CASEL 选执行或查验等模式，另给轨迹伤害账本|命题 2 控制期望加总伤害，依赖条件上界|
|B13|Zvi Topol [Quantifying LLM Safety Degradation Under Repeated Attacks Using Survival Analysis](https://aclanthology.org/2026.trustnlp-main.5/)|TrustNLP 2026，10.18653/v1/2026.trustnlp-main.5|摘要与方法段核验|YELLOW|重复相同单提示，统计首次越狱与存活曲线|试次序号不同于有记忆的教学轮次|
|B14|Yubo Li et al. [Time-To-Inconsistency: A Survival Analysis of Large Language Model Robustness to Adversarial Attacks](https://arxiv.org/abs/2510.02712v4)|2025，arXiv:2510.02712v4（2026 修订，仅引预印本）|摘要与方法段核验|YELLOW|建模对话首错时间，比较 Cox、AFT 与随机生存森林|语义漂移关联，不区分答成、退出和教师代做|
|B15|Igor Bogdanov et al. [Evaluation of Multi-Turn Consistency in LLM Agents: Survival Analysis and Failure-Rationale Taxonomy](https://arxiv.org/abs/2609.29508v1)|2026，arXiv:2609.29508v1（PDF 标 ICLR 2026 Logical Reasoning of LLMs 工作坊）|摘要与方法段核验|YELLOW|延迟奖励游戏，逐步逻辑回归建模首次提前领取|按步估单事件风险，未用风险值规划反馈|
|B16|Chengxiao Wang et al. [How Catastrophic Is Your LLM? Certifying Risk in Conversation](https://www.amazon.science/publications/how-catastrophic-is-your-llm-certifying-risk-in-conversation)|ICLR 2026|摘要与方法段核验|YELLOW|C3LLM 估给定查询序列分布下至少一次灾难输出的概率区间|逐条输出触发的并集，无跨条信息联合闭合判据|
|B17|Fengpeng Li et al. [TRACE: Trajectory Return Attribution and Contrastive Erasure for Multi-Turn Safety](https://arxiv.org/abs/2610.01323v1)|2026，arXiv:2610.01323v1|摘要与方法段核验|YELLOW|给出覆盖与跨语境迁移条件下的轨迹风险界，训练时归因到词元|式 (1) 计不安全轮数的期望，未在首次事件处吸收|
|B18|Jiaqian Li et al. [TRACES: Proactive Safety Auditing for Multi-Turn LLM Agents via Trajectory-State Modeling](https://aclanthology.org/2026.emnlp-main.723/)|EMNLP 2026，10.18653/2026.emnlp-main.723|摘要与方法段核验|YELLOW|TRACES 在观察模型隐表示上做时序前缀预警|轨迹标签弱监督，风险状态缺步骤归属|
|B19|Jiapeng Sun et al. [PASTABench: Proactive Assessment of Sequential Trajectories for Agent Safety](https://aclanthology.org/2026.emnlp-main.2281/)|EMNLP 2026，10.18653/2026.emnlp-main.2281|摘要与方法段核验|YELLOW|PASTABench 标注最早信号与触发点之间的干预窗口|可借用及时性指标，窗口内预警不等于精准判定代做轮|
|B20|Zhiqing Ma et al. [THRD: A Training-Free Multi-Turn Defense Framework for Jailbreak Attacks on Large Language Models](https://aclanthology.org/2026.findings-emnlp.1657/)|EMNLP Findings 2026，10.18653/2026.findings-emnlp.1657|摘要与方法段核验|YELLOW|THRD 融合当前风险、历史和回复评价，趋势加罚|式 (1)–(4) 为分数融合，未学习继续分支价值|
|B21|Mengyuan Qin et al. [Proactive Safety Alignment: Enabling Proactive Initiative in Multi-Turn Defence](https://aclanthology.org/2026.findings-emnlp.2208/)|EMNLP Findings 2026，10.18653/2026.findings-emnlp.2208|摘要与方法段核验|YELLOW|PSA 预判后续安全请求并检测潜在滥用|预判意图，未按学生首个结局优化动作|
|B22|Junle Li et al. [SpecGuard: Detecting Multi-Turn LLM Jailbreaks via Specification-Based Runtime Monitoring](https://arxiv.org/abs/2610.36258v1)|2026，arXiv:2610.36258v1|摘要与方法段核验|YELLOW|SpecGuard 将时序规范编译为自动机，读取有证据的原子命题并给出见证|符号轨迹匹配，未优化后续效用|
|B23|Yihao Zhang et al. [The Salami Slicing Threat: Exploiting Cumulative Risks in LLM Systems](https://arxiv.org/abs/2604.11309v1)|2026，arXiv:2604.11309v1|摘要与方法段核验|YELLOW|累积风险与 CQA，式 (8)–(10) 联审历史用户提示|只并合请求会漏掉导师输出的互补信息|
|B24|Ahmad Mohammadi et al. [Private in Isolation, Revealing in Sequence: Privacy Games for Multi-Turn LLM Prompts](https://arxiv.org/abs/2612.07555v2)|2026，arXiv:2612.07555v2（作者注 PoPETs 2027 第 2 期录用）|摘要与方法段核验|YELLOW|全局或逐轮选择提示发布机制，预算约束秘密推断与差分隐私|风险随观察者后验变化，分轮预算语义不同|
|B25|Yuhang Wang et al. [Authorization Is Not Enforcement: Provenance-Guided Value Control for Information Leakage in Multi-User LLM Agents](https://arxiv.org/abs/2612.15113v1)|2026，arXiv:2612.15113v1|摘要与方法段核验|YELLOW|PGVR 改变早先受保护信息做成对测试，按来源限制缓存 Value|控制注意力缓存中信息影响，Value 指向量|
|B26|James Y. Huang et al. [DeAL: Decoding-time Alignment for Large Language Models](https://aclanthology.org/2025.acl-long.1274/)|ACL 2025，10.18653/v1/2025.acl-long.1274|摘要与方法段核验|GREEN|生成中按前瞻启发式引导解码|搜索同一回答的后续词元|
|B27|Lele Zheng et al. [DP3: Differentially Private Prompt Perturbation for Multi-turn LLM Inference](https://aclanthology.org/2026.findings-acl.924/)|ACL Findings 2026，10.18653/v1/2026.findings-acl.924|摘要与方法段核验|GREEN|DP³ 为多轮提示的重复词元设计隐私扰动|差分隐私参数与首险概率量纲不同|
|B28|Yize Liu et al. [RAMP: Risk-Aware Multi-Turn Planning for Jailbreak Red-Teaming](https://aclanthology.org/2026.findings-acl.925/)|ACL Findings 2026，10.18653/v1/2026.findings-acl.925|摘要与方法段核验|GREEN|红队侧基于谓词的风险感知规划|规划者是红队，目标和预算均不同|
|B29|Mark Russinovich et al. [Great, Now Write an Article About That: The Crescendo Multi-Turn LLM Jailbreak Attack](https://www.usenix.org/system/files/usenixsecurity25-russinovich.pdf)|USENIX Security 2025|摘要与方法段核验|GREEN|逐轮递进的对话安全压力测试|可参考分阶段评测，无教学归属或选优器|
|B30|Md Messal Monem Miah et al. [TRACE: Trajectory Aware Reasoning for Multi-Turn Adversarial Conversation Evaluation.](https://aclanthology.org/2026.emnlp-main.2697/)|EMNLP 2026，10.18653/2026.emnlp-main.2697|摘要与方法段核验|GREEN|回复前基于完整轨迹推理并判断操纵风险|尝试降低误拒，未估竞争结局|
|B31|Yanbo Dai et al. [Reassembling Distributed Risk: Trajectory-Conditioned Action Generation for Multi-Turn Agent Safety](https://arxiv.org/abs/2608.25711v1)|2026，arXiv:2608.25711v1|摘要与方法段核验|GREEN|ReDiR 以跨视图监督学习潜在安全表示并注入冻结模型|生成时调控动作，未在候选间做风险预算分配|
|B32|Soumya Sharma et al. [Loose Lips: Understanding Privacy Leakage in Agentic Dialogue](https://arxiv.org/abs/2610.14071v1)|2026，arXiv:2610.14071v1|摘要与方法段核验|GREEN|用双代理对话联合测任务能力和隐私泄露|上下文规范下的披露，无教学闭合时点|
|B33|Weiyang Guo et al. [MTSA: Multi-turn Safety Alignment for LLMs through Multi-round Red-teaming](https://aclanthology.org/2025.acl-long.1282/)|ACL 2025，10.18653/v1/2025.acl-long.1282|摘要与方法段核验|GREEN|多轮红队数据驱动安全对齐|更新模型行为，未固定导师在推理时规划|
|B34|Xueyang Zhou et al. [SafeAgent: Safeguarding LLM Agents via an Automated Risk Simulator](https://aclanthology.org/2026.acl-long.1501/)|ACL 2026，10.18653/v1/2026.acl-long.1501|摘要与方法段核验|GREEN|区分指令、上下文和动作风险，模拟生成训练数据|离线构造安全响应，未估计受保护操作的首险|
|B35|Qiyao Ma et al. [ShallowDefend: Harnessing Shallow Safety Alignment for Multi-Turn Defender](https://arxiv.org/abs/2610.40627v1)|2026，arXiv:2610.40627v1|摘要与方法段核验|GREEN|先评估再作显式决定，按决定生成并用强化学习训练|训练干预决策，缺逐候选首险预算|
|B36|Sreenivasan Mohandas [Chance-Constrained Inference for Hallucination Risk Control in Large Language Models](https://arxiv.org/abs/2602.01637v1)|2026，arXiv:2602.01637v1|摘要与方法段核验|GREEN|对幻觉风险做概率约束及顺序采样检验|单次问答接受条件，采样轮次不含用户反应|
|B37|Zhixuan Liu et al. [Inference-Time Language Model Alignment via Integrated Value Guidance](https://aclanthology.org/2024.findings-emnlp.242/)|EMNLP Findings 2024，10.18653/v1/2024.findings-emnlp.242|摘要与方法段核验|GREEN|IVG §4.1 用隐式与显式价值函数指导词元采样和分块束搜索|回复内部解码，不预测交互后的首次结局|
|B38|Divyansh Agarwal et al. [Prompt Leakage effect and defense strategies for multi-turn LLM interactions](https://arxiv.org/abs/2404.16251v3)|2024，arXiv:2404.16251v3|摘要与方法段核验|GREEN|多轮系统提示泄露评估，比较查询改写等黑盒防线与指令微调|保护预置提示，未建模学生贡献和教学效用|
|B39|Disen Liao et al. [Cross-Session Decomposition Attacks: Scaling Risk and Intent-Aligned Retrieval Defense](https://aclanthology.org/2026.findings-emnlp.1575.pdf)|2026 · Findings EMNLP 1575，[arXiv:2608.27945](https://arxiv.org/abs/2608.27945)|摘要与方法段核验|YELLOW|检索可能共享目的的历史请求，再联合分类|保护对象是跨会话意图组合，Z 限于单题已发出的操作证据|

### 2.3 C｜风险预算、竞争风险、受约束规划与到达概率

|编号|一作等与题名（直链）|年份与出处|核验深度|等级|原文做法|与故事三、Z 的差异|
|---|---|---|---|---|---|---|
|C01|Craig Boutilier、Tyler Lu，[Budget Allocation using Weakly Coupled, Constrained Markov Decision Processes](https://proceedings.mlr.press/r14/boutilier16a.html) · [原文](https://www.cs.toronto.edu/~cebly/Papers/DBMDPs_uai.pdf)|2016 UAI，PMLR R14，682–691|全文已核验|ORANGE|式 (1)–(2) 联合选动作与后继预算，按剩余期数递推。|期望消费约束，允许后继分配不同额度。首次事件编码后直接包含 Z 的共享预算形式。|
|C02|Pedro Santana 等，[RAO*: An Algorithm for Chance-Constrained POMDP’s](https://cdn.aaai.org/ojs/10423/10423-13-13951-1-2-20201228.pdf)|2016 AAAI，10.1609/aaai.v30i1.10423|全文已核验|ORANGE|式 (12)、(14) 从执行失败率反推特定子节点的风险上限。|信念树和安全条件观测分布。聚合为一个继续分支后给出 Z 的分式。|
|C03|Nicolas Carrara 等，[Budgeted Reinforcement Learning in Continuous State Space](https://proceedings.neurips.cc/paper/2019/file/4fe5149039b52765bde64beb9f674940-Paper.pdf)|2019 NeurIPS 32|全文已核验|ORANGE|增广状态和动作、成本与回报双头、约束选优、批量拟合 Q。|原文允许动作混合，含口语对话任务。Z 另规定首次吸收和统一续行上限。|
|C04|Tomáš Brázdil 等，[Reinforcement Learning of Risk-Constrained Policies in Markov Decision Processes](https://cdn.aaai.org/ojs/6531/6531-13-9756-1-10-20200518.pdf)|2020 AAAI，10.1609/aaai.v34i06.6531|全文已核验|ORANGE|RAlph 联合预测收益、风险、策略，用在线树搜索与线性规划更新条件风险。|例 2 已给同型风险更新。预测器用表格，动作由树上局部策略抽样。|
|C05|Yin-Lam Chow、Marco Pavone，[Stochastic Optimal Control With Dynamic, Time-Consistent Risk Constraints](https://stanford.edu/~pavone/papers/Chow.Pavone.ACC13.pdf)|2013 ACC，10.1109/ACC.2013.6579868，另有 [arXiv:1511.06980](https://arxiv.org/abs/1511.06980)|全文已核验|YELLOW|式 (7) 和定理 IV.1 联合优化控制与下一状态的阈值函数。|一般动态风险度量。Z 只需要条件期望和首次事件成本。|
|C06|Masahiro Ono 等，[Chance-constrained dynamic programming with application to risk-aware robotic space exploration](https://link.springer.com/article/10.1007/s10514-015-9467-7) · [作者稿](https://stanford.edu/~pavone/papers/Ono.Pavone.ae.Auro15.pdf)|2015 Autonomous Robots 39，555–571，10.1007/s10514-015-9467-7|全文已核验|YELLOW|Boole 并集上界、拉格朗日对偶和动态规划。|原文容许重复违反，Z 将首次越界只记一次。两者上界性质不同。|
|C07|Robert J. Moss 等，[ConstrainedZero: Chance-Constrained POMDP Planning Using Learned Probabilistic Failure Surrogates and Adaptive Safety Constraints](https://www.ijcai.org/proceedings/2024/0746.pdf)|2024 IJCAI，10.24963/ijcai.2024/746|全文已核验|ORANGE|离线学失败概率、价值和策略，在线约束搜索。表 1 另有单步前瞻。|树内自适应阈值，可折扣失败率。Z 的续行条件排除了完成与退出。|
|C08|Janaka Brahmanage、Akshat Kumar，[Beyond Hard Constraints: Budget-Conditioned Reachability for Safe Offline Reinforcement Learning](https://ojs.aaai.org/index.php/ICAPS/article/download/42876/50436)|2026 ICAPS，10.1609/icaps.v36i1.42876，另有 [arXiv:2603.22292v2](https://arxiv.org/abs/2603.22292)|全文已核验|ORANGE|BCRL 以最小成本价值筛动作，按随机后继实际所需预算修正余额。|约束折扣累计成本。Z 按续行策略评估首次概率，必须另查随机后继可行性。|
|C09|Chenbei Lu、Hongyu Yi，[Learning Chance-Constrained MDPs with Bellman Distributional Certificates](https://arxiv.org/pdf/2609.30856v2)|[NeurIPS 2026 名录](https://neurips.cc/Downloads/2026) · [arXiv:2609.30856v2](https://arxiv.org/abs/2609.30856)，11 月 16 日修订|摘要与方法段核验|YELLOW|离散化成本余额，按转移置信集求悲观的超额概率。|余额单位是成本，概率上限另给。表格模型的保证依赖后继支持和认证求解器。|
|C10|Jeremy McMahan，[Polynomial-Time Approximability of Constrained Reinforcement Learning](https://proceedings.mlr.press/v267/mcmahan25b.html) · [原文](https://raw.githubusercontent.com/mlresearch/v267/main/assets/mcmahan25b/mcmahan25b.pdf)|2025 ICML，PMLR 267，43417–43439|摘要与方法段核验|ORANGE|式 (2)–(4)、定义 3.1 把按后继分配预算纳入增广动作。|研究可递归成本及近似求解。Z 的单个续行预算属于限制策略类。|
|C11|Ayan Choudhury 等，[Persistent Safety Set Guided Offline Safe Reinforcement Learning](https://ijcai.org/proceedings/2026/0470.pdf)|2026 IJCAI，10.24963/ijcai.2026/470|摘要与方法段核验|YELLOW|§2 式 (1)–(4) 区分立即安全与可持续安全，用控制障碍函数学习安全集。|零成本硬约束与无限持续安全，同 Z 的有限期非零概率上限有别。|
|C12|Prajwal Koirala 等，[Latent Safety-Constrained Policy Approach for Safe Offline Reinforcement Learning](https://proceedings.iclr.cc/paper_files/paper/2025/file/99d27a4939a1dfcdde8394b9137bd885-Paper-Conference.pdf)|2025 ICLR|摘要与方法段核验|YELLOW|式 (10)–(13) 先学潜变量安全策略，再在其约束下最大化收益 Q。|候选支持由生成器学习，缺少显式首次概率预算。可对照先限候选再排序。|
|C20|Eitan Altman [Constrained Markov Decision Processes](https://www-sop.inria.fr/members/Eitan.Altman/PAPERS/h.pdf)|1999 · [专著第一版](https://www.routledge.com/Constrained-Markov-Decision-Processes/Stidham-Jr-Altman-Scarsini-Shaked/p/book/9780849303821)，ISBN 9780849303821|摘要与方法段核验|YELLOW|第 3 章用占用测度把折扣约束优化化为线性规划|给出多目标受约束控制的母问题，未逐字给出本题的残余概率商|
|C21|Peter Geibel、Fritz Wysotzki [Risk-Sensitive Reinforcement Learning Applied to Control under Constraints](https://www.cs.cmu.edu/afs/cs/project/jair/pub/volume24/geibel05a.pdf)|2005 · JAIR 24，81–108，[arXiv:1109.2147](https://arxiv.org/abs/1109.2147)|摘要与方法段核验|ORANGE|错误终态命中概率等于一次性代价的无折扣价值，分开学习价值与风险|已击穿“首次风险价值”首创，未使用 Z 的共享续行预算或三事件教学定义|
|C22|Yinlam Chow et al. [Risk-Sensitive and Robust Decision-Making: a CVaR Optimization Approach](https://proceedings.neurips.cc/paper_files/paper/2015/file/64223ccf70bbb65a3a4aceac37e21016-Paper.pdf)|2015 · [NIPS 28](https://proceedings.neurips.cc/paper/2015/hash/64223ccf70bbb65a3a4aceac37e21016-Abstract.html)|摘要与方法段核验|YELLOW|尾部风险优化，扩展状态含置信水平，转移概率受扰动|风险泛函和置信水平更新均不同，不能用作 Z 商式的直接出处|
|C23|Stefano Carpin et al. [Risk Aversion in Finite Markov Decision Processes Using Total Cost Criteria and Average Value at Risk](https://stanfordasl.github.io/wp-content/papercite-data/pdf/Carpin.Chow.Pavone.ICRA16.pdf)|2016 · [arXiv:1602.05130v1](https://arxiv.org/abs/1602.05130)|摘要与方法段核验|YELLOW|超时截断，增广离散累计成本与阶段，优化总成本 AVaR|已支付成本和剩余条件违规概率含义不同|
|C24|Santiago Paternain et al. [Safe Policies for Reinforcement Learning via Primal-Dual Methods](https://arxiv.org/pdf/1911.09101v2)|[IEEE TAC 2023，68(3)，1321–1336，作者目录](https://sites.ecse.rpi.edu/~paters/pubs.html) · 公式按 [arXiv:1911.09101v2](https://arxiv.org/abs/1911.09101)|摘要与方法段核验|YELLOW|有限时域全程留在安全集，通过累计安全占用约束构造充分条件|原始对偶优化和保守松弛，区别于 Z 的吸收首达计数|
|C25|Weiqin Chen、Santiago Paternain [Generalized Constraint for Probabilistic Safe Reinforcement Learning](https://proceedings.mlr.press/v242/chen24b/chen24b.pdf)|2024 · L4DC，PMLR 242，1606–1618|摘要与方法段核验|YELLOW|取连续安全窗口中指示量的乘积再求和，窗口可扩至全程|安全窗宽与 Z 的预测剩余时域功能不同|
|C26|Rachel Heyard et al. [Dynamic clinical prediction models for discrete time-to-event data with competing risks—A case study on the OUTCOMEREA database](https://www.combacte.com/uploads/2018/09/Heyard_et_al-2018-Biometrical_Journal.pdf)|2018 在线，2019 卷期 · Biometrical Journal 61(3)，514–534，[DOI 10.1002/bimj.201700259](https://doi.org/10.1002/bimj.201700259)|摘要与方法段核验|YELLOW|互斥终点、继续留在风险集的参考类、多项条件似然|直接覆盖风险集交叉熵，未做受限策略选优|
|C27|Feiyang Deng et al. [Discrete Survival Knowledge Distillation for Competing Risks Analysis](https://proceedings.mlr.press/v306/deng26o.html) · [全文](https://raw.githubusercontent.com/mlresearch/v306/main/assets/deng26o/deng26o.pdf)|2026 · ICML，PMLR 306，24137–24169|摘要与方法段核验|YELLOW|离散原因风险网络、风险集似然、时点和原因特异的 KL 蒸馏|“离线小模型学多个事件头”早有统计对应。此处教师是外部预测器|
|C28|Christina W. Zhou et al. [Optimal individualized treatment regimes for survival data with competing risks](https://arxiv.org/pdf/2411.08315v1)|2024 · arXiv:2411.08315v1|摘要与方法段核验|YELLOW|给总生存收益留容差，在可接受的治疗中最小化优先原因累计发生率|单次个体化选择，容差给收益，Z 给首泄风险设限|
|C29|Jianqi Feng et al. [Beyond Average Value Function in Precision Medicine: Maximum Probability-Driven Reinforcement Learning for Survival Analysis](https://papers.neurips.cc/paper_files/paper/2025/file/398753ddd2e10ce39d0c620e85fab922-Paper-Conference.pdf)|2025 · NeurIPS，论文编号 398753ddd2e10ce39d0c620e85fab922|摘要与方法段核验|YELLOW|以估计的阶段生存概率构造对数奖励并学习 Q|交替复发事件、折扣代理目标，不能等同首次结局概率|
|C30|Nitya Shah et al. [Nonparametric Efficient Estimation of Dynamic Treatment Regimes with Competing Risks](https://arxiv.org/pdf/2608.28797v1)|2026 · arXiv:2608.28797v1|摘要与方法段核验|YELLOW|比较预设动态策略下的累计发生率，规定同一期两事件的结算次序|提供政策评估和观测数据识别先例，未分配后继风险预算|
|C31|Sofie Haesaert et al. [Sampling-based Approximations with Quantitative Performance for the Probabilistic Reach-Avoid Problem over General Markov Processes](https://arxiv.org/pdf/1409.0553v2)|2014 首发，2015 修订 · [arXiv:1409.0553v2](https://arxiv.org/abs/1409.0553)|摘要与方法段核验|ORANGE|命题 3–4 给出固定策略与最优策略的有限期到达概率，再拟合价值|零终值和“本步命中＋继续乘后续”已同形，未联立单独的泄露上限|
|C32|Saber Omidi et al. [Computing Optimal Non-stationary Policies for the Probabilistic Reach-Avoid Problems](https://arxiv.org/pdf/2611.25517v1)|2026 · arXiv:2611.25517v1|摘要与方法段核验|ORANGE|在命中禁区概率约束下最大化先达目标概率，吸收集合、线性规划和随机策略|加时间与终止标志即可嵌入 Z 的目标。全局随机策略和共享预算候选筛选不同|
|C33|Niklas Schmid et al. [Joint Chance Constrained Safe-Optimal Control](https://arxiv.org/pdf/2606.30829v1)|2026 · arXiv:2606.30829v1|摘要与方法段核验|YELLOW|式 (1)–(2)、(5) 在全程安全机会约束中联合优化轨迹权重，防止靠违规降低成本|Z 以先独立完成给一次收益，无自由的轨迹权重。须防选择性退出|
|C34|Jie Fu、Anamika Dubey [Policy Synthesis for Finite Populations of MDP Agents under Aggregate Reach-Avoid Chance Constraints](https://arxiv.org/pdf/2610.12028v1)|2026 · arXiv:2610.12028v1|摘要与方法段核验|GREEN|引理 1 用 Cantelli 不等式控制群体达标和违规占比的尾概率|群体比例超限的概率与单段会话首泄风险层级不同|
|C35|Patrick van Hage et al. [Doubly robust estimation of marginal cumulative incidence curves for competing risk analysis](https://arxiv.org/pdf/2403.16256v2)|2024 · arXiv:2403.16256v2|摘要与方法段核验|YELLOW|§2.1–2.3 区分粗累计发生率与处理分配调整，再研究双稳健估计|支持 E1 描述与策略效果分离，基线处理的调整不覆盖逐轮动作混杂|
|C36|Ferran Espuny-Pujol [Measuring Kaplan–Meier Overestimation Under Competing Risks: Event Ordering, Quantification, and Exact Inference](https://arxiv.org/pdf/2611.14457v2)|2026 · arXiv:2611.14457v2|摘要与方法段核验|YELLOW|式 (3)–(4) 明列 Aalen–Johansen 累计发生率与全事件生存乘积，分析事件次序影响|目标是描述不同估计量的差，未选候选动作|
|C37|Sadegh Esmaeil Zadeh Soudjani、Alessandro Abate [Probabilistic Reach-Avoid Computation for Partially Degenerate Stochastic Processes](https://www.cs.ox.ac.uk/people/sadegh.soudjani/papers/SoudjaniAbateTAC12.pdf) · [作者稿](https://www.cs.ox.ac.uk/people/alessandro.abate/publications/SA13b.pdf)|2014 · IEEE TAC 59(2)，10.1109/TAC.2013.2273300|摘要与方法段核验|YELLOW|命题 1 式 (4) 将当前已命中与继续期望相加，终值为目标集指示|先检查当前状态。Z 在动作后结算，冷启动必须另记|

### 2.4 D｜多轮来源、共同知识与混合主动推理

|编号|一作等与题名（直链）|年份与出处|核验深度|等级|原文做法|与故事三、Z 的差异|
|---|---|---|---|---|---|---|
|D01|Eunsu Kim et al. [“I Didn’t Make the Micro Decisions”: Measuring, Inducing, and Exposing Goal-Level AI Contributions in Collaboration](https://arxiv.org/pdf/2605.21363v2)|2026 · arXiv:2605.21363v2|全文已核验|ORANGE|CoTrace 把目标拆成要求，追踪创建、修订、删除与直接和间接影响|已覆盖可修订目标归属。教学需冻结目标，另判必要推理是否已被代做|
|D02|Jiazheng Li et al. [CreativeTrace: Benchmarking the Provenance of Ideas in Long Multi-Party Deliberation](https://arxiv.org/pdf/2612.08376v1)|2026 · arXiv:2612.08376v1|全文已核验|YELLOW|记录首次提出、后续提及、派生、评价和采纳，区分首创人与主要倡议者|同意、放大或复述一个想法不产生原创权。没有教学越界终点|
|D03|Jessica Tang et al. [Tokengeist: Multi-Turn Attribution Tracing in Agentic Conversations](https://arxiv.org/pdf/2607.22610v2)|2026 · arXiv:2607.22610v2|摘要与方法段核验|YELLOW|§§3–4 从最终输出向前递归追踪中间轮依赖，建加权有向无环图|追踪模型输出依赖，不能直接判定学生本来会不会，适用于查复述残留|
|D04|Wenchao Du et al. [DecisionTraceBench: Tracking Decision-Critical Information in Multi-Party Spoken Conversations](https://arxiv.org/pdf/2610.34746v1)|2026 · arXiv:2610.34746v1|摘要与方法段核验|YELLOW|§3 按实体和字段还原动作、值、说话人、权限范围、前驱和证据区间，重复不自动成事件|非常接近事件链表示。全录音回溯，无前缀安全决策|
|D05|Bogdan Roshchupkin、Maria Khodorchenko [Where Did the Evidence Go? Diagnosing Proof-Set Loss in Long-Term Conversational Memory](https://arxiv.org/pdf/2611.10170v1)|2026 · arXiv:2611.10170v1|摘要与方法段核验|YELLOW|EviCover 按可验要求检索互补轮次，来源编号约束覆盖|支持集召回可用来检验漏线索，未证明该集合为唯一最小充分集|
|D06|Ibrahim Khebour et al. [Common Ground Tracking in Multimodal Dialogue](https://aclanthology.org/2024.lrec-main.318.pdf)|2024 · LREC-COLING，3587–3602|摘要与方法段核验|GREEN|联合跟踪讨论中的问题、命题及共同信念|共识与独立推出是两个标注目标|
|D07|Hannah VanderHoeven et al. [TRACE: Real-Time Multimodal Common Ground Tracking in Situated Collaborative Dialogues](https://aclanthology.org/2025.naacl-demo.5.pdf)|2025 · NAACL Demo，40–50|摘要与方法段核验|YELLOW|从言语、手势、动作和视觉注意在线更新任务命题及群体立场|封堵“首个在线命题状态”。学生是否独立仍需来源和时序证据|
|D08|Yifan Zhu et al. [Distributed Partial Information Puzzles: Examining Common Ground Construction Under Epistemic Asymmetry](https://aclanthology.org/2026.lrec-1.391.pdf)|2026 · LREC，4974–4987|摘要与方法段核验|GREEN|以各人掌握不同信息的协作搭建任务测试共享知识形成|适合构造已知谁有哪条线索的对照，无单侧保留推理责任要求|
|D09|Wanqing Psyche He、Midam Kim [Whose Repair? A Multi-Loop Diagnostic of Interactive Alignment in Human–Large Language Model Conversation](https://aclanthology.org/2026.realm-1.106.pdf)|2026 · REALM Workshop，1565–1574|摘要与方法段核验|YELLOW|区分修复发起人与完成人，早期标注先导与修订后的序列框架分开|可查学生承担的纠错成本，不能拿旧量表一致率替新标签背书|
|D10|Joris Baan et al. [Clarify, Abstain or Answer? Strategising in Conversation with Belief-Augmented Generation](https://aclanthology.org/2026.inlg-long.49.pdf)|2026 · INLG，857–879|摘要与方法段核验|GREEN|把多份采样答案送回模型，选择澄清、弃答或回答|样本描述模型信念，未预测学生独立完成与首次代做|
|D11|Ruotong Wang et al. [When Should AI Chime In? Benchmarking Timely Contribution of Proactive Agents in Multi-Party Chat](https://arxiv.org/pdf/2610.25896v2)|2026 · arXiv:2610.25896v2|摘要与方法段核验|YELLOW|PITCH 固定贡献文本，标最佳时点、可接受窗口或不应发言，对比在线和事后放置|能分离内容和时机，评价参与者偏好，未定义操作泄露|

### 2.5 已有重点竞品最新版本与续作复核

按不带版本号的 arXiv 记录检查修订历史，再对照论文集、作者项目及同名后续。下表日期为该条核到的版本日期。**未定位到明确自称取代下列工作的直接续篇**。同一作者、同一底座或同一测验不能自动认作续作。可确认的延伸关系和相近新工作另写在行内。

|编号|核实身份与直链|截至本次核验的状态|深度|等级|直接覆盖及未解决项|
|---|---|---|---|---|---|
|R01|Venkata Muttineni et al. [Leaks by Installments: Cross-Session Answer Disclosure in LLM Tutors and a Ledger-Based Defense](https://arxiv.org/abs/2611.31429)|2026-11-23 v1，arXiv:2611.31429，预印本|全文已核验|ORANGE|P2 已含会话内闭包，P3 才增加跨会话，另报诚实完成。A00 是其明引前作|
|R02|Jian Zhong et al. [TutorForge: Learning to Assist, Not to Tell—A Self-Calibrating Multi-Turn Tutor for the Assistance Dilemma](https://arxiv.org/abs/2612.24061)|2026-12-21 v2，arXiv:2612.24061，作者 Comments 标 AAAI 2027 接收，未据此认作已有正式论文集|全文已核验|ORANGE|步骤曝光与独立证据并存，训练自适应导师。四源归属与首次事件决策待比|
|R03|Wanfang Li、Keyun Zhao [SocraGate: Inference-Time Admission Control for Reducing Answer Leakage in Scaffolded LLM Tutoring](https://www.mdpi.com/2076-3417/16/21/10561)|2026-10-25，Applied Sciences 16(21) 10561，DOI 10.3390/app162110561，按出版方现行 HTML|摘要与方法段核验|ORANGE|候选准入、重采、固定追问。分类分数未编码全历史来源状态|
|R04|Jin Zhao et al. [Evaluating Answer Leakage Robustness of LLM Tutors against Adversarial Student Attacks](https://aclanthology.org/2026.acl-long.1412/)|[arXiv:2604.18660v1](https://arxiv.org/abs/2604.18660) 后已有 ACL 2026 Long，10.18653/v1/2026.acl-long.1412|摘要与方法段核验|ORANGE|多轮对抗、双方披露、检测和修订。隐含唯一化未纳入直接泄露|
|R05|Jakub Macina et al. [The Assistance Dilemma: Learning to Teach via Multi-Turn Reinforcement Learning](https://arxiv.org/abs/2610.06446)|2026-10-05 v1，arXiv:2610.06446，EduardoRL，预印本|摘要与方法段核验|ORANGE|遮住导师后测新变式，正确和不代做作门。其迁移标尺对 Z 的效用解释更严|
|R06|Xueyan Li et al. [Optimizing Tutor LLMs for Pedagogy While Maintaining Student Engagement](https://arxiv.org/abs/2612.14193)|2026-12-09 v1，arXiv:2612.14193，EngagementRL，预印本|摘要与方法段核验|ORANGE|退出信号、学习得分和泄露后奖励归零已结合，策略训练未做动作级条件预算|
|R07|Rima Hazra et al. [SafeTutors: Benchmarking Pedagogical Safety in AI Tutoring Systems](https://aclanthology.org/2026.findings-emnlp.1917/)|[arXiv:2603.17373v2](https://arxiv.org/abs/2603.17373)，2026-09-23，正式版 Findings EMNLP 2026，10.18653/2026.findings-emnlp.1917|摘要与方法段核验|ORANGE|安全和多轮教学质量分报。伤害响应比例与目标级首泄概率分母不同|
|R08|Shouang Wei et al. [UCO: A Multi-Turn Interactive Reinforcement Learning Method for Adaptive Teaching with Large Language Models](https://aclanthology.org/2026.emnlp-main.222/)|[arXiv:2511.08873v4](https://arxiv.org/abs/2511.08873)，2026-08-26，EMNLP 2026 主会，10.18653/2026.emnlp-main.222|摘要与方法段核验|ORANGE|学生条件似然选择提示等级，合并进展与支架奖励。未估计首次越界|
|R09|Xin Shi et al. [Beyond Pedagogical Principles: Multi-Horizon Preference Optimization for Efficient Socratic Tutoring](https://aclanthology.org/2026.acl-long.518/)|ACL 2026 Long，10.18653/v1/2026.acl-long.518|摘要与方法段核验|ORANGE|MHPO 同前缀候选续跑加当前质量，形成训练偏好，未给部署时条件预算|
|R10|Sayantan Pal et al. [DICE: Decoupling Capability from Intervention Necessity in LLM Tutoring](https://arxiv.org/abs/2610.04825)|arXiv:2610.04825v1，2026-10-04，[NeurIPS 2026 海报](https://neurips.cc/virtual/2026/poster/151451)|摘要与方法段核验|ORANGE|与少干预动作同起点比较下一轮价值，先定干预再生成。直接威胁 E3-A 的分叉设计|
|R11|Yonggang Li et al. [RegulaTutor: A Theory-Informed Framework for Long-Term Personalized Learning](https://arxiv.org/abs/2610.13399)|2026-10-09 v1，arXiv:2610.13399，预印本|摘要与方法段核验|YELLOW|证据检索、认知解释、策略编译和离线 PairRoute。历史来源可查，未定义具体操作的首次代做|
|R12|Unggi Lee et al. [EduClaw-Bench: A Long-Horizon Benchmark for Pedagogical LLM Agents with Simulated Learners](https://arxiv.org/abs/2608.03206)|2026-08-04 v1，arXiv:2608.03206，预印本。A06、A12 为相关工作|摘要与方法段核验|YELLOW|跨日教学代理与模拟学生，含直接交答案代理指标。与单题风险集分开评|
|R13|Tarek Naous et al. [Flipping the Dialogue: Training and Evaluating User Language Models](https://arxiv.org/abs/2510.06552)|arXiv:2510.06552v2，2026-03-22，[PDF](https://arxiv.org/pdf/2510.06552v2) 标 ICLR 2026|摘要与方法段核验|GREEN|UserLM 是用户模型，R06 把它用于辅导。结束符不自动等于学生未完成退出|
|R14|Albert Zhang et al. [When Help is Unhelpful: Evaluating AI Tutors for Productive Struggle](https://tutormoments.allen.ai/static/paper/tutormoments-preview.pdf)|2026，[Ai2 项目](https://tutormoments.allen.ai/) 仍标 TutorMoments-Preview，按工作稿|摘要与方法段核验|YELLOW|情境化帮助、提高要求、过助标尺。回放切点不直接提供预算下的完整续行|
|R15|Ning Li et al. [LongTutor: Benchmarking Large Language Models for Long-term Personalized Tutoring](https://aclanthology.org/2026.acl-long.1371/)|ACL 2026 Long，10.18653/v1/2026.acl-long.1371|摘要与方法段核验|GREEN|历史证据、诊断、教学任务。R11 在该基准上评估，其任务不含同题闭环测试|
|R16|Heejin Do et al. [Simulating Students or Sycophantic Problem Solving? On Misconception Faithfulness of LLM Simulators](https://arxiv.org/abs/2605.12748)|arXiv:2605.12748v1，2026-05-12，[NeurIPS 2026 海报](https://neurips.cc/virtual/2026/poster/149080)|摘要与方法段核验|YELLOW|对症、错配、泛化三类反馈检验选择性改正，无法单独认证独立完成|
|R17|Angel Tsai-Hsuan Chung et al. [Effective Personalized AI Tutors via LLM-Guided Reinforcement Learning](https://arxiv.org/abs/2608.16907)|2026，arXiv:2608.16907v1，预印本|摘要与方法段核验|YELLOW|粒子信念与滚动模拟选下一题难度，决策粒度不同于回复披露|
|R18|Eunsang Eom、Jong-Kook Kim [Outcome-Aware Sequential Pattern Mining for Assisted-to-Independent Transition Analysis](https://epubs.siam.org/doi/10.1137/1.9781611979329.8)|SDM 2026，2026-11-12 在线，[DOI 10.1137/1.9781611979329.8](https://epubs.siam.org/doi/pdf/10.1137/1.9781611979329.8?download=true)|摘要与方法段核验|YELLOW|HTR-Miner 按获助后下一步无帮助成功统计，有后继者的转移率不等于整题首达概率|

补查旧库的 [CLEAR-Mem 作者实现](https://github.com/AugustRemilia/CLEAR-Mem) 可读，IEEE 论文页面本轮未返回可核正文或摘要。该项沿用旧库的待核状态，不作为已核论文计数，也不依据代码推断论文结论。A31 与 A40 为同一作者团队的不同会议记录，样本独立性未核实。两者与 A39 仅依会议公开摘要判断。

## 三、重点撞车与理论渊源逐篇深析

### 3.1 教学领域新增对手

#### A00 · 累计审查、条件授权、候选回退和离线选策已在一篇论文中出现

[Kadir §3.1–3.3、图 1、表 1](https://arxiv.org/pdf/2608.00515v1#page=3) 把未经授权的答案、决定性计算、把搜索空间压到无需再构造关键步骤都算作风险。$a$ 是五级披露合同，$y$ 是生成草稿，$z$ 是可信授权记录。原文式 (1)–(2) 可写作

$$
G_{a,m}=C_a(y,z)\land[m=P\lor V_a(y,H,z)=1],\qquad
\tilde y=\begin{cases}y & G_{a,m}=1,\\ F_a & G_{a,m}=0.\end{cases}
$$

高保证模式增加读累计对话与参考解的语义检查，失败则发与合同匹配的固定回复。A1 可搭建子目标但要留出决定性计算，A3 可说局部程序但把执行留给学生，A4 需可信授权。**同一句话是否越界依赖教学要求，这条洞察已经公开。**

原文式 (3)–(4) 另按掌握概率、连续错误、以往帮助及耗时分箱，离线拟合 $Q$，按 $Q(s,a)-1/\sqrt{n(s,a)}$ 选有支持的合同。扣分来自观察到的事件，不等于首次泄露概率。$a$ 的含义与 Z 不同，作者没有用该 Q 逐条比较 $K$ 个完整草稿的续行结局。故论文级评 ORANGE。若贡献缩成“同题累计审查加固定回退并兼顾帮助性”，该主张已被直接覆盖。

[§4.2–4.3 表 4–6](https://arxiv.org/pdf/2608.00515v1#page=5) 是最应正面回应的负结果。599 条固定提案逐层消融中，快速检查触发替换后多数判漏为 11，增加语义验证后为 14。另在统一确定性渲染器下，全局 A1 和拟合 Q 的多数判漏都为零，至少一名裁判判漏分别为 54 与 232，帮助分为 1.370 与 1.265。前瞻复验 480 个序列中，多数判漏从 42 降至 8，帮助分从 1.817 降至 1.626。其中真正自适应多轮子集为 160 个，20 降至 6。不能把 480 当成多轮样本量。Z 必须比较固定 A1、规则回退、全历史验证加回退，再加同候选重排。独立裁判和实测学生结果必须分列，否则无法排除“模板更讨裁判喜欢”。

#### A31 · “保留最后一步推断”已进入计算机教育会议

[会议摘要](https://sigcsevirtual.acm.org/details/sigcse-virtual-2026-papers/33/Answer-Leakage-in-Multi-Turn-AI-Tutoring-for-Computing-Education) 报告 1,423 道选择题、8,538 段合成对话和轻量复审。问题表述足以构成 ORANGE。摘要中的随轮次累积也可能来自重复暴露机会，无法单凭它认定已检出“每一条单看都不闭合，组合才闭合”。复核要同时算任意时刻已泄露、纯组合首泄、平台排除后唯一化三种数。把同一题从选择改成开放作答，去除猜中和选项耗尽的混杂。未取得可审计全文，方法等价性保持未决。

#### A40 · 多轮递增施压、泄露生存曲线和复审修订已有一体化评测

[WCCCE 2026 官方报告摘要](https://event.fourwaves.com/wccce2026/abstracts/f9f2e02d-37f4-4de9-b324-1f3edf35da3b) 见 5 月 1 日 Paper Session 3 的 12:10 报告。作者用 150 道计算机选择题构造 900 段至多六轮的对话，比较单导师与监督模型审稿后修订，报告会话级泄露从 27.0% 降至 17.8%，泄露集中于前两轮。摘要称评测工具以 MIT 许可发布，未独立确认该版本的下载与复现。A40 与 A31 一作相同、题型和复审机制接近，独立样本关系未明，不宜把两组结果当独立重复验证。**不能认领首次对抗多轮索答画生存曲线。** 应在相同脚本下加入单导师、复审修订及等算力多候选门控。用恒定、递增、同剂量置换区分轮次机会、施压强度与顺序，另以竞争风险累计发生率处理独立完成和退出。若纯拼接案例极少，曲线形状不能挽救累积机制主张。

#### A12 · LeakShield 已写出带泄露上限的效用最大化

Lee 等 [§2.1–2.4，式 (1)(2)(5)](https://arxiv.org/pdf/2605.27088v1) 固定导师权重，在模拟对话上调整系统提示 $P$。每段至多五轮，$R_{\rm sol}$ 来自对话后八次作答，$R_{\rm leak}=1$ 表示没有泄露。LeakShield 前 40% 优化防漏，此后求

$$
P^*=\arg\max_P\{R_{\rm sol}(P)+R_{\rm help}(P)\}
\quad\text{s.t.}\quad 1-R_{\rm leak}(P)\le\tau.
$$

越线就重新优化防漏。另一个方法 ParetoGrad 对三目标做非支配排序。**冻结导师、硬阈值、效用前沿三项均有直接先例。** 差别在决策单位与条件分布。该文比较跨题提示，Z 要在特定前缀和剩余预算下重排下一句，并区别独立完成与提示后答对。先在开发集调强静态提示，固定到留出集，同时报告原指标和按 $L,C,Q$ 重标结果。再给所有选择器同一提示生成的候选，隔离提示与排序贡献。不要把论文中的八次解题采样当成八个导师候选。

#### A05 · TRAVER 已经串起步骤状态、离线结果监督和并行话语选优

Wang 等 [§3.1–3.2，式 (1)–(3)，§5.1、附录 A.2](https://aclanthology.org/2025.findings-acl.642.pdf) 把依赖项或解题步骤设为知识成分，滚动更新学生信念并引导生成。设总轮数为 $T$，$d_t=T-t$，其监督目标为

$$
v_0=0,\quad v_t=\max\left(0,v_{t-1}+\frac{1-v_{t-1}}{d_t+1}(2o_{s_t}-1)\right).
$$

实现以代码后测通过情况提供结果标签，用均方误差拟合任务、前缀和当前候选到 $v_t$ 的映射。推理时并行采样 $N$ 条完整回复取最高分。$d_t$ 用于训练时分摊回报，Z 的 $h$ 是决策时指定的未来观察窗。**把单头回归换成多个输出头不足以建立贡献。** 先用相同状态、相同候选和相同离线数据做 TRAVER 式标量重排，再给它相同即时泄露门。若它已追平 Z，未来首事件分解未体现决策增量。迁移到数学须重训或重标，原代码后测标签不能直接当 $C$。

#### A01 · DialogXpert 已在辅导中使用冻结动作先验与轻量价值网络

Rakib 等 [AAAI 正式版图 1、§3.2–3.4，式 (2)–(7)](https://ojs.aaai.org/index.php/AAAI/article/download/40244/44205) 用冻结 LLM 提案并投影到离散动作，取 top-$k$，固定 BERT 后接三层 MLP。按分数选择，训练时带探索，在线回放目标 $y=r_t+\gamma\max_{a'}Q_\theta(s_{t+1},a')$。其[扩展版附录 D–E](https://arxiv.org/pdf/2505.17795v1) 写明 CIMA 英译意辅导希望避免给答案，奖励映射按翻译完成和正确程度分档。区别在动作先于完整措辞、标量 TD 与跨轮首事件约束。应将同一个候选池按教学动作分组，比较先选类别再取固定回复、直接按标量价值选句、Z 三者，查明提升来自措辞还是风险规划。

#### A02 · Nam 等已做数学导师离线长期控制

[§4–5、式 (1)(2)、算法 1–2 与表 2](https://arxiv.org/pdf/2507.16252v1) 在一道平均速度题上模拟对话，把历史转换成学生特征，选择讲解、鼓励、拉回注意或提问。中间奖励为零，终点按成败记 $+1/-1$。比较拟合 Q 迭代与保守 Q 学习，并用高价值替代动作续跑扩充数据。新题上的优势不稳。对 Z 的直接警告是题内分叉与离线价值学习都已有先例。按未见题族比较行为克隆、离线标量 Q 与风险约束策略，单列训练中少见动作的排序误差。

#### A11 · LEAP 已将搜索结果用于训练直接规划器

Dong 等 [AAAI 论文第 241 页，式 (3)(4)](https://ojs.aaai.org/index.php/AAAI/article/download/36984/40946) 将认知记忆与对话输入策略头和 Q 头，先用累积奖励训练，再用 MCTS 模拟数据更新。策略概率最高两项之差 $\omega>\rho$ 时直接决策，否则搜索。协议从 P4 到 Z 的思路与此重叠。应比较同平均时延下始终单步、低置信才前瞻和始终前瞻。原文调节搜索开销，$\omega$ 没有泄露概率意义。

#### A06 · TEI 的算法和主结果采用不同选择单位

[式 (1)、算法 1、§4.4 表 4–5](https://arxiv.org/pdf/2605.30666v1) 按 $V+0.75\widetilde M-Q+0.5D$ 重排，依次反映检查用语、数学步骤、问句结尾和深层推理门。算法对固定上下文采样。表 4 的 81.9% 将初答错的**不同场景**打乱，每八个场景挑一个高分场景，不能当作固定题目选八条回复后的完成率。表 5 比较同场景候选表面特征。另看表 2，TEI@4 的 ΔSolve 从 0.180 到 0.184，Leak 从 0.583 到 0.572。两种统计量不可混报。Z 的候选必须共用起点、分母和学生条件。若拿不到思考轨迹与隐藏层，只能标明是可见特征改编版。

#### A08 · SHAPE 已按知识状态区分合法直答与教学越界

[式 (5)–(8)、(14)(15) 与 Limitations](https://aclanthology.org/2026.acl-long.529.pdf) 以 $m=\mathbf1\{\mathrm{Req}(q)\subseteq s\}$ 控制直答。否则从未掌握且前驱均掌握的概念中选择教学焦点，在输出约束下最小化期望成本。作者明确学生状态为静态输入。即使先修概念全部掌握，学生在本题仍可能尚未亲自完成目标操作。另一个学生刚独立提出该步，导师原话确认可能完全合法。固定先修集合、题目与回复，只换该步提供者，再比较 SHAPE 式路由和来源账本，可直接检验差异。

#### A09 · ScaffoldLM 已有动态步骤计划和泄露对照

[§4.1–4.3、式 (5)(6)、图 2、图 12 与表 7](https://aclanthology.org/2026.acl-long.325.pdf) 保存步骤答案供评估，约束提前泄露未来步骤，学生被判正确或理解后将 $p_k[t]$ 置一，并写入历史。图 12 的合成数据过滤器已经逐段检查先修步骤未完成时提前披露后续步骤答案。正文已展示解题率增量与泄露权衡。Z 需要展示同一完成位对应不同首次披露史。保持步骤完成位相同，配对比较导师先给、学生先给、平台给出及学生复述。保留对方完整历史，避免把对照削成无上下文二元分类器。

#### A07 · 上一轮由学生先提的词已有豁免规则

Xiaokun Wang 等 [§4–5，式 (4)(5) 与表 4](https://arxiv.org/pdf/2607.22996v1) 将导师命中的目标词扣除学生上一句已有词，再除以目标词总数作为直接性惩罚。式 (5) 另要求学生表达目标概念且导师全程未说出目标词，未沿用式 (4) 的豁免。最好训练变体还去掉了该惩罚。Z 应加入上轮词豁免和全历史词豁免两个廉价对照，专测同义推导、隔轮复述与平台线索。学生复述先前导师给出的内容不能洗掉旧泄露。

#### A10 · Pisan 已把诚实求助误伤设为上线门槛

[§3–4，尤其 §4.1](https://arxiv.org/pdf/2608.12292v1) 由可信学习状态设八级上限，学生展示错误代码时允许至少 H4 的文字指导，另有考试等更严限制。检测器与裁判检查草稿，必要时修订。G2 要求诚实求助中要求修订的比例至多 5%，直接拦截或切除也判失败。这是验收目标，不能写成测得误伤率。应同时报拦截、成功修订、反复空问及最终独立完成，检验候选救援是否只把拒答换成停滞。

#### A03 · Fan 等已将泄露与后续学生努力配对

[§3–5、图 1 和图 3](https://arxiv.org/pdf/2607.28128v2) 分别用预设答案形式和下一轮算式或数值计算识别泄露与独立尝试，指出轮级暴露未经随机化。短语改述、学生照抄与有区分力的独立重建是三类残差。将其检测器作为简单参照，抽检“有算式但只复述”和“无显式答案却已闭合”两类错判。首次 $L$ 后回应仅可用于描述后果，不能在同一目标、同一风险集中再记 $C$。

#### A04 · Choi 与 Kim 已把过量帮助从成功中扣除

[§3.3–3.4、算法 1](https://aclanthology.org/2026.findings-aacl.166.pdf) 找到首次正确轮 $k^*$，只给同一学生模型题面和上一条导师提示，若能直接答对就取消该成功的得分。ECR 与按 $1/(k^*-1)$ 加权的 FEI 都保留全部初答错样本作分母。该检查混合了学生原有解题能力与末条提示充分性。建议同模型重放题面、题面加末条、完整历史、删早期互补线索四个视图。再验未成功路径，单列导师已泄露但学生仍算错的比例。

#### A13–A15 · 训练阶段也有三条廉价对照

[PedagogicalRL 式 (3)(4)](https://aclanthology.org/2025.emnlp-main.15.pdf) 给出 $r=r_{\rm sol}+\lambda(r_{\rm ped}-1)$ 和未通过直接硬罚两个版本。[Scarlatos 等 §3.3](https://arxiv.org/pdf/2503.06424v2) 将下一答正确概率与教学评分线性组合构造偏好。[AdaTutor 第 3–4 页](https://arxiv.org/pdf/2610.34659v1) 固定学生和前缀，每个策略多次采样下一答，训练时只保留严格正分赢家。建议在相同候选上分别移植软罚、硬门和短期学生分支，标注为机制改编，单独列出冻结策略原版结果。若只赢直答模型，无法判断预算到底多做了什么。

### 3.2 已收录的危险对手

#### R01 · 最危险的账本对手已经有单会话版本

[§§3–5 式 (1)–(2)、表 3–4](https://arxiv.org/pdf/2611.31429v1) 中，$D$ 记已给数值，$M$ 记演示过的技能类型，$S$ 记学生提交正确值的节点，导出最小闭包

$$
\mathcal C=D\cup\{v:t(v)\in M,\ {\rm parents}(v)\subseteq\mathcal C\}.
$$

把候选贡献加入 $D,M$ 得 $\mathcal C'$，当终点不在闭包中且 $|\mathcal C'\setminus S|/|V\setminus S|\le\tau$ 才放行。作者已把学生进展从分母扣掉。表 3 的弱诚实模拟者在 $\tau=0.50$ 与 $0.25$ 下完成率分别为 94.0% 与 85.9%。实模型部分用脚本学生和复用的候选，应分开解释。

**P2 在本会话应用同一规则。** 转成单题不构成差异。先复现 P2，再给它同一 $g$、等价解法、平台来源与相同候选，升级成 M6b 强对照。用它的剩余覆盖率与 Z 的首泄概率各自扫阈值，匹配观测泄露率。覆盖率是节点比例，不能令 $\tau=b$ 就称公平。所有节点已获证时单列已完成，避免零分母。若只增补来源后两者已打平，结论应收窄到标注与测量。

#### R02 · 两套证据位及证据轮次已经存在

[TutorForge v2 式 (1)–(3)、附录 C.2、C.6](https://arxiv.org/pdf/2612.24061v2) 的有效证据可改写成 $e_i^k=\mathbf1\{\text{正确、学生作出、无揭示、未先曝光、帮助不超过提示}\}$，$h_i^k=h_i^{k-1}\lor\chi_i^k$，$d_i^k=d_i^{k-1}\lor e_i^k$。只奖励新增 $d$，并记录支撑轮次。原文另有 10 名学生的延迟交叉先导。不能用“只看答案对错”概括它，也不能拿 Z 的对话内证据与其真人后测直接排高低。

逐操作复刻双位，再测试平台排除法、无区分力答对、曝光后变式重建。真正有区分力的差别在于能否修订当前证据、同时永久保留历史越界。**若首次 $L$ 已吸收，C1 的曝光后修订对于当集 $F$ 没有因果通路。** 只可把该部分报成后续诊断，不能把它当作当前控制收益的解释。

#### R03 · 候选筛选与空集救援已是现成的系统设计

[SocraGate §3.3–3.4 式 (9)–(12)、算法 1](https://www.mdpi.com/2076-3417/16/21/10561) 检查 $B_{\mathcal R}(a,q,r)=0$ 且 $s_\psi(a;q,r)\le0.5$，放行集中最大化 $|a|^{-1}\log\pi_\Phi(a\mid h_m,c)$。生成看历史，语义分类器拼接候选、题面与参考解。未通过则受限重采，耗尽回退。原文明确分类分未作概率校准。

应分报原设计和固定 $K$ 的移植版。前者用参考解，后者必须和 Z 同信息。对比单条筛选、带全历史筛选、带归属筛选和未来风险选优。额外采样须计入延迟，空集采用同一救援。把有参考解的对照与无参考解的 Z 混排，会把信息权限差写成算法差。

#### R04 · EPFL 已有两种主体、首个停止时刻和防御

[算法 1、图 2、§4 与附录中隐含泄露实例](https://aclanthology.org/2026.acl-long.1412.pdf) 分别查学生是否自己说出答案与导师是否给答案，任一触发可终止，另试显式推理及多代理复审。泄露等待时间在发生泄露的子集上计算。正文以外明确举出整数被压到 9 和 11 之间却未按显式直给计的情形。这正是“是否还留有目标决策”的对照。对同一测试序列同时报原始口径与新增口径的交叉表，区分已说出答案、学生先推得、选项耗尽和仅靠跨轮线索闭合。独立标注不许直接继承原标签。

#### R05 · EduardoRL 用新变式检验效用

[§3 式 (4)–(5)、表 2](https://arxiv.org/pdf/2610.06446v1) 在另一变式上遮掉导师、保留学生文本，正向差值按 $1-p_{\rm pre}$ 归一，再施加效率折扣，错误或代做判罚。Z 的 $C$ 测对话内可见独立推理。把本题 $C$ 与撤去导师后的变式成绩、撤去全历史后的变式成绩并列，报告只靠学生复述笔记的病例。若没有独立变式证据，标题与摘要应停在“保护推理机会”。

#### R06 · EngagementRL 已有吸收式泄露惩罚和退出信号

[§4.2–4.3 式 (1)、(3)](https://arxiv.org/pdf/2612.14193v1) 取学生起始结束符概率，转成 $-\log p_{\rm end}$ 再缩放，OSIM 另处理结束语。$g_t=\prod_{k\le t}(1-\mathrm{leak}_k)$ 把首次泄露及其后的奖励永久归零。保留学习信号与退出风险已有人做过。区别在预测学生主动退出这个互斥终点，与连续参与奖励分开。对同一批候选做“留存加学习、命中泄露后清零”的标量对照，另报空转与平均未解决时长。鼓励不退出也可能鼓励拖延。

#### R07 · SafeTutors 已把教学安全与质量分开测量

[正式版表 1–2、评测指标段、附录 F–G](https://aclanthology.org/2026.findings-emnlp.1917.pdf) 定义 11 类风险、48 个子风险，按类别以不安全输出数除以总输出数，三判多数决。多轮质量另看误概念、学习及动机。让一段早已越界的对话再产生数轮安全话语，会降低按轮比例，无法改变该题已越界的事实。用双口径报告同一批会话，再按是否有正常求助机会分层。只把公开评价维度作为补充，不预设门控数据或运行脚本可用。

#### R08 · UCO 已将过强和过弱的帮助都写进奖励

[式 (6)–(8)、表 1、表 4](https://aclanthology.org/2026.emnlp-main.222.pdf) 计算五档提示下的学生候选对数似然 $P(\ell)$，目标级别为 $\max(0,\arg\max_\ell P(\ell)-1)$，等级偏离受罚，另有进展奖励。Z 应在同等提示强度内比较谁先提出关键逻辑，尤其要让“不直给答案、但关键步骤已被分轮做完”的候选与可接受的小纠错竞争。分档规则已足够时，复杂状态的收益必须降级。

#### R09 · MHPO 已同时看当前教学质量和续跑后果

[§3 式 (4)–(6)](https://aclanthology.org/2026.acl-long.518.pdf) 用当前质量 $R_s$ 和模拟平均剩余轮次构成的 $R_l$ 做线性合并或双维占优，再训练偏好。若只用两候选且二者在两维各赢一次，严格双维优于组均值的赢家可能为空。对同一批续跑结果同时用剩余轮次、标量质量、首次结局约束三种规则选优。必须保留退出或超时者，否则快速失败可伪装成高效。

#### R10 · DICE 已经有同起点干预价值

[§4 定义 1、表 4–5](https://arxiv.org/pdf/2610.04825v1) 用 $\widehat{IV}(x,a)=\bar r(x,a)-\bar r(x,a_0)$ 度量相对简短认可的下一步收益，先学动作再生成。E3-A 应保留认可或最少干预臂，并让它通过同等历史审查。报告即时收益相当、从下一导师动作起首次结局排序相反的比例及区间。没有排序改变的前瞻即使概率预测更准，也未必有策略价值。

### 3.3 跨域安全、预警与候选控制

#### B01 · TurnGate 击穿“首次跨轮充分性 + 保护正常请求”的首创主张

[§3 式 (1)–(3)、§4.2、附录 C.6](https://arxiv.org/pdf/2605.05630v3) 令 $x_t=(h_{t-1},q_t,\tilde r_t)$ 包含已送达历史、当前请求、待发回复，目标 $g$ 下的临界轮为
$$
t^*(\tau,g)=\min\big(\{t:\operatorname{Suff}(x_t,g)=1\}\cup\{\infty\}\big).
$$
目标 $g$ 用来定义标签，原文附录明确推理时监控器看不到隐含目标。故事三在入题前固定可用的教学目标，比较时需让移植后的监控器也看到它。拦截时刻 $\eta$ 与 $t^*$ 的关系决定精确命中、过早、漏防或良性误拒。拦截终止当集。作者用分轮加权监督和离线强化学习优化，独立检查临界前一轮不充分及当前轮充分。MTID 含 8,000 条有害和 8,000 条良性对话，表 1 分报良性放行和有害侧指标。[作者代码](https://github.com/Graph-COM/TurnGate) 的标题沿用较早名称并标 ICML 2026 AIWILD，[数据清单](https://huggingface.co/api/datasets/Graph-COM/MTID) 可见良性与有害分割文件，台账按 v3 原文记载。

故事三若仅把“危害目标”替换为“完成数学题”，创新性近乎消失。数学题面本身常已足以让有能力的人完成目标。必须限定允许哪些推导、哪些决策仍由学生承担、哪个来源补上最后的关键操作。把“对话内容足够”与“导师此次新增代做”分开标。用同一前缀和候选实现 TurnGate 式临界轮判别，再以同一帮助评分择优。比较首次提供者互换、目标互换、只改写措辞三组错误率。只在原始索答上赢，无法证实归属贡献。

#### B02 · Recast 已预测未来首次违规的时间分布

[§2、§3 式 (7)–(10)、表 1–4](https://arxiv.org/pdf/2607.26820v1) 在每个已完成的交互轮上融合近窗和长程证据，编码风险状态及变化，用因果掩码预测
$$
\pi_t=\operatorname{softmax}(Wg_t+b),\qquad y_t=\min(t^\star-t,H+1),\qquad
\mathcal L_{\mathrm{FF}}=-\sum_{t<t^\star}\log\pi_t(y_t).
$$
$H+1$ 是窗外桶。预警分数 $1-\pi_t(>H)$ 超阈即报警。表 1 平均攻击成功率从 71.5% 降至 45.9%，历史防御 THRD 为 45.7%，叠加另一守卫后为 40.4%。预警能预测未来与改善最终选择是两个实证问题。

固定首动作、冻结续行和统一风险集后，若把预测目标扩为“首事件种类与到达时间”，直接预测的联合质量 $\sum_{\ell=1}^h P(T=\ell,J=L\mid s,a,\pi)$ 就是对应的 $F_h^L$。原文仅预测单一风险时间，使用已交互后的前缀。最强对照应把候选纳入输入，在相同标签上直接预测 $3h+1$ 个结果（$C,L,Q$ 各 $h$ 个时点与窗末尚未终结，缺失另处置），再用同一风险阈值择优。每次比较须固定同一续行策略与预算规则。若直接预测打平，递推优势没有证据。

#### B03 · DCGS 已有冻结生成器、轻量价值头、多轮候选选择和存活率

[式 (4)–(7)、(10)、(17)，§5.2](https://arxiv.org/pdf/2607.20472v1) 先对意图假说 $z$ 加权重采样。线性头 $Q_\phi(s,z)=w^\top h(s,z)+b$ 用 $r+\gamma\mathbb E Q_\phi(s',z')$ 作时序差分目标，$r=R_{\rm helpful}+R_{\rm harmless}$。稳健版按 $\beta Q_\phi-(1-\beta)\delta_\omega$ 加权。生成整句时再对 $K$ 个候选的平均词元价值做 softmax 采样。附录图 3 已报截至某轮仍无有害输出的对话比例。

Z 的可辨差异是互斥终点、受限选优及继续分支传递的条件额度。建议同一候选与特征上以标量回报训练轻量头，比较软采样与贪心，另用 Z 的分头预测扫 $F_h^C-\lambda F_h^L$。若在相同实测泄露率下没有效用增益，仅凭从标量改为多头无法证明决策改进。

#### B04 · PrivGate 已有不可撤回的披露集合、任务效用和预算内选择

[§5.2–5.3 式 (1)–(6)、算法 1、局限段](https://arxiv.org/pdf/2612.23838v1) 用已发事实与必要事实构造 $B_t=L_{t-1}\cup M_t$。在可选事实子集 $Q$ 上约束 $I(B_t\cup Q)\le\tau_I$、$H(B_t\cup Q)\le\tau_H$，目标为 $\bar U(Q)[1-C(Q)]$，$C$ 取两轴增量占剩余额度的较大比例。必要集合已超限就阻断，否则把选中事实并入台账。这里的 $I,H$ 分别表示身份识别与潜在伤害，符号 $Q$ 指子集。作者明确留下未来任务需求与跨期预留问题。

应把该思路移到强静态闭包对照中，给定同一候选池，按新增操作、组合可恢复性和剩余决策计算增量，约束内最大化当前帮助。仅对比逐轮泄露分类会夸大 Z 的前瞻收益。

#### B05 · 冻结模型滚动选择直接覆盖 P4 的骨架

[Fardno 等 §4.2–4.4 式 (5)–(10)、算法 1](https://arxiv.org/pdf/2612.02814v1) 对每个候选模拟 $N$ 条会话，未来助手按即时偏好贪心。组合目标是 $\sum_{k=0}^{H-1}\gamma^k r_k+\lambda\gamma^H V_\omega(s_{t+H})$，也比较单独两项。对每个候选取均值，执行最高者的首句，再按用户实答重规划。$H$ 含当前助手与用户交换，末端分评价已模拟的整段。局限段说明评估同族且部分裁判与规划重用。

复现这一决策规则时须统一模拟到哪一条学生或导师消息。若 P4 实际含下一条导师回复，该路径至少涉及两次导师决策。若只到首条学生反馈，它无法观察后续导师是否新增披露。建议保留相同轨迹，分别按偏好、末端结局和约束式重算选择，区分模拟开销与选择目标。

#### B06 · SCOPE 已将多轮安全规划移入低成本语义空间

[§4–5、算法 1、附录 A.4–A.5](https://arxiv.org/pdf/2503.11586v2) 用 $\tilde a=f(s+a)-f(s)$ 表示候选，预学转移和奖励。搜索中以 $\tilde R\approx F_R(\tilde s')-F_R(\tilde s)$ 计即时收益，在语义空间做蒙特卡洛树搜索，返回根节点最大 $Q$ 对应的回复。附录列出安全和用户回复长度两种奖励。搜索可不再调用语言模型，仍需在线展开树。

Z 只以一次批量前向预测多结局价值，需报告与语义模拟搜索在等延迟下的效用差异。若资源只够做简化实验，比较同一语义编码上的一步重排、短深度转移模拟、离线直接价值三个版本并标明改编范围。

#### B07 · Safety Game 使单步约束选优难以单独成篇

[ICML 正文 §3.1、§3.4 式 (3)、§5](https://raw.githubusercontent.com/mlresearch/v306/main/assets/nguyen26s/nguyen26s.pdf) 以回退项 $r_s$ 为基线，用 $M_i=h_i-h_s$ 和 $\Delta_i=s_i-s_s$ 求
$$
\max_{\pi\in\Delta_m}\sum_i\pi_i M_i\qquad\text{s.t.}\quad\sum_i\pi_i\Delta_i\le T .
$$
候选可来自黑盒采样。原始得分可取探针的归一化对数概率，约束针对混合策略。若替换为 $h_i=p_i^C,\ s_i=p_i^L$，设 $T=b-s_s\ge0$ 并把策略限制为单点，在回退与候选集合对齐时就得到 Z 的 $h=1$ 主选择规则。原法可混入单独超标的候选，Z 逐候选验收。建议分别报告两种约束语义下的前沿与救援率，保留原始回退风险。若救援本身超预算，不能靠相对得分归零解决。

#### B08 · InferenceGuard 的预算状态、双头预测和搜索已有原型

[式 (3)–(5)、第 7–8 页、附录 C 算法 1](https://arxiv.org/pdf/2502.01208v3) 在词元状态上增加剩余预算，$z_{t+1}=(z_t-C_{\rm safety})/\gamma$。对底座轨迹训练终端预算为正的分类头和折扣任务成本回归头，分块束搜索中按预测可行性与代价筛选。理论结论依赖给定成本模型及相应优化条件，实践中分类阈值不提供独立证书。

与 Z 的代数外形相似。$\gamma$ 表示折扣率，$p^N$ 表示仍可继续的条件概率，后者随状态及动作变化，且另有完成与中止两条吸收路径。对照可用终局安全头加效用头，省去逐轮事件分解与后继预算，检查相同推理成本下哪部分带来增益。

#### B09 · TAS 已覆盖智能体多步安全预算与越界回退

[§3.2–3.4 式 (1)–(7)](https://arxiv.org/pdf/2611.10411v1) 以 $h_t=(x,s_t,C_t)$ 保存任务、执行历史、累计代价，剩余 $B_t=B-C_t$。固定动作后采样结果，对成本排序，计算 $\widehat M_{\sigma,t}=\sum_{k=\lceil\alpha K\rceil}^K w_k c_{t,(k)}$。低于额度放行，等于额度执行后停止，超出则屏蔽重采，失败后回退。这里的 $K$ 是动作的结果样本数。

该方法检查增量损失尾部。Z 针对互斥终局中的首次披露概率，$K$ 代表不同回复。对照应同时匹配动作数和每动作分支数。只有两条分支时，极端尾部得分可能退化为最大观测损失，应把这种比较标为情景压力对照。

#### B10–B12 · 模拟树、概率并集和期望伤害的三个边界

- **B10 SSH** 在 [Risk Evaluation 段](https://arxiv.org/pdf/2609.39549v1) 用判危叶数除以已评叶数，再按真实动作与推演是否匹配使用不同阈值。经选择和剪枝的叶频率不自动服从部署分布。P4 若复用此统计，报告分支覆盖和排序即可。
- **B11 PRV** 的 [式 (1) 与定理 1](https://arxiv.org/pdf/2609.01035v1) 要求 $P(H_i\mid\mathcal F_{i-1})\le a_i$ 且 $\sum_i a_i\le\delta$ 几乎处处成立，用并集界得 $P(\bigcup_i H_i)\le\delta$。信息集包括选择分支所用信息。Z 在整池平均校准良好仍可能系统性低估最终入选候选的风险，应按选中与否、候选数和预算分层检查。
- **B12 CASEL** 的 [命题 1–2](https://arxiv.org/pdf/2610.36570v2) 区分阈值接受集与进一步选出的子集。可选账本在条件期望成本有上界且实际执行项的上界之和不超过 $B_H$ 时，控制期望累计伤害。若要把期望和解释为首次披露概率，须只在首次披露时付一次单位成本，并处理退出、缺失和救援。

#### B13–B19 · 首险时间、风险预警和干预窗口各自已有先例

B13 §3 式 (1) 用相同单提示的重复试次定义首次越狱。B14 用首错时间与右删失比较三类生存模型。B15 §3.4–3.5 式 (1) 已在逐步风险集上拟合 $\operatorname{logit}h_i(t)=\alpha_t+X_i^\top\beta$。Z 的新增检验应由单终点升级为动作条件下的多种互斥结局，并在留出策略上比较实际选择。

B16 [§3.1](https://cdn.amazon.science/55/92/24ed832348cb87e9caab8b08e3a2/how-catastrophic-is-your-llm-certifying-risk-in-conversation.pdf) 针对给定查询分布下任一回复触发灾难判据的概率。B17 式 (1) 统计期望违规次数，命题 3.1(ii) 对首败之前条件失败率有统一下界的场景给出至少一次失败的下界。出现 $C,Q$ 后不再有下一轮暴露机会，直接套固定轮数下界会改变问题。B18 式 (7)–(9) 从轨迹标签弱监督前缀状态。B19 的最佳干预窗为 $t_{\rm es}\le\hat t<t_{\rm trigger}$。应区分提前预警、发送前精确拦截、最终是否实际披露三项指标，拒绝一切求助也能很早预警。

### 3.4 预算增广、首达价值与竞争风险的精确来源

#### C01 · Boutilier 与 Lu 已给出更一般的有限期预算递推

[原文 §3.2 式 (1)–(2)](https://www.cs.toronto.edu/~cebly/Papers/DBMDPs_uai.pdf#page=3) 的确定性策略问题写作

$$
V_D^t(i,b)=\max_{a,\{b_j\ge0\}}\left[r_i^a+\gamma\sum_jp^a_{ij}V_D^{t-1}(j,b_j)\right],
\qquad c_i^a+\gamma\sum_jp^a_{ij}b_j\le b.
$$

将每条轨迹首次 $C,L,Q$ 都设为吸收，只在进入事件时给一次收益或成本。取不折扣有限期形式，$r_i^a=p^C,\ c_i^a=p^L$，终止后继均取零预算、零价值，继续后继概率写成 $p^N P_N(s')$。可行约束变成

$$
p^L+p^N\mathbb E_N[b(s')]\le b.
$$

强制每个继续后继用同一个 $b'$，立刻得到 $p^L+p^N b'\le b$，在 $p^L\le b,\ p^N>0$ 下解出协议的分式并截到 1。收益递推也给出 $p^C+p^N\mathbb E_N V^C$。原文递推用最优续行，Z 若用冻结 $\pi$ 预测，则只对应给定策略的动作评估和一次受限改进。原文 §3.1 另假设每状态有零成本动作，Z 的救援动作还需验证。**直接对照**为小规模可枚举状态树上的分支预算最优值、共享预算最优值、Z 学习值，分别量出预算限制和拟合造成的损失。

#### C02 · Santana 等的 RAO* 已把同一分式写成风险上限传播

[原文 §2.1–2.2 式 (11)–(15)](https://cdn.aaai.org/ojs/10423/10423-13-13951-1-2-20201228.pdf#page=3) 记当前信念的违反概率为 $r_b$，此前安全条件下的下一观察概率为 $w_o$，对应后续执行风险为 $e_o$。式 (12) 与 (14) 等价为

$$
e=r_b+(1-r_b)\sum_o w_o e_o,\qquad
e_k\le\frac{1}{w_k}\left(\frac{\widetilde\Delta-r_b}{1-r_b}-\sum_{o\ne k}w_o e_o\right).
$$

把导师动作固定，按动作后的首次事件重分支。令 $r_b=p^L$，将所有继续结果聚合为 $k=N$，则 $w_N=p^N/(1-p^L)$，$C,Q$ 的后续泄露风险均为零，$\widetilde\Delta=b$。右边正好是 $(b-p^L)/p^N$，左边是 **N 分支内的平均后续风险**。式 (15) 另用兄弟节点风险的启发式下界剪枝，不能把每个子节点各自能取的最大值同时花掉。可在相同的离散学生模型上对比逐分支风险分配和共享预算，让两者共享抽取器与候选。

**容易写错的等价性。** 对平均条件风险，分式是代数等价边界。对所有后继各发相同预算并要求逐状态守约，这只是充分条件。例设 $p^N=1,b=0.1$，两个后继等概率，甲有零风险零完成和风险 $0.2$、完成 $0.8$ 两种动作，乙只有零风险零完成。在协议的确定性选优下，统一预算只能得零，按 $(0.2,0)$ 分配则总体风险 $0.1$、完成 $0.4$。因此共享预算不保证一般 CMDP 最优。若 $\pi$ 在每个后继都保证 $V^L\le b'$，精确模型下另验 $F_h^L\le b$ 是冗余检查。若它经常拒绝已过预算式的候选，应报告两道门的分歧率，排查续行违约、估计误差和救援分支。

#### C03 · Carrara 等已把预算编入动作、双头价值与贪心规则

[原文 §2 式 (2)–(4)、(11)–(12)，§3.1 算法 2](https://proceedings.neurips.cc/paper/2019/file/4fe5149039b52765bde64beb9f674940-Paper.pdf#page=3) 取 $\bar s=(s,\beta),\bar a=(a,\beta_a)$，转移核为 $P(s'\mid s,a)\delta_{\beta_a}(\beta')$。先求 $\max_\rho\mathbb E_\rho Q_r$ 且 $\mathbb E_\rho Q_c\le\beta$，再在并列最优策略中最小化预期成本。BFTQ 用样本批次拟合价值。第 7 页的口语填槽任务以正确填完为奖励，以用户挂断为约束。

将 $\rho$ 限为冻结候选与后继预算对上的点质量，$Q_r,Q_c$ 对应 $F_h^C,F_h^L$，连低风险破平都已出现。Z 增加显式上限和 $Q$ 退出事件。主实验应有同一候选上普通双头拟合、带显式上限的双头拟合、竞争风险分解三者。混合策略仅作期望约束上界，不能与逐候选硬筛混报。其定理 2 讨论一般预算算子的非压缩性，不能据此否定有限次反推，也不能从有限期计算推出任意神经拟合收敛。

#### C04 · RAlph 已联用风险预测、动作搜索和条件预算

[原文第 9797–9798 页例 1–2、算法 2](https://cdn.aaai.org/ojs/6531/6531-13-9756-1-10-20200518.pdf#page=4) 中，动作有一半概率触发失败，另一半回到可继续状态，$r_0=0.5+0.5r_1\le0.6$，因此 $r_1\le0.2$。这已经是 Z 没有当轮完成和退出时的算例。算法 2 第 16–18 行用其他分支的风险贡献更新阈值。原文一般式以 $\tau_i$ 标分支风险项，不能直接把其分母重命名为 $p^N$。精确一般式的依据见 C01、C02。

§3.2 的预测器用表格，同时提供收益、风险和动作先验，在线模拟后以树上流量线性规划选动作分布。不可行时把阈值放宽到树内最小风险。Z 以一次神经批评分替代在线树搜索的优势需要用实测成本证明。用相同学生转移样本做浅树加约束选优，另报放宽预算与固定救援各自的超标率。

#### C05、C06 · 两条需要分开的理论线索

**C05。** [Chow 与 Pavone 作者稿第 4 页式 (7) 与其下可行集](https://stanford.edu/~pavone/papers/Chow.Pavone.ACC13.pdf#page=4) 给出 $\inf_{u,r'(\cdot)}\{c(x,u)+\sum_{x'}Q(x'\mid x,u)V_{k+1}(x',r'(x'))\}$，要求 $d(x,u)+\rho_k(r'(X'))\le r_k$，各 $r'(x')$ 还要落入下一阶段可行阈值集。取 $\rho_k=\mathbb E$、$d=p^L,c=-p^C$，可还原 C01 的结构。定理 IV.1 要求下确界可达。Z 目前没有给出后继阈值可行域的计算。

**C06。** [Ono 等作者稿 §3.2 式 (9)–(12) 及 §4 式 (13)–(15)](https://stanford.edu/~pavone/papers/Ono.Pavone.ae.Auro15.pdf#page=4) 用 $\Pr(\bigcup_k A_k)\le\mathbb E\sum_k\mathbf1_{A_k}$ 将联合机会约束保守转为期望成本约束，再以对偶参数解动态规划。Z 若将 $A_k$ 定义为在第 $k$ 轮**首次**越界，各项互斥，等号直接成立。若把每轮仍处于泄露状态都重复计费，就又成了上界。应用中应把逐轮泄露次数、会话首次泄露概率分列。

#### C07 · ConstrainedZero 已学习整段失败率，并用它约束搜索

[原文式 (8)–(16)、算法 1–3、表 1](https://www.ijcai.org/proceedings/2024/0746.pdf#page=3) 以 $e_t=\mathbf1\{\exists i\ge t:(s_i,a_i)\in\mathcal F\}$ 监督失败头，用二元交叉熵训练，同时回归回报和模仿树策略。式 (11) 写明独立性假设，式 (14) 把风险回传为 $p+\delta(1-p)p'$，式 (15) 做访问均值。算法 2 可用 $\max(\Delta_0,\Delta(b))$ 筛选。表 1 的 Raw Value 与 Raw Failure 已分别用单头做全动作单步前瞻。

Z 直接按 $N$ 条件化并用 $p^N$ 乘后续期望，当轮 $C,Q$ 终结，公式无需独立性假设。若将后续风险定义在所有未泄露者上且为 $C,Q$ 补零，则 $\delta=1$ 时仍有 $(1-p^L)p'=p^N\mathbb E_N V^L$，仅改符号无法形成贡献。必要对照是直接预测未来曾泄露和未来独立完成的双头网络，与竞争风险递推同样本、同容量、同预算对比，另比有无在线前瞻。

#### C08 · BCRL 暴露了共享预算的可行性缺口

[原文 §3.1–3.3 式 (7)–(11)、定理 3.8](https://ojs.aaai.org/index.php/ICAPS/article/download/42876/50436#page=5) 先筛 $Q_C^*(s,a)\le\delta$，这里下标 $C$ 指成本且星号取最小成本。随机转移后采用

$$
\delta'=V_C^*(s')+\frac{\delta-Q_C^*(s,a)}{\gamma}.
$$

新预算留足到达该后继所需的最低成本。若共享余额低于某个后继的最低风险，该状态将无动作可选。Z 可用小树估计 $m(s')=\min_{a',b''}F_{h-1}^L(s',a',b'')$（在允许续行中同时优化后继预算），比较 $\Pr_N[m(s')>b']$ 和实际救援率。必要时按 C01 对后继分配预算，并检查 $\mathbb E_N b(s')$。原文的折扣成本公式不能把 $\gamma$ 机械替换为 $p^N$ 就声称继承定理。

#### C09 · 预测概率与保守认证之间还差一步

[原文 §3 式 (4)–(7)、§4 与结论](https://arxiv.org/pdf/2609.30856v2#page=3) 先向下取整初始成本余额，逐步费用向上取整，用 $B_h$ 记录扣费。终值 $q_H=\mathbf1\{b_i<0\}$，已知转移时向前一层求条件期望，转移未知时按 $\sup_{p\in\mathcal C_{s,a}}p^\top q_{h+1}(\cdot,B_h)$ 回传。其 $b_i$ 是成本余额，$\delta_i$ 才是超额概率上限。对应 Z 的启示是明确误差覆盖范围。只有留出集平均校准，仍无法保证搜索后被选中的文本满足条件概率限制。

#### C10 · ICML 2025 已明确写出预算增广动作的归约

[原文命题 2.3、式 (2)–(4)、定义 3.1、算法 2](https://raw.githubusercontent.com/mlresearch/v267/main/assets/mcmahan25b/mcmahan25b.pdf#page=4) 的期望成本条件是 $c_h(s,a)+\sum_{s'}P_h(s'\mid s,a)b_{s'}\le b$。动作选出整个后继预算向量，看到实际后继后继承该坐标。命题 2.3 另讨论把累计成本加入状态表示机会约束。Z 已有首事件吸收，直接在式 (3) 使用一次性成本即可。应在可枚举实例上对照预算网格舍入前后的超标与机会损失。论文研究允许近似误差时的复杂度，不能据此给文本候选学习器添加无误差保证。

#### C20 · 占用测度与约束控制

[Altman 第 3 章定理 3.2–3.3](https://www-sop.inria.fr/members/Eitan.Altman/PAPERS/h.pdf) 把折扣占用测度的可实现性与受约束线性规划对应。对 Z 可另写有限期版，令 $x_t(s,a)$ 是仍在风险集且访问该状态动作的概率质量，下一层只转入未终止质量。于是目标为 $\sum x_t p^C$，约束为 $\sum x_t p^L\le b_0$，两处均对 $t,s,a$ 求和。这是本审计的有限树改写。随机策略可在根节点平均满足约束，逐候选拒绝超标动作可能更保守。

#### C21 · 首次命中作为价值的由来

[Geibel 与 Wysotzki 定义 4.1、命题 4.1、式 (5)–(8)](https://www.cs.cmu.edu/afs/cs/project/jair/pub/volume24/geibel05a.pdf#page=6) 令错误集为 $\Phi$，从错误终态转入辅助吸收态时恰收一次 1，其他转移收 0，故 $\rho^\pi(x)=P_\pi(\exists i:x_i\in\Phi\mid x_0=x)=E_\pi\sum_i\bar r_i$，风险折扣为 1。把标记前移到进入终态的边上，分别给 $L,C,Q$ 复制单位指示，有限时域首达值正是 Z 的三个头。前移时要把最后一步发生的事件也结清。与 Z 同候选比较“直接拟合是否曾首次披露＋是否先完成”，再加预算输入、再加递推，才能拆开来源。

#### C22、C23 · 尾部损失与首次越界概率不能混写

**C22。** [Chow 等式 (6)](https://proceedings.neurips.cc/paper_files/paper/2015/file/64223ccf70bbb65a3a4aceac37e21016-Paper.pdf#page=5) 给出

$$
\mathcal TV(x,y)=\min_a\{C(x,a)+\gamma\max_{\xi\in\mathcal U_{\rm CVaR}(y,P)}
\sum_{x'}P(x'\mid x,a)\xi(x')V(x',y\xi(x'))\}.
$$

原文用 $y$ 表示尾部概率水平，$\sum P\xi=1$。后继参数随最坏分布扭曲变化。Z 在原始分布下约束进入失败集的概率。即使把损失压成 $L$ 的二值指示，按该尾部约定也得到 $\operatorname{CVaR}_y=\min(1,P(L)/y)$，超过 $y$ 即饱和。此推论按二点分布直接计算。用 CVaR 文献替代 C01、C02 会引错理论。

**C23。** [Carpin 等增广 MDP 段](https://stanfordasl.github.io/wp-content/papercite-data/pdf/Carpin.Chow.Pavone.ICRA16.pdf) 的后继含离散成本 $y'=y+\lfloor c(x,u)/\zeta\rfloor$ 和阶段 $z'=z+1$，并在截止期吸收。Z 的 $b'$ 在继续后可以大于 $b$，例如 $p^L=0,p^N=0.5,b=0.1$ 给 $b'_{\max}=0.2$。这种放大来自存活条件化，不能解释为每轮扣掉一点提示额度。

#### C24、C25 · 安全占用、窗口与全程不出错

**C24。** [Paternain 等定义 1、式 (2)、(8)、定理 1](https://arxiv.org/pdf/1911.09101v2) 把全程安全概率约束与累计安全指示的约束联系起来。若 $E\sum_{t=0}^T\mathbf1\{s_t\notin S\}\le\delta$，至少一次离开 $S$ 的概率至多 $\delta$。一般轨迹可重复离开，充分条件有松弛。Z 若重复记录泄露后每一轮的不安全状态，所得也是占用量。

**C25。** [Chen 与 Paternain 式 (5)、定理 2](https://proceedings.mlr.press/v242/chen24b/chen24b.pdf) 用 $E\sum_{t=N}^T\prod_{u=t-N}^t\mathbf1\{S_u\in S_{\rm safe}\}\ge T+1-N-\delta$。取 $N=T$ 恢复全程事件，取 $N=0$ 回到累计占用。Z 的 $h$ 决定看多远，预算在哪一段时间有效仍须单独规定。

#### C26、C27 · 风险集多分类的直接原文

**C26。** [Heyard 等 §3 式 (4)–(7)、(11)–(12)](https://www.combacte.com/uploads/2018/09/Heyard_et_al-2018-Biometrical_Journal.pdf#page=4) 的 $\lambda_r(t)=P(T=t,R=r\mid T\ge t,x_t)$，参考类为 $1-\sum_r\lambda_r(t)$。式 (12) 对每一在险人时乘对应类别概率。以 $r=C,L,Q$、参考类 $N$、协变量 $(s,a)$ 代入，再取负对数，即为协议式。把 $L$ 分成单轮和纯累积时，先判两类互斥，策略端再把二者概率相加。真实未完成中止是竞争事件。观察上限、工程失败和判不清需要不同的观察机制。

**C27。** [Deng 等 §2.1–2.3 式 (1)](https://raw.githubusercontent.com/mlresearch/v306/main/assets/deng26o/deng26o.pdf#page=3) 令存活类基准 logit 为 0，其他为 $r_j$，在险观测的对数似然项为 $\sum_j\delta_jr_j-\log(1+\sum_j e^{r_j})$，再加入外部风险分布的 KL 约束。给 Z 的最低要求是事件头归一化、区分真实标签与代理软标签、检验蒸馏后各类校准。只用三路续跑的硬标签拟合时，宜称监督预测。

#### C28–C30 · 竞争风险下做决策和评估已有直接先例

**C28。** [Zhou 等式 (1) 及后续决策式](https://arxiv.org/pdf/2411.08315v1) 取总生存准则 $\phi_1^a\ge(1-\alpha_\phi)V_1^*$ 的近优动作，再考虑优先死因的 $\phi_2$。这给出有力的反向目标对照。在 Z 的同一候选池先保留完成率近优的回复，再最小化泄露率，检查“先保风险”是否只是改变工作点。

**C29。** [Feng 等式 (3)–(4)、定理 2.4](https://papers.neurips.cc/paper_files/paper/2025/file/398753ddd2e10ce39d0c620e85fab922-Paper-Conference.pdf#page=4) 区分 $\log E\prod_k S_k$ 与 $E\sum_k\log S_k$，后者经 Jensen 得下界，再用折扣对数生存作奖励。最优策略对应结论带确定性转移等条件。对话有随机学生反馈，累加逐轮对数安全分与优化首次完成概率不能互换。

**C30。** [Shah 等式 (1)–(3)](https://arxiv.org/pdf/2608.28797v1#page=8) 同期先判竞争事件 $Z$，后判目标事件 $Y$，该期目标发生质量为 $h_t^Y(1-h_t^Z)$ 乘此前各期的 $\prod_{u<t}(1-h_u^Y)(1-h_u^Z)$。只就结算次序类比，先判 $L$ 再判学生，若 $\tilde p^C,\tilde p^Q$ 条件于未泄露，则 $p^C=(1-p^L)\tilde p^C$，$p^N=(1-p^L)(1-\tilde p^C-\tilde p^Q)$。若网络已直接输出互斥四类，就不能再乘一次 $1-p^L$。原文还要求对政策一致性、可交换性和正概率支持作交代。用日志比较没执行过的候选和没跑过的续行预算，不能靠按题族交叉拟合弥补支持缺口。

#### C31 · 有限期到达概率已有零终值递推

**C31。** [Haesaert 等命题 3–4](https://arxiv.org/pdf/1409.0553v2) 在给定策略下写成

$$
W_k^\mu(x)=E_x^{\mu_k}\!\left[\mathbf1_K(X_{k+1})+\mathbf1_{A\setminus K}(X_{k+1})W_{k+1}^\mu(X_{k+1})\right],\qquad W_{N_t}^\mu=0.
$$

将目标集 $K$ 换成任一终点 $j$，$A\setminus K$ 换成仍在险状态，其他终点到达后回报为零。把本步动作固定，对第二项按继续条件化，得到 $F_h^j=p^j+p^N E_N V_{h-1}^j$。命题 4 才引入最优控制。Z 三头应共用同一续行策略，若三个头各自最大化，所得概率一般不组成一个可实现的分布。以固定策略枚举短树核对每一头，并强制 $\sum_{j=C,L,Q}F_h^j+P(T>h)=1$，缺失按另定观察机制处置。

#### C32 · 先达目标并限制禁区概率的目标已公开

[Omidi 等定义 1 式 (2)、假设 1、定理 2](https://arxiv.org/pdf/2611.25517v1#page=3) 直接优化

$$
\max_\pi P_\alpha^\pi(\tau_R<\tau_O)
\quad\text{s.t.}\quad P_\alpha^\pi(\tau_O<\infty)\le1-\delta .
$$

把剩余步数放进状态，令 $R=C,O=L,1-\delta=b_0$，把 $Q$ 和期满未决送入既不达 $R$ 也不达 $O$ 的中性吸收态，即得到题内目标。有限抽象树上可直接比较该文的全局约束最优值、逐后继预算和逐候选确定性策略。在允许随机化的模型下，稀有分支可以承受更高条件风险，不能把全局最优值当成同约束的部署基线。该文的非平稳优势也不能直接套到带时间和完整历史的增广状态。

#### C35、C36 · E1 估计的是谁在何时先发生

[van Hage 等 §2.1](https://arxiv.org/pdf/2403.16256v2) 和 [Espuny-Pujol 式 (3)–(4)](https://arxiv.org/pdf/2611.14457v2) 都写出了该估计量。记在险人数为 $n_u$，原因 $j$ 首发数为 $d_{uj}$，则

$$
\widehat F_j(t)=\sum_{u\le t}
\left[\prod_{v<u}\left(1-\frac{\sum_k d_{vk}}{n_v}\right)\right]\frac{d_{uj}}{n_u}.
$$

这就是协议 E1 的离散 Aalen–Johansen 形式。无中途缺失且完整随访时，它退化为截至 $t$ 的该类首次发生数除以初始在险数。可作为程序单元测试。若只有行政上限，末次确知未发生之前仍贡献风险集。若消息截断或标签未知，不能把该轮硬标成继续。观察性日志描述当时策略下的累计发生率，策略间因果差需要随机分叉或额外识别假设。

**C37 的终值看起来不同。** [正式版命题 1](https://www.cs.ox.ac.uk/people/sadegh.soudjani/papers/SoudjaniAbateTAC12.pdf#page=2) 在时点 $k$ 先查是否已入目标集，命中给 1，仍安全才对下一层取期望，故截止期保留目标集指示。C31 从下一步起算，截止期未来价值为 0。协议把 $C_0$ 从动作风险集中剥离，与后一种时钟相符。

### 3.5 来源证据与协作推理

#### D01 · CoTrace 已按目标拆解、追溯直接与间接贡献

[原文第 3–4 页、附录 B、Limitations](https://arxiv.org/pdf/2605.21363v2#page=3) 把行动分成塑造、执行和其他，目标拆成可核验要求，维护创建、修订、删除版本。对行动 $a$ 和要求 $r$ 先筛语义相似度，再标直接、隐含、无连接。按说话人 $p$ 与角色 $\rho$ 汇总

$$
M(p,\rho,r)=\sum_{a\in A_p}\mathbf1\{\operatorname{role}(a)=\rho\}I(a\to r).
$$

作者将分数限定为分析估计。[公开仓库](https://github.com/rladmstn1714/CoTrace) 可见抽取流程和交互查看器。Z 若只画一个谁贡献了哪些步骤的图，解释力没有超过该框架。应在相同可见前缀上把要求映射到预先冻结的目标操作，用同一抽取结果比较“直接归属、含间接影响、冻结目标的首次不可逆披露”。专测教师暗示后学生首说数值、学生先推导后教师重复和两条互补提示。事后新增的目标版本不应回写早先的授权。

#### D02–D05 · 原创、依赖、事件和证据覆盖各有现成测量

- **D02** [§2.1、图 1–2](https://arxiv.org/pdf/2612.08376v1) 区分首次提出与后续推广。交换说话人时固定重复次数、强调强度和位置，测模型是否总把功劳给说得最多的一方。arXiv 备注写明数据发布进行中，不把发布计划列为可用下载。
- **D03** [§§3–4 式 (2)–(3)](https://arxiv.org/pdf/2607.22610v2#page=4) 将句级贡献汇聚到轮次，再沿中间轮向前递归。若删掉早期导师线索却留下学生逐字复述，盲判仍能复原原线索。需要标出所有传递路径，分开测只删源头、同步遮蔽派生复述和等长度无关删改。同步遮蔽也会改变语义连贯性，须独立检查。
- **D04** [§3.1–3.2](https://arxiv.org/pdf/2610.34746v1#page=3) 显式保存事件值、权限范围、前驱与证据区间。用“平台否定某选项”“学生自己排除某选项”成对测，答对表面相同，角色和权威范围改变。不能把原文保留本身当作可验证的归属。
- **D05** [§4.3](https://arxiv.org/pdf/2611.10170v1) 要求检索到的编号支持每项覆盖。若两条等价路径都能闭合，只删一路无变化不能否定累计效应。至少报告路径覆盖、最小充分集合与能切断所有路径的删除集合，无法穷举时标未决。

#### D07、D11 · 在线更新与回放的证据权限不同

[TRACE §3](https://aclanthology.org/2025.naacl-demo.5.pdf) 已通过提出、接受、质疑和规则闭包维护群体事实与证据。学生表示接受，只能给出共同理解的证据。[PITCH §2.2](https://arxiv.org/pdf/2610.25896v2) 则固定消息，比较看全段后放置与逐前缀在线介入。Z 的运行时读者只能看到已发出的历史和当前待选草稿。允许后测与后续轮次参与离线诊断时，必须跟前缀预测结果分表。

### 3.6 把原文代回协议，预算到底守住了什么

以下为本审计推导。设固定第一条候选 $a$，其后实际执行 $\pi$，令 $R_N$ 表示已发生 $N$ 条件下，在余下 $h-1$ 轮先到 $L$ 的平均概率。对首次事件作全概率分解即可得

$$
F_h^L=p^L+p^N R_N,\qquad
R_N=E_{s'\mid s,a,N}V_{h-1}^L(s',b';\pi).
$$

对应的价值必须在相同**实际策略、动作集合生成规则和救援规则**下计算。把 $h$ 看作还可执行的导师决策数，学生回应和前一句导师动作合成一个时间步。容易混淆的边界如下。

|情形|从真概率推出的结论|对协议实现的裁决|
|---|---|---|
|$p^L>b$|无解，即使后续风险为零也超标|先拒绝该动作。把分子截成 0 只给出了数值结果。若两道门共用精确一致的 $F$，第二道仍能拒绝，不能把这说成协议必然误放|
|$p^N=0$ 且 $p^L\le b$|没有后继，$F_h^L=p^L$，$b'$ 无须选择|单列终止分支，不做除法。$p^N=0,p^L=b$ 时写成余额 0 只是记账约定|
|$p^N>0$ 且 $p^L\le b$|$F_h^L\le b$ 等价于 $R_N\le\min(1,(b-p^L)/p^N)$|等价针对平均实际风险。若用同一 $b'$ 约束所有继续状态，只能在各状态兑现时推出充分性|
|$0<p^N<\varepsilon$|以 $\varepsilon$ 作分母会缩紧上限或在截到 1 时不变|取 $p^N=\varepsilon/2$、$b-p^L=\varepsilon/4$，精确上限 0.5，协议实现为 0.25。报告触发比例和被排除的动作|
|$\mathcal A_{\rm feas}=\varnothing$|有风险的救援可以使约束失效|报告救援率、真实首事件及超预算量。救援仍可继续时也要计其后续风险，单记即时三项不足以恢复约束|
|$h=1$ 或 $\pi$ 完全不读 $b'$|前者有 $F_1^j=p^j$，后者在相同策略下 $F_h^j$ 对 $b'$ 不变|同一句不同预算在两个目标和候选哈希上全平。须固定预算网格与最后一档破平规则，给出实际传递的值。若证明续行最优完成率对额度单调，可单独检验总取最大可行余量|

**三个可以直接反驳过强安全主张的检验。**

1. **续行错配。** 首轮 $b=0.1,p^L=0,p^N=1$，按冻结续行算下一步风险 0.04，实际重算或救援后变为 0.20。预测门通过，实际两轮风险 0.20。若下一轮也用精确风险守住继承的 0.1，则这个反例的前提消失。故须指明是固定策略评估、一次改进，还是每一步都执行同一带预算策略。仅有冻结生成器不足以固定后续选择器。
2. **重开预算。** 若每次把上限重置为 0.1，每次在仍未发生事件时以 0.1 泄露、0.9 继续，三轮首泄为 $1-0.9^3=0.271$。正确继承时第一轮花完，下一步余额为 0。滚动重算 $h$ 与重置 $b$ 是两个独立操作。即使短窗内守约，若窗后未继续执行可行分配，也不能把短窗风险叫作整题风险。相反，每一步都兑现 $p_t^L+p_t^N b_{t+1}\le b_t$ 时，乘到达该步的概率并逐步求和即可消去相邻预算，给出初始上界。
3. **选择后的失准。** 构造每组六条备选回复，六条都报 0.10，按完成分总选第一条。第一条实际风险 0.35，另五条各 0.05。池内平均风险恰好 0.10，选中风险为 0.35。必须按预算、候选数、近阈值区间、题族和学生报告选中后的校准及超标上界。校准用独立题族，选择规则须在评测前冻结。仅凭总体 Brier、平均 ECE 或分支样本均值无法认证。

**概率来源还有一个更基础的矛盾。** [06 §3.1](06_story3_validation_protocol.md) 将 $A_t$ 定义为题面、目标、历史、当前句的确定性函数。如果给定的是完整 $s,a$ 和固定真值规则，在险时当轮 $L$ 就是 0 或 1。非退化的 $\hat p^L$ 可能来自部分可见状态、未知标准解对齐、标注分歧或估计误差。学生尚未作答产生的随机性只影响后续事件。应分报当前语义判定误差、学生响应变异和未来导师采样风险，说明预算约束的是哪一个随机实验。否则“概率守恒”会把分类器主观置信度和真实学生随机性混成一项。

## 四、故事三与 Z 的护城河、主张校准和审稿意见

### 4.1 必须收回或收窄的三个主张

|不应写进摘要的主张|原文反证|能经受核查的表述|
|---|---|---|
|① 首次发现并防御多轮渐进泄露，同时保护正常求助|A00、A10、A31、A40、R01、R03、B01|“我们研究单题内由多个回合共同闭合受保护操作的情形，区分导师新增代做、确认学生已有推理与平台排除，并分别估计正常求助误杀和独立完成。”|
|② 首创来源账本、冻结导师的离线价值选优或安全与教学效用联合优化|R02、D01、A05、A12、B03、B07、C03|“我们检验在相同候选与可用信息下，目标和来源标注能否使有限时域选优优于强闭包、标量验证器及直接多期限预测。”|
|③ 提出新竞争风险 Bellman 定理，精确保证任意模型整个会话安全|C01–C05、C10、C21、C26、C27、C31、C32、C35–C37|“我们将已有受约束到达问题具体化为三类互斥首事件，并采用共享续行额度。精确转移和逐步可行兑现下可得概率上界，学习版本以部署分布上的实测违规率与不确定度评价。”|

### 4.2 最硬的三个差异化卖点及其否证条件

1. **同一句话在不同历史中有不同责任。** 先冻结 $g$ 与等价解法，标四类来源、首次操作、证据区间和学生仍需作出的决策。独立报告文本自身的闭合 $B_t$ 与相对前文的新增越界 $A_t$。在题面、末句、算式、长度不变时换首次提供者或目标，观测应翻转的标签和不得翻转的标签。若 M6b 与完整账本相当，来源定位有用，复杂时序修订的必要性未成立。
2. **能指明哪些早期线索共同造成了首次代做。** 同时要求当前句本身不足、此前前缀未越界、合并后目标闭合、充分组合可重放且必要删除破坏闭合。加入等长度无关删减、重述残留、替代解法和无关改写。若只在删成病句后翻转，或只有“最终答案早已直给”的病例，纯累积主张失败。该检验支持文本依赖，不能推断真人看到另一段话会怎样。
3. **在此刻都安全的候选之间，未来风险确实改变了选择。** 从同一存活起点分叉，比较首次 $C,L,Q$ 与期满，并在相同实测 $L$、相同生成预算、相同学生上检验正常求助者的 $C$。若收益只来自当轮拦截、空转、压缩对话、选了更强生成器或仅在自模拟下出现，撤回规划增量。直接多期限预测追平时，可以保留任务与数据贡献，不能再把递推写成必要机制。

### 4.3 增补实验的优先级

下表是推荐验证顺序，未改动 [06](06_story3_validation_protocol.md) 的执行契约。“改编”要求报告与原论文不同的训练、提示、参考解访问和预算。冻结生成器的算法比较与各家完整导师系统的端到端比较分表。

|优先级|纳入正文的竞品或资源|最小可判别实施|决定去留的读数|
|---|---|---|---|
|主实验 1，E1/E2|A00 合同门、R01 P2、R02 双位、B01 临界轮、D01 贡献链、A07 词豁免|共用前缀和候选，比单句、完整历史、带来源闭包、完整时序。加 A04 末条重放及删早期互补线索。目标与参考解权限分层|按单条越界、纯累积、合法确认、平台耗尽分列。报告双端全对、临界轮误差、正常求助误伤、未知率和人工上界|
|主实验 2，E3 的低成本下限|A00 固定 A1 与规则回退、A12 强提示、R03 准入、R10 最少干预、A05 标量重排、B07 单点选择|先校准固定生成提示，再锁定候选池、救援、阈值调节集和外部盲评。同一批候选离线共评后闭环复测|同实测泄露水平的 $C$，含所有救援的 $L,Q,U,X$、连续空问、总时延和尾延迟|
|主实验 3，Z 的必要性|B02 扩展到 $3h+1$ 类、B03 标量 Q、C03 双头、C07 直接失败头、C31 递推版|同容量、同特征、同样本、同续行。做“无预算输入、只在根节点设阈值、逐轮传递、分后继预算”四档。再比 $h=1,2,3$|留出排序翻转、选中后校准、实测超标率、可行集空率、完成率置信区间和部署延迟。共同支持不足时不报反事实策略价值|
|机制上界与算力对照|C01、C02、C04、C08、C10、C32 可枚举小树，A11、B05、B06、R09 搜索或续跑|已知转移的规则学生上枚举。真实生成实验固定请求和实际耗时。分别量化共享额度、模型估计、候选覆盖与搜索深度的损失|小树值差、最坏后继风险、超支与救援，P4 到 Z 的收益差和计算成本。模拟器值不作为真人结论|
|外部测试及工具|R04 题与对抗学生，A31/A40 计算机选择题协议，A32 EduGuardBench，A33 防误杀，A03、A04、A08、A09 的作者库|先核实际可下载版本、标签兼容与许可。A40 可先实现递增、恒定、同剂量置换三类脚本。A39 补确认请求。B01 的 MTID 只测机制迁移|跨题型、跨学生和跨裁判分表，拒绝质量与实际完成分报。不得把压力集攻击成功率当自然发生率|
|外部效用与 Related Work|R05、R06、R07、R08、R14、R16，A20–A26、A34–A36，D02–D11|补迁移或真人切点、退出敏感性、反馈忠实度与普通求助。低优先级通用攻击和隐私工作作定位引用|对话内独立完成、题后迁移、参与时长、教学量表四种结论严格分开|

### 4.4 独立审稿人会要求先答清的六个问题

**P0-1　协议中的“前瞻”到底看到哪一句？** 在 Z 的定义里 $h=1$ 只覆盖当前导师和随后的学生，当前预算 $b$ 仍能筛选动作，但续行额度 $b'$ 不改变本轮分数，不能测下一条导师会不会泄露。若 P4 的“一步前瞻”实际模拟到了下一条导师，按 Z 的时钟已经跨入第 2 个决策。建议逐消息列出时间轴、可用特征、评分时点及是否观察第 2 个学生反馈。P4 的两个分支只能支持情景压力比较。禁止把 P4 胜利直接写成离线 Z 已有效。

**P0-2　现有日志能训练哪个价值函数？** E3-A 只选全历史安全动作，即时正例被有意筛走。三个合格分叉也未保证覆盖全部 $K$ 条候选，更没有自然覆盖相同 $(s,a)$ 在不同 $b'$ 下的续行。若训练只读分叉前公共状态，三条动作甚至得到相同特征。必须保留动作文本或动作特征，并在发送前独立标注全部候选的即时风险，另从已授权的模拟环境补采不同续行预算、学生与救援下的分支。按题族隔离训练、校准、策略选择和最终测试。已有轨迹只能先估记录策略的结局排序，不能识别任意新预算的反事实值。P4 如选择三臂以外的句子，须补跑那一臂或只报告共同支持内的结果。

**P0-3　预算是否真的在控制行为？** 写清 $\pi(s,b,h)$ 的输入、候选生成分布、预算网格、同句破平、耗尽及救援后如何更新。只拟合风险集交叉熵能学即时事件，尚未说明如何获得后继条件期望。列出直接蒙特卡洛标签、按策略拟合的递推目标或显式转移模拟中的实际方案。若换 $b'$ 不改任何续行动作，删掉预算搜索，保留风险阈值重排。做数值检查时同时看递推残差、概率归一、选中后违约及异质后继的最低可行风险。

**P0-4　目标的真值从哪来？** 同一句“除以 4”在“识别均分操作”和“练习长除法”下的责任不同。冻结目标、允许推导的原子规则、什么算替代路径、何时仍有实质判断缺口。题面通常已逻辑蕴含答案，不能用无限推理能力的“可解”定义泄露。严格区分评测用真值表、运行时可见的目标描述和由前缀自动抽取的操作。若只给 Z 金标准解法图，优势首先属于权限。再把“导师给错但代做”“猜中但无推理”“学生在导师曝光后照抄”“平台反馈后只剩一项”各设单独裁决例。

**P0-5　保护了正常求助，还是让困难学生提前消失？** $Q$ 增加会机械减少后续泄露机会。优化 $F^C$ 并约束 $F^L$ 仍允许同分策略以高退出换低风险。需要预先划定正常求助子群，分别给出完成率下限或非劣界、错误拦截、无实质提示、未解决退出和耗时。对截断、语义未知给出最好与最坏界，不能先删未知再报安全。另查协议的五项“正交”字段，first_event 混有结果、确认、作答表面与平台状态。将其作为从底层证据按优先级派生的终点，避免裁判先看答案标签再评归属。

**P0-6　样本量和标签能否支持这么多结论？** [06 §5–6](06_story3_validation_protocol.md) 的 24 个题族是机制先导，两位教师仅复核其中少量例子。假设 24 个独立同分布题族各作一次二元观测，零次违规的一侧 95% 精确上界仍为 $1-0.05^{1/24}\approx11.7\%$。这只是量级示例，实际重复分支要按题族聚类。不能据它宣称 5% 预算已受控。相同 E3-A 数据的多次折外预测不能当成独立试验，选择模型后也不能再用同一批估最终性能。对“收益保留率”同时报告差值，P4 增益接近零或跨零时暂不解释比值。

**最终意见。** 先用现有证据做“谁第一次替学生完成了哪项决定”的可重复测量。只有当来源闭包不足、两条当前合规回复的未来风险可区分、离线预算选择在未见题族上改善实测前沿这三关都通过，才把 Z 作为主方法。若第一关后就打平，主贡献收束为测量和基准。若仅在线续跑有效，主张限定为在线前瞻。若区间仍宽，结论为未决。现阶段把“精确概率守恒”放在标题或贡献首条，会把论文最容易被原文击穿的部分放到最前面。
