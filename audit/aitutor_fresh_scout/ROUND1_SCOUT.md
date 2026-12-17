# AI Tutor 第一轮选题审计

**检索截止 2026-12-17，北京时间。决策是先用一天试 A，把 B 的执行器核验放在同一天的 CPU 队列，C 暂不占 GPU。** 三个问题都能被真实数据否掉。现在还没有一个可以直接开训或对外宣称达到主会水准。

|顺序|决策者到底缺哪条信息|已观察到的空间|最先能杀死它的结果|
|---|---|---|---|
|A 首选，ACL / EMNLP|AI 导师拿到一份为这个人生成的全新练习单，能否在开课前指出哪几道会对**这个人**特别难？|同人首答正误对排序，原难度 52.82%，仅用题解长度 58.11%。固定两套整课排序的后见上限 68.46%。|打乱同等总分学生的具体错题记录后成绩不变。那只能说明模型会判断一般难度。|
|B 条件候选，ACL / NeurIPS|编译错误挡住后续执行。导师按自己的小改预告的第二处问题，在新手实际修改后还成立吗？|1,724 次真实小改，971 次仍失败。8 种小改比首选多覆盖 348 个真实程序结构。**诊断增益未定**。|固定池执行后的错误类型和逐测结果，已经被单次最小修改覆盖。|
|C 高风险备选，NeurIPS / ICML|混合辅导平台按失分风险调配有限检查名额时，会系统性漏掉跨题反复尝试但没点提示的人吗？|同容量 7,507 个名额，两条简单规则找到 119 和 334 次跨题复现。历史局部频率单独就找到 320 次。|控制练习难度、总失分覆盖和活跃度后差异消失，或无法胜过直接按历史频率排序。|

**我的押注**。A 最接近一个可以立即互批的科学问题。B 的贡献必须落在有条件、可重放的诊断上。C 现在只有平台调度的证据，不能说学生一定需要帮助。三项的预算不能相加假定同时跑完。本文用 pp 表示百分点。所有胜率是从今天起，连同证伪失败、补证、写作和一次投稿在内的主观区间，供 PI 分配探索预算，未经统计校准。

**证据口径**。下文“本轮实算”是固定版本公开数据的探索性计算，日志已经看过。“原文”是论文或数据卡报告。“待跑”指没有调用集群或付费 API，也没有复现训练方法。标签后见上限回答候选里有没有空间，强基线差距回答还剩多少，真正可提前利用的信号只能用未见结果的预测验证。三者分栏解释。本文没有估计改换教学动作的因果收益。

## 1　查重地图

### 1.1 检索范围与可追溯性

先检索会议目录和全文，再核数据，最后筛选问题。附 [177 条相关及相邻题录](VENUE_INDEX.tsv)，含题名、分会和论文或议程入口，便于二轮逐条挑战。题录级证据只用于发现相邻工作。下面涉及数值、方法边界和否决的地方另列原文位置。标题筛查漏掉非典型命名的可能性存在，最近几天的预印本也有索引延迟。本轮没有依据宣称“全球无人做过”。

- [ACL Anthology](https://aclanthology.org/) 实取 2025/26 ACL 长短文、EMNLP main、两年两个 Findings、BEA 各卷。按相应 HTML 链接解析到 ACL 长短合计 1,701 / 2,298 条，EMNLP main 1,810 / 2,705 条，BEA 104 / 93 条。是索引条目数，含前置页等。主文与 Findings、workshop 分开。
- 逐年取 [NeurIPS 2025](https://neurips.cc/virtual/2025/papers.html) / [2026](https://neurips.cc/virtual/2026/papers.html)、[ICML 2025](https://icml.cc/virtual/2025/papers.html) / [2026](https://icml.cc/virtual/2026/papers.html)、[ICLR 2026](https://iclr.cc/virtual/2026/papers.html) 虚拟会场列表。解析 5,858 / 9,140、3,339 / 6,628、5,467 个列表链接。虚拟会场有重复展位和不同 track，单有展位不据此断言主会长文。
- [EDM 2025](https://educationaldatamining.org/edm2025/proceedings/) / [2026](https://educationaldatamining.org/edm2026/proceedings/) 读到 88 / 120 个标题链接，含海报等。[AIED 2025](https://scholar4ai.com/proceedings/aied/2025) / [2026](https://scholar4ai.com/proceedings/aied/2026) 用 Scholar4AI 的 OpenAlex 索引（CC BY-NC 4.0，254 / 356 条）取 DOI，辅以 [2026 主轨官方议程](https://www.aied-conference.org/2026/program/main-track) 309 个标题交叉检查。扩展卷、会前会后改名尚有歧义。[L@S 2025](https://learningatscale.hosting.acm.org/las2025/index.php/program/) 议程部分结构化，另查全文和书目。[L@S 2026](https://learningatscale.hosting.acm.org/las2026/program/) 取官网嵌入的报告、海报、演示表，索引中 las26-0 / 1 / 2 分开。题录中 aied26official 表示仅依官方标题入表。条目数不能相加当独立论文数。
- 查新同时走跨领域异名。A 用 `learner-specific item difficulty / generated practice / cold-start unseen items / within-learner ranking / trajectory challenge / StudentBench GRE`。B 用 `student code-edit / syntax repair / beyond first execution error / next submission / test-case prediction / progressive feedback`。C 用 `help avoidance / wheel spinning / teacher attention allocation / hybrid tutoring / hint-taking propensity / assisted-to-independent`。另检 `student scratchwork / classroom talk moves / multimodal error / misconception probing / distractor / knowledge tracing`。回查 arXiv 原版、会议正文、作者仓库、数据卡、许可和实际下载。12 月新稿见 §1.3。
- 附录里的进一步证据和版本差异见 [数学与对话](math_notes.md)、[编程](code_notes.md)、[长期日志](logs_notes.md)。附录保留早期假设和停止记录，以下主文为最终决策。

### 1.2 按会议查明已经有人做到哪一步

|会议|2025|2026|对选题的约束|
|---|---|---|---|
|ACL|[GPT-4 as a Homework Tutor](https://aclanthology.org/2025.acl-long.1502/) 在四个高中班做英语作业 RCT。[From Objectives to Questions](https://aclanthology.org/2025.acl-long.628/) 已有按目标规划数学出题。[编程 KT](https://aclanthology.org/2025.acl-long.1343/) 纳入学生提问。|[ScaffoldLM](https://aclanthology.org/2026.acl-long.325/) 做计划与随评估更新的记忆。[LearnerCoMPASS](https://aclanthology.org/2026.acl-long.408/) 联合认知诊断和路径规划。[MalruleLib](https://aclanthology.org/2026.acl-long.690/) 生成可执行误解轨迹。[MMTutorBench](https://aclanthology.org/2026.acl-long.1068/) 770 题、关键步、六维量规。|给导师加画像、计划、知识图、分步提示已不足以立题。|
|EMNLP|[From Problem-Solving to Teaching Problem-Solving](https://aclanthology.org/2025.emnlp-main.15/) 做教学 RL。[CIKT](https://aclanthology.org/2025.emnlp-main.975/) 是协作迭代 KT。[PIIvot](https://aclanthology.org/2025.emnlp-main.1397/) 做真实对话脱敏。|[MisconceptionBench](https://aclanthology.org/2026.emnlp-main.712/) 有 761 题、1,474 个专家标注干扰项和逾 15 万名学生的响应分布。[VIRA-Bench](https://aclanthology.org/2026.emnlp-main.1245/) 1,005 片段、1,322 道交互理解题。[SMRC，Findings](https://aclanthology.org/2026.findings-emnlp.412/) 已做学生原有正确步骤保留。|群体错误分布、教学视频理解、保留既有解法都有直接前作。|
|NeurIPS|[ExRec](https://neurips.cc/virtual/2025/poster/118813) 语义 KT 加选题，含未见题。[CleverBirds](https://neurips.cc/virtual/2025/poster/121851) 细粒度人类视觉知识追踪。|[GeoDial](https://neurips.cc/virtual/2026/poster/139470) 已有几何图文教学回合。[K12-KGraph](https://neurips.cc/virtual/2026/poster/139669) 测课程结构。[信息论 KT 诊断](https://neurips.cc/virtual/2026/poster/149407) 专门研究聚合指标掩盖的误差和饱和。|“冷启动”“细分切片”“多模态”自身均不能构成新增贡献。|
|ICML|[EduLLM](https://icml.cc/virtual/2025/poster/46399) 已把 LLM 与带符号超图用于学生成绩预测。|[自适应测试子集选择](https://icml.cc/virtual/2026/poster/63356) 针对个体能力估计做梯度路径匹配。[ClinTutor-R1](https://icml.cc/virtual/2026/poster/66715) 面向一对多教学。[手写公式识别](https://icml.cc/virtual/2026/poster/64364) 有真实场景基准。|需明确测的是谁的哪项决定，并证明复杂模型比便宜策略有用。|
|ICLR|本轮按要求重点看 2026。|[From EduVisBench to EduVisAgent](https://iclr.cc/virtual/2026/poster/10010594) 将教学可视化的评价和生成放在一起。|未从该会目录确认与 A、B、C 条件完全相同的直接稿。不能由此推断没有竞品。|
|BEA|[共享任务综述](https://aclanthology.org/2025.bea-1.77/)、[意图标注](https://aclanthology.org/2025.bea-1.63/)、[Direct Repair Optimization](https://aclanthology.org/2025.bea-1.41/) 覆盖教学能力、策略、教育程序修复。|[难度感知 KT](https://aclanthology.org/2026.bea-1.43/)、[动态练习匹配](https://aclanthology.org/2026.bea-1.46/)、[结构化编程反馈](https://aclanthology.org/2026.bea-1.42/)、[DrawEduMath 后续](https://aclanthology.org/2026.bea-1.5/) 已形成独立研究线。|BEA 2026 共享任务与 2025 不同，不能借年份推断又有一套新数学师生人评。|
|AIED|[学生调试编辑表示](https://doi.org/10.1007/978-3-031-98465-5_12)、[导师自适应比较](https://doi.org/10.1007/978-3-031-98417-4_29)、[零样本选题](https://doi.org/10.1007/978-3-031-98462-4_18)。|[ScratchMath](https://bbsngg.github.io/ScratchMath/paper/ScratchMath_AIED2026.pdf)、[冷启动语法错误预测](https://doi.org/10.1007/978-3-032-29755-6_13)、[由求助行为估计发展区](https://doi.org/10.1007/978-3-032-29770-9_21)。后两项核至书目。|教育领域的同义问题尤其危险，投稿前须补足付费正文差集。|
|EDM|[Who to Help?，海报](https://educationaldatamining.org/edm2025/proceedings/2025.EDM.poster-demo-papers.276/index.html) 研究教师分配帮助。[教学对话多视角分析](https://educationaldatamining.org/edm2025/proceedings/2025.EDM.long-papers.201/index.html)。|[按需辅导的异质性效应](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.full-papers.85/index.html)、[人机分工](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.full-papers.266/index.html)、[编程辅导的条件化评价](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.full-papers.41/index.html)。|历史选择偏差和任务难度都已有显式处理。|
|L@S|[议程](https://learningatscale.hosting.acm.org/las2025/index.php/program/) 中 Scaling Effective AI-Generated Explanations、Learning from Teachers 已进中学数学和 Python 教学。|[议程](https://learningatscale.hosting.acm.org/las2026/program/) 列出 From Tutor Moves to Tutoring States、真实课堂的反馈 RCT，以及 [Generate, Retrieve, Rerank](https://arxiv.org/abs/2602.02414) 的对话误解诊断。|已有真人现场比较。要靠公开轨迹建立新科学结论，必须排除更简单的解释。|

### 1.3 下半年改变判断的增量

|时间与原文|对主张的影响|
|---|---|
|7–8 月，[逐步反馈与程序改进](https://arxiv.org/abs/2607.01360)、[Effective Personalized AI Tutors via LLM-Guided Reinforcement Learning](https://arxiv.org/abs/2608.16907)|前者已看改动引起的回退和未提示用例。后者在十所高中 Python 课比较固定和自适应练习序列，原文摘要报告独立期末成绩 +0.15 SD。离线排序不能冒充这个层级的证据。|
|9 月，[StudentBench](https://arxiv.org/abs/2609.28470)、[AI 生成题难度的课堂实证](https://arxiv.org/abs/2609.27063)、[CodeInsight](https://aclanthology.org/2026.findings-emnlp.2179/)|公开了教案和真人练习。单纯说难度标得不准或下次成绩可预测已撞。新问题要问具体学生信息到底提供多少额外判断力。|
|10 月，[URF-QD](https://arxiv.org/abs/2610.19532)、[看见实时手写过程](https://arxiv.org/abs/2610.26411)、[SocraticRepair](https://arxiv.org/abs/2610.15204)|跨题与对话的一体化难度估计、纸面实时反馈、带规划的调试对话均有工作。|
|11 月，[Probe Before You Preach](https://arxiv.org/abs/2611.14557)、[Turning Errors into Successes](https://arxiv.org/abs/2611.20061)、[PyMETA v4](https://arxiv.org/pdf/2606.30610)|第一篇摘要注明部分性能表需重算，只用作概念撞题证据。第二篇摘要，400 名成人的预注册实验中，支架式纠错在贴近练习的后测比解释条件高 0.24 SD，耗时近两倍。第三篇已做专家修改路径上的多错诊断。|
|12 月 9–15 日，[Li 等](https://arxiv.org/abs/2612.14193)、[Worden 等](https://arxiv.org/abs/2612.21169)、[Ahtisham 等修订稿](https://arxiv.org/abs/2609.38346)、[TutorForge](https://arxiv.org/abs/2612.24061)|持续参与和帮助归因已有训练方法。Worden 两项真人试验共 21,692 人，前五题全错者下一题独立作对 42.5% 对 40.8%，另一试验未检出胜过教师提示。化学课 1,260 个真实会话中有 6,630 个困境轮，分类用经人核的自动流程。不能将这些轮一概当客观失败标签。|

**优先放弃**。通用个性化计划、把语义放进 KT 再推荐、给常见错答写更长解释、单做手写转录及错误分类、一般性学生下一提交预测都有近邻。最可能残留的是三个更窄的比较，分别固定题单测个人证据、固定初始程序测后果、固定名额测不同事件的覆盖冲突。这个判断可被一篇采用相同观测单位与对照的前作推翻。

## 2　数据账本

“实读”表示本轮获取到数据层记录或表格，未必下载了所有媒体。“核卡”表示核到作者发布页、元数据或原文。NC 限非商业，SA 要求符合相同方式共享条款，均须按实际许可署名。协议条件、参加者用途限制与上游素材权利另算。下面的即用判断按本研究的非商业、局域网分析场景给出。**三条候选都不依赖审批库或将学生记录外发。**

### 2.1 数学、对话和真实试验

|入口|本轮核到的量与真值|许可、缺口与用途|
|---|---|---|
|[StudentBench 官方数据](https://huggingface.co/datasets/handshake-ai-research/studentbench/tree/304c8d63c726e72b60510bba3a44454fc0726721) · [论文与复算代码](https://github.com/Handshake-AI-Research/studentbench)|实读。2,383 名参与者，2,469 场 GRE，前后测各 27 道。主研究 AI 臂 1,139 数学、1,000 语文。另有 51 位导师的 2,028 次成对教案评审。|CC BY 4.0，卡要求评测数据勿入训练语料、报告污染。只做推理及统计。会话 ID 不等于跨科个人 ID。完整数据在目录内，网页预览只看见题库。**A**。|
|[Eedi 误解竞赛](https://www.kaggle.com/competitions/eedi-mining-misconceptions-in-mathematics/data) · [官方复盘](https://www.eedischool.com/us/blog/from-wrong-answers-to-real-insights-how-we-used-a-kaggle-challenge-to-map-student-misconceptions) · [图谱](https://huggingface.co/datasets/Eedi/Eedi-Misconceptions-Graph)|核卡。竞赛约 1,800 道训练题，专家标干扰项。图谱为 8,117 种误解、2,258 个构念、19,294 条边。|竞赛 CC BY-NC 4.0，按 Kaggle 规则取数。图谱 CC BY 4.0，不带学生作答。|
|[MIME 作者 CSV](https://github.com/scrosseye/mime_dataset/tree/5679ec0253bd9725de54774851274ef2192a70ad) · [MAP 条款](https://www.kaggle.com/competitions/map-charting-student-math-misunderstandings/rules)|实读 51,763 行。37,395 真人，14,368 合成。真人错选 12,129，15 个题号。|按 CC BY-NC 4.0 使用。可研究已写出的解释，跨题泛化能力有限。|
|[MalruleLib](https://github.com/sonkar-lab/malrulelib) · [自定义许可](https://github.com/sonkar-lab/malrulelib/blob/main/LICENSE)|实读 4,991 行、4,668 题面、101 规则、7,700 跨模板对。程序生成，已过滤规则与正答同值的例子。|非商用、署名、相同授权，禁止用于训练或评估商业或闭源 LLM。不能默认送 API。百分数例 23847a25 存 34，115 × 30% 应为 34.5，规则先单测。|
|[Eedi QATD-2k](https://huggingface.co/datasets/Eedi/Question-Anchored-Tutoring-Dialogues-2k)|实读 1,971 真实会话、68,717 条消息，卡报 1,073 学生、25 导师。|CC BY-NC 4.0。话语行为有模型预测，未给后测。[另有结局的赛事](https://platform.k12-ai-infrastructure.org/competitions/3/tutoring-outcomes/page/8/) 有独立用途时限。|
|[Bridge](https://huggingface.co/datasets/rose-e-wang/bridge) · [MathDial](https://github.com/eth-nlped/mathdial)|实读 Bridge 419/71/210，合计 700 个真实师生错处截段。MathDial 2,262/599 共 2,861，教师是真人，学生不是。|前者 CC BY-NC 4.0，有教师参考回复。后者作者仓库现为 CC BY 4.0，不能用作真人学习结果。|
|[MRBench](https://github.com/kaushal0494/UnifyingAITutorEvaluation) · [BEA 2025 文件](https://github.com/kaushal0494/UnifyingAITutorEvaluation/tree/main/BEA_Shared_Task_2025_Datasets) · [BEA 2026](https://sig-edu.org/bea/2026/papers/)|实读 v1/v2 为 192/200 条，来自 Bridge 的仅 53/55 条，ID 重叠 188。BEA25 开发 300 条、2,476 回复，测试 191 条、1,547 回复。BEA26 两项共享任务为英语词汇难度与德语短答评分。|仓库 CC BY-SA 4.0，源数据仍分别处理。不能把混合集算作独立真人会话。|
|[Asher 等试验](https://github.com/the-oak-lab/scaffolded-error-correction) · [论文](https://arxiv.org/abs/2611.20061)|核到 400 名成人，公开匿名结果与教学日志两个 CSV、编码表和分析脚本。|顶层未见明确数据许可证。适合查试验设计，暂不列可直接再用数据。|

**已杀掉的一个假大空间**。按 [实算](math_counts.txt)，只看明确误解的真人错选，给定题号与错选项，训练集众数在公开 test 已中 797/845。即使该子任务其余全修好，对全部 1,484 个真人错选也只影响 48/1,484 = 3.23 pp。45 个题目×选项格子中，第二大明确误解至少有 20 个样本的仅 4 格。题号 31774 的三种解释确实共存，不能用这一个案例替全库立题。此结论以已知“属于明确误解”为条件，区分解释是否提供充分证据仍有空间。详细近邻见[数学附录](math_notes.md)。

### 2.2 长期轨迹和可执行环境

|入口|规模与用途|许可与可取性|
|---|---|---|
|[Junyi 2018–19](https://www.kaggle.com/datasets/junyiacademy/learning-activity-public-dataset-by-junyi-academy) · [ZIP](https://www.kaggle.com/api/v1/datasets/download/junyiacademy/learning-activity-public-dataset-by-junyi-academy)|两次下载哈希一致。16,217,311 条记录，72,758 用户（卡写 72,630），1,326 个练习、25,785 个具体题 ID。时间 15 分钟一档，练习内有题序。|CC BY-NC-SA 4.0，匿名可取。**C**。勿与旧版 2015 的 722 个练习混算。|
|[ASSISTments 2009–10 修正版](https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010) · [统计表 1](https://arxiv.org/pdf/2208.12651#page=5)|表列 4,217 人、346,860 条、26,688 题。原站有一行多技能和一技能一行等口径。|有引用要求，未核到通用再许可。先固定版本和尝试主键。|
|[FoundationalASSIST](https://huggingface.co/datasets/ASSISTments/FoundationalASSIST)|核卡 5,000 人，3,395 题，1,722,169 次。零分可含先用提示后答对。|CC BY-NC 4.0 加人工审批和地域等限制。旧版本缺行及文本匹配警告见卡，不计即取。|
|[EdNet](https://github.com/riiid/ednet)|784,309 人，131,441,538 次交互，13,169 题、1,021 讲座。多粒度行为日志，不累加 KT1–4。|CC BY-NC 4.0，核仓库及 KT2 跳转，未下全包。|
|[DBE-KT22](https://doi.org/10.26193/6DZWOH) · [权利元数据](https://api.datacite.org/dois/10.26193/6DZWOH)|1,361 名大学生、167,222 次、212 题、98 个知识点，见上表统计来源。|openAccess 加自定义条款，ADA 落地页本次未通，暂缓。|
|[Duolingo HLR](https://doi.org/10.7910/DVN/N8XJME) · [SLAM](https://sharedtask.duolingo.com/2018)|前者约 1,300 万词条记录，实读前 50 万行，按会话汇总。后者 6,000 多人、逾 700 万词。|均 CC BY-NC 4.0，前者[直链](https://dataverse.harvard.edu/api/access/datafile/3091087)全包超时，后者需 guestbook。|
|[PyMETA v2 快照](https://huggingface.co/datasets/CircleCat/pymeta/tree/db66bd04916cdbefee9ad66774b4598e5f2a3ba0) · [已知问题](https://huggingface.co/datasets/CircleCat/pymeta)|实读 48,646 份 Moodle Python 提交、579 人，153 个题号归到 75 题组。含题、预填代码、编译信息和逐测记录。|CC BY-NC 4.0。**B**。测试集 9 个题号均有同题在训练集。必须重分。|
|[CodeStream](https://data.mendeley.com/datasets/n77t7z9zcr/1) · [ZIP](https://data.mendeley.com/public-api/zip/n77t7z9zcr/download/1)|实读 5,482 提交，202 人、46 题。C / Java / C++ 各 2,112 / 2,086 / 1,284 份。1,043 编译错误，1,656 Wrong Answer。|[CC BY 4.0](https://api.datacite.org/dois/10.17632/n77t7z9zcr.1)。跨语言验证，先核逐测是否被提前终止。|
|[ProgFeed](https://github.com/umass-ml4ed/progFeed-dataset-public/tree/e020c7c013187dba7b4130991eadc539d115526a) · [原文](https://proceedings.mlr.press/v339/heickal26a.html)|215 人、17 个 lab、6,693 份提交。实读 17,385 条函数/测试记录。|CC BY 4.0。lab05/06/07/09 有随机干预，区分分配与实际下发，不能把测试行当学生。|
|[CodeWorkout Spring 2019](https://splice.cs.vt.edu/datasetcatalog/item/7) · [DataShop](https://pslcdatashop.web.cmu.edu/Files?datasetId=3458) · [ProgSnap2](https://cssplice.org/progsnap2/index.html)|目录 413 人，[论文 §4.1](https://educationaldatamining.org/edm2023/proceedings/2023.EDM-long-papers.3/) 分析 410 人、50 道 Java 题。ProgSnap2 是事件交换格式。|需注册，未确认自由再发布。总通过比例不能替代逐测向量。|
|[CodeInsight](https://huggingface.co/datasets/CodeInsightTeam/code_insights_csv/blob/main/README.md) · [表 1](https://arxiv.org/pdf/2609.00940)|3,286 人，394 题、3,888 个测试，3,074,795 份 C++ 提交。|院系审批与教育用途限制。大而有力，不能押在第一天。|
|[TutorTrace](https://github.com/divadbaroon/TutorTrace_dataset_and_benchmark/tree/uist) · [论文](https://arxiv.org/abs/2608.26184)|480 名学生，317 名使用 AI，约 18 万遥测事件、1,386 次 AI 交互、13,633 个自动行为段。|[Croissant](https://github.com/divadbaroon/TutorTrace_dataset_and_benchmark/blob/uist/croissant.json) 写 CC BY 4.0，[datasheet](https://github.com/divadbaroon/TutorTrace_dataset_and_benchmark/blob/uist/datasheet.md) 仍写待确认，先不列绿灯。|
|[Socratic Debugging](https://huggingface.co/datasets/taisazero/socratic-debugging-benchmark) · [原文 §3](https://aclanthology.org/2023.bea-1.57.pdf)|86 段主对话，人工编写的教程。|HF 标 MIT。不能用来估计新手真实下一步。|

### 2.3 手写、草稿和课堂

|入口|实物和可评分单位|决定|
|---|---|---|
|[ScratchMath](https://huggingface.co/datasets/songdj/ScratchMath) · [AIED 2026 原文](https://bbsngg.github.io/ScratchMath/paper/ScratchMath_AIED2026.pdf)|两个 Parquet 可下载，卡和表 1 为小学 1,479、中学 241，七类错误。人机预标加专家审核。|CC BY-NC-SA 4.0。构造阶段 Part I 每题相同学生答案仅留一例。表 3 的 83.9 与 57.2 是跨任务平均，不能当七分类差。|
|[DrawEduMath](https://huggingface.co/datasets/Heffernan-WPI-Lab/DrawEduMath/tree/main/Data) · [NAACL 2025](https://aclanthology.org/2025.naacl-long.352/)|实读两份 CSV，2,030 幅、188 题。卡报教师 QA 11,661、合成 QA 44,362。带模型答案 CSV 的 QA_Teacher 直接计数 11,692，含 2,030 条固定错误问句。|CC BY-NC 4.0，遵循[责任使用指南](https://sites.google.com/view/e-trials/resources/guidelines-for-drawedumath)。计数差未归因。图片另取，不把教师文字直接当像素事实。|
|[Watching the Work](https://huggingface.co/datasets/precedentbrute/watching-the-work) · [作者说明](https://github.com/nachiketdk/proactive-ai-tutoring)|核卡。记录 255,984 帧，实际公开 201,882 帧，117 位成人、699 条打开的练习轨迹、778 次作答、4,145 条消息，只有 10 道辅导题。|MIT，核数据卡和作者 README，未下 12.8 GB 图包。可做时序验证，按人和题计样本。|
|[EDU-CIRCUIT-HW 数据](https://doi.org/10.35090/gatech/81252) · [作者发布说明](https://github.com/gt-learning-innovation/CIRCUIT_EDU_HW_ACL) · [ACL Findings 2026](https://aclanthology.org/2026.findings-acl.751/)|1,334 份真实手写解答并集，专家修订转录和评分。|[DataCite](https://api.datacite.org/dois/10.35090/gatech/81252) 的 rightsList 为空，项目因教材版权未附全题。放二线。|
|[TalkMoves 实际文件](https://github.com/SumnerLab/TalkMoves/tree/main/data) · [许可](https://github.com/SumnerLab/TalkMoves/blob/main/LICENSE) · [LREC](https://aclanthology.org/2022.lrec-1.497/)|实查文件树。191 + 376 = 567 个原课次文件，汇总表 504/63。带对话行为副本不能再加。|CC BY-NC-SA 4.0，真实数学课堂发言，适合话语研究，未验证个体后测。|

**多模态的反证**。[Lucy 等，BEA 2026 §6 表 3](https://aclanthology.org/2026.bea-1.5.pdf) 已检查错误作业上模型读错的细节有多少恰好对应同题典型正确作业，四个模型占错误答案的 29.23%–35.19%。[When VLMs ‘Fix’ Students，EMNLP 2026](https://aclanthology.org/2026.emnlp-main.476/) 已专测手写数学转录时擅自改错。再做一道“模型把学生的错式读成正确式”的题不值得占第四个名额。

## 3　A｜新生成的题对这个学生有多难，个人错题史究竟增加了多少信息？

**失败现场。** 一位导师已为一个人写好一小时练习单。备课时必须知道哪块要留出讲解、例题和纠错时间。学生总分可解释甲为什么整体弱于乙，却无法告诉导师同一个人在哪一块更吃力。新生成的题往往尚无第二个人做过。与此同时，题面本身可能已经泄露出题器对学生的判断。直接向预测器加入整段历史，即使涨分，也可能只读出了人群能力、出题器风格或练习顺序。

[本轮实算](sb_pairs.txt)。`gre_quant/ai_arm_gemini-3.5-flash-low/task_id_0098` 的三道 MCQ 首题，11590 连续百分比变化、11592 绝对值比较均标中等且首答错，11594 圆内接正方形标难且首答对。对照 `gemini-3.6-flash-low/task_id_1195` 的四道数值题，只有标难的 124082 首答错。两例均无同题首答前学生消息，不能排除导师已说过话。它们说明排序会反转，不足以解释原因。

**可推翻的主张**　控制住出题器、题面、解答、顺序和学生总分后，学生在前测中具体做错哪些步骤，仍能预测这份新题单内部的相对失败风险。最强替代解释是题目的通用难度已经够用。直接判别是把该生记录换成同卷同分他人的记录，题单、预算、题目顺序保持不动。

### A1　最近的工作怎样缩小主张

|论文与位置|已经完成|还需区分|
|---|---|---|
|[StudentBench: AI and human tutoring yield equivalent GRE learning gains，arXiv 2609.28470](https://arxiv.org/pdf/2609.28470)，§2、§4.1、附录 A.5、F.1|真实随机分配，真实前后测，专家已经评了练习难度与适配，出题时已提供前测。|同一份题单在开课前能否定位同一个人的相对薄弱点。原研究的难度字段没有承诺是个体失误概率，不能据其失败批评原作者。|
|[Student Use of LLMs and the Limits of AI-Generated Question Difficulty in Data Science Courses，arXiv 2609.27063](https://arxiv.org/abs/2609.27063)，摘要|311 道实际部署题，7,888 次响应。标称难度与经验难度的 Spearman ρ 仅 0.06。|已否定“发现 AI 难度标签不可靠”这条贡献。只保留同一个人内部、真实新题和等能力换史。|
|[Measuring Optimal Challenge: Trajectory-Based Difficulty Alignment in Open-Ended Language Tutoring，BEA 2026](https://aclanthology.org/2026.bea-1.46/)，摘要|1,566 个动态英语练习。由作答、出错、困惑、支架把挑战分三档，已有后续成功预测。|这里严格在这节课开始前评分，不能用练习中已经发生的行为。|
|[A Unified Response Framework for Questions and Tutoring Dialogues，arXiv 2610.19532](https://arxiv.org/pdf/2610.19532)，§实验、表 1–2、Limitations|**最强直接对手**。文本题难度、学生动态能力、导师子任务统一到 IRT。表 2 联合模型在 Eedi / Khan 的 AUC 为 0.637 / 0.598，已含未见题评价。|不能声称首做文本冷启动。单一能力若对同人所有题加同一个偏置，则排序不会变化。必须对多维能力和内容交互证明增量。对方的跨人 AUC 不可与本轮同人一致率比数值。|
|[Interpretable Difficulty-Aware Knowledge Tracing in Tutor-Student Dialogues，BEA 2026](https://aclanthology.org/2026.bea-1.43/)，表 1；[Behavior-Aware Item Modeling via Dynamic Procedural Solution Representations for Knowledge Tracing，ACL Findings 2026](https://aclanthology.org/2026.findings-acl.1125/)，摘要|前者建模下一导师任务与学生状态。后者已用解题四阶段表示并按学生条件路由。|把题解分步、加历史的形式已经存在。须证明哪个个人证据改变了哪两题的排序，并能破坏或恢复该差异。|
|[Personalized Exercise Recommendation with Semantically-Grounded Knowledge Tracing，NeurIPS 2025](https://neurips.cc/virtual/2025/poster/118813)；[KT4EQG: Personalized Exercise Question Generation via Knowledge Tracing，arXiv 2605.23933](https://arxiv.org/pdf/2605.23933)，§4、表 1|已有语义 KT 选题、从知识状态出题和未见题推广。后者的练习后状态通过 KT 更新估计。|本问题只用原本已生成、真人已作答的题。未观测的题不补标签。若要主张重新排课有效，另需前瞻干预。|

### A2　分母与天花板

数据版本、过滤和控制见 [sb_probe.py](sb_probe.py) / [日志](sb_probe.txt)、[sb_pairs.py](sb_pairs.py) / [日志](sb_pairs.txt)。只取主研究 `gre_quant/ai_arm_*`。按计划每概念第一道题，用 `practice_problem_id` 连实际轨迹。要求实际该概念最早展示的也是它、首份提交号为 1、MCQ 或 SPR、系统有布尔判分。4 个非正常人类臂目录不纳入两科 AI 臂。发现两条首见提交编号大于 1 的数学记录，按缺测处理，其中一条在首题候选。判分代表该平台记录下的结果。没有把未展示或未回答算成正确。

- 1,139 场共 5,544 个概念，合格 5,011 道首题，首答错 1,718。按题干转小写压空白、选项、题型、答案键共 4,587 个键，其中 4,352 个只出现一次。相同模板换数仍可能重复。
- 主指标为同一节课里，所有一错一对的题对中，给错题更高风险记 1，平分记 0.5，先课内平均再课间等权。782 场有 3,688 对，771 对错题反而标得更容易。其余 357 场无法贡献这种比较，另用全部有标签题的 Brier 分数检查选择偏差。不能把 3,688 对当独立学生。
- 原难度 52.82%，计划优先序 53.80%，时间分配 52.62%，题解字符数 58.11%。后者比原难度高 **5.29 pp**，按场配对正态近似 95% 区间 [2.95, 7.63]。13 个配置里 11 个差值同向，Gemini 3.1 Pro high 与 Opus 5 high 反向。GPT-5.5 Pro med 组 59 个可比会话分别为 49.36% 与 54.86%，小组不作显著性结论。
- **固定候选上限**。每节课只能整套选择“按原难度”或“按题解长度”其中之一。事后看标签选更好者得 68.46%，较较强单规则多 **10.36 pp**。其中 258 场原难度赢、370 场长度赢、154 场打平。它排除了两套排序完全相同，不能证明事前可选。扩大成七条规则，事后上限 87.69%，这个更松的数字不作立项依据。
- 同题型且同难度的 517 场、1,015 对，长度仍有 56.67%。只留唯一键的 707 场，58.41% 对 52.66%。**最不利证据**是剔除同题首答前有学生聊天的题，372 场中 56.70% 对 56.09%，差仅 0.60 pp，区间跨零。可见题解长度也可能追踪了对话需求。完整展示且都有判分的 824 场，如果先备一份纠错材料，选最高标称难度首题命中 37.05%，最长解答 43.26%，后见 75.36%。该辅助指标不强设真实教师只能准备一份。
- 原论文 F.1 另报数学 21,769 道已答练习中 523 道被学生质疑。质疑不等于错键。必须在评分端核对键和预先剔除争议项的敏感性，尤其注意题解长、题意不清和错键可能相关。

### A3　Day-1 证伪协议 [待跑]

1. **输入冻结**。按 `sha256("scout-A-v1/"+会话目录)` 排序，在 13 个配置中按比例取 450 场，不看结局。开课前提供每概念首题的题干、选项、键、题解、格式、原难度、次序、分配时长。前测以 `question_id` 连接该卷题库，保留 27 题的题型、知识点、子技能、对错、学生选择、正确选项、耗时并标缺图。数值题直接用平台对错，禁从字符串重判。不给教案自述、学生摘要、出题器引用的错题号、课中消息、实际展示标记和后测。题单在所有条件中完全相同。指令要求逐题输出首答被判错概率，保留全部分数。
2. **强对照**。CPU 同时报原难度、长度、先后顺序、时间、题型、长度与题型组合、按前测各技能加一平滑错率匹配题目。Qwen3-32B 同模板四臂，①题单与总分，②同卷同分另一人的前测，③本人完整前测直接预测，④本人前测，先在题解中找不可绕开的操作，再只对有同类个人反证的操作提高风险。每臂同解码上限。给④另做一次同分换史，须与②使用相同他人，按同卷同分哈希循环错位，单例只缺换史比较。Mistral-Small-24B 重跑①③④。手写的多维能力对照和分步提示不冒充训练过的 URF-QD / BAIM。若过门再在获准的外部数据上比完整实现，StudentBench 本身不训练。
3. **评分**。评分方一次性解封，报告主指标、Brier、完整课次 Top-1、题型内、未先发问、不同生成器及近重复簇剔除。前 60 个哈希抽中的不同意排序题对人工盲核键，双人意见不一致保留并单报。任何初始第一题的答复都不喂给其他题。有效样本少于 260 场，或同型同难度少于 150 场，记未决。
4. **Go 必须同时满足**。④比最强可用基线（包含③）高 ≥4 pp，④比自身换史高 ≥3 pp，两项配对区间下界均正。固定四个强对照的每场最佳整套排序相对最佳单臂上限 ≥8 pp。题型内与未先发问切片均同向，第二模型的增量同向，Brier 不恶化超过 0.01。**Stop** 若上限 <5 pp、④换史损失 ≤1 pp、无历史的最强臂与④相差 ≤1 pp，或控制题键错误后增量消失。中间情况不训练。③已有明显个人效应而④不胜时，只保留现象，撤回方法。
5. **预算**。450 场 × 8 次 × 最多 4,096 输入、128 输出，合计 ≤1,475 万输入、46.08 万输出 token。本地批推理按有效 300 输入、20 输出 token/s 串行折算约 20 小时，加数据与抽核约 1–2 天，API ¥0。先测 20 场吞吐，禁静默截掉整题，超长时共同压缩为各题前 160 字题解并单报。不得给长度规则使用截断后的长度。

**过关后的最小方法**。每题一个通用风险，叠加一个来自本人前测、按同操作证据量收缩的偏差。没有证据就退到通用风险。以“能否预测哪些题对会因这个学生而翻转”为主图，不能仅报 AUC。最大死穴是每份题单只给了一个人，换史只能识别预测信息，无法观察别人真做同一份题；下一阶段须用共有题和真人响应复查同题跨人排序，争取小规模随机备课试验。**主会押注 15%–25%**，若只有长度信号则低于 5%。

## 4　B｜当前程序编译不过，导师预告的下一处故障能否经得起真人小改？

**失败现场。** 改一个全角冒号就能重新运行，但导师是否应接着说“下一步检查函数定义”？真实 `attemptstepid 12262→12263` 改完仍有 NameError，`251957→251966` 做同种字符修改后五测全过。两例是不同程序，不能据此声称同一程序存在两条相反路径。真正的风险在于导师习惯顺手改掉语义错误，或按自己选的一条语法修法虚构第二个故障。学生收到一条在自己版本上无法复现的提醒，就要追查一个可能不存在的问题。

**可推翻的主张**　只看当前程序，给出一项明确的小改条件、一条之后仍会失败的测试或异常。若将条件换成学生后来实际做的小改，这条提醒应尽量保持成立。最强替代解释是随便取第一种能编译的局部修改，再运行测试就已足够。评估要同时防止为了预测得像学生而故意推荐差修法，所以工具只能为导师提供**条件诊断**，不自动给学生交补丁。

### B1　最近的工作怎样缩小主张

|论文与位置|做到哪里|必须额外证明|
|---|---|---|
|[PyMETA: Evaluating Student Code Diagnosis on and Beyond the First Execution Error，arXiv 2606.30610 v4，NeurIPS 2026 Trust-AI-Eval workshop](https://arxiv.org/pdf/2606.30610)，§5–6、表 4–5|最直接。97 个专家迭代修改并运行的多错误集，四模型整集命中 43.3%–48.5%。45 个无逻辑错的精选例上，多标签输出中 46.7%–57.8% 多报该类。提示已要求先修显式错误再查逻辑。|专家修法与真实改动的诊断差异。不能把 97 例结果外推至全库，也不能再卖“首个发现后续错误”。|
|[Learning Code-Edit Embeddings to Model Student Debugging Behavior，AIED 2025](https://doi.org/10.1007/978-3-031-98465-5_12) · [作者稿](https://arxiv.org/abs/2502.19407)|已用相邻提交及逐测信息做个性化下一步编辑与重建。|堵住“预测一下学生怎么改”这条捷径。主结果必须是**后果**，尤其无端警告。|
|[Syntax Repair as Language Intersection，arXiv 2507.11873](https://arxiv.org/abs/2507.11873)；[Direct Repair Optimization，BEA 2025](https://aclanthology.org/2025.bea-1.41/)|固定距离内合法语法枚举和教育代码修复训练都有前作。|需给单修复和候选执行投票同等工具，单纯增加搜索不算贡献。|
|[A Dataset for Modeling Iterative Problem-Solving，EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.2179/) · [作者稿表 1、7](https://arxiv.org/pdf/2609.00940)|真实 C++ 轨迹、逐测、下一次迭代表现，RSSM 四个课程单元有三个最优。|只猜下一提交分数或错误类不成立。需要给出具体的、可执行且在真人小改上仍成立的失败证据。|
|[A Risk Adaptive and Evidence-Constrained Framework for Generative AI Feedback in Programming Education，arXiv 2609.29874](https://arxiv.org/abs/2609.29874)；[SocraticRepair: Planning-Guided Socratic Tutoring for Program Debugging and Misconception Repair，arXiv 2610.15204](https://arxiv.org/abs/2610.15204)|前者已做 2,993 个失败状态的持续失败预测和证据约束，后者已做规划型调试提问。|要区别当下已有证据和改动后才出现的证据。问句是否好听无关本轮判分。|
|[A Classroom Study of LLM-generated Feedback Intervention in Introductory Programming，2026 PMLR 339 workshop](https://proceedings.mlr.press/v339/heickal26a.html)；[It's Complicated: Factors Influencing the Effectiveness of LLM-Generated Feedback in a Live Programming Course，arXiv 2610.25244](https://arxiv.org/abs/2610.25244)|前者有反例、自然语言与对照。后者报告更长反馈与后续表现的关联。|预告一处后果已足够。没有证据说明把所有潜在错误灌给学生更好。|

### B2　真实分母与已经发现的反证

[实测脚本](pymeta_probe.py) · [计数](pymeta_probe.txt) · [追加 AST 核验](pymeta_ast.py) · [结果](pymeta_ast.txt)。剔除作者提示存在题面版本、模板或参考问题的 215/241/519/236/2923，过滤沙箱失败。按 `attemptId` 内 `attemptstepid` 排序，取相邻已收录版本。没有独立时间戳，不声称覆盖中间所有操作。状态 2→1、恰改一行、总行数不变、SequenceMatcher 差异段两端较长长度求和为 1–3。这里含未来过滤，回答的是**后来确实只做小改并运行成功**的条件问题。

|检查|本轮实际读数|能得出的结论|
|---|---|---|
|真实后果|1,724 对，392 人、71 题组。全过 753，运行完但有错 586，其他运行异常 385。1,101 对有多测。|56.32% 修改后仍有故障。逐测向量零位数与失败计数无冲突。这个比例不等于导师误诊率。|
|固定池|Python 3.9.6 按 Unicode 规范化、局部标点、缩进、替换等顺序取前 8 个能编译的不同版本。首个匹配真人源码 679，池内有 1,019。|19.72 pp 是源码覆盖空间。无候选 228 对应保留在分母。|
|结构等价|忽略位置的 AST 首选匹配 781，前八 1,129，差 **20.19 pp**。997 个样本有多种不同 AST。|结构空间确实存在。相同 AST 对不同环境和输入并不保证同结果。|
|后果能否从存档验证|只在评分端按同题号与 AST 查已存运行记录。19,144 个键中 2 个有冲突。首选仅 830 例有唯一已知后果，790 例命中。池中 1,143 例出现匹配后果。|**最不利证据**是首选已知错且另一候选已知对仅 12 例。只有 493 例全池有记录。不能把缺记录的候选当错，也不能把 1,143−790 当可提升量。查表可能命中本人后续记录，绝不作可部署预测器。|
|同源程序自然分叉|同题号、同源码且跨学生复现仅 49 组、167 条。后果分叉只有 11 组、49 条。|已停止只研究完全同源分叉的想法。也不能从 12 个可见反转推断未执行的分支一定有空间。|

**保留条件**。这条的结构上限大，最关键的诊断上限仍缺。若 PI 坚持每个方向必须已有下游可达空间才进正式候选，它当前只能在预筛栏。优先用 CPU 直接把空白填上。

### B3　Day-1 证伪协议 [待跑]

1. **第一道门只动执行器**。先哈希抽 100 对。按题号核实测试版本，仅从记录中白名单提取测试 ID、测试代码、标准输入、预期输出和布尔结果。原始判题对象还有服务配置字段，不复制到日志或模型，禁用带对象实例化的反序列化。学生提交仅在无网、无宿主目录挂载、短生命周期、限时限内存的隔离执行器里跑。先重放真人小改后的程序，与记录逐样本比对完整向量，要求 ≥95% 一致、测试顺序可对齐。达不到便停止，不改用模型猜分。
2. **固定对象和预算**。以题组及用户的独立哈希划分，各留 80% 作审计，交集抽 400，≥30 个题组、≥120 人。其余两边同时在开发侧者供检查输入，不以原分割作独立证据。只给题面、起始模板、当前源码、编译信息。去掉参考答案、未来改动、历史评测对象。离线评分另取至少 200 个按当前编译错抽的未筛选事件，报后续缺失、大改、未运行、筛选覆盖。不能当部署主张。
3. **先算真正上限**。冻结前八候选，运行全部，记录细错误类和逐例通过位串。对每人每题，分别测第一可译、最少更改、众数后果、离原 AST 最近的可解析结构代理（保留原词元最长）、Qwen3-32B 按 PyMETA 原提示先诊断，以及 Qwen 单个最小改动后执行。各工具臂看到相同测试接口。准确率分母包含构造失败。封闭池的后见命中与最强单修复比较；若单修复已 ≥93% 或池内余量 <8 pp，立即停。模型自由生成超出固定池时，单列与扩池对照，不能混称固定池上限。
4. **只有余量 ≥12 pp 才测机制**。在同一池比较 Qwen 直接选修法与“按改动保守程度给后果投票”。Mistral-Small-24B 独立复查。主判为与真人下一版的具体异常类（或 LogicError / No error）及完整向量联合命中。另要求给出最早失败测试 ID，必须在所指候选和真实版本上都失败；全过则不能预告有错。单列真实全过者误报率、多测试层和有效修复覆盖。**Go** 要求相对包括执行投票和直接模型在内的最强对照净增 ≥5 pp，按用户与题组分别聚类的区间下界都正，全过者误报不升，多测试层同向。只改善源码匹配、不同修法常给同后果或只在单测题成立均 Stop。余者未决。
5. **预算**。400 × 8 个候选，另加真人重放及单修复，先按每程序含测试启动 3 秒估约 4 CPU 小时，可并行。每例至多 3 次 Qwen 加 1 次 Mistral，每次 2,048 输入、256 输出，≤328 万输入、41 万输出 token，约 9 小时模型时间，隔离环境已有时 1–2 天，API ¥0。没有执行隔离条件就不放行。当前机器只做了编译和静态核验。

**过关后的最小方法**。先把不同局部改法按可执行后果分组，按保留原词元、改动位置距报错点的简单先验聚合，返回一个条件和一个可复现反例。用均匀权重、只按编辑距离和去掉执行三项消融。不要给没有时间戳的跨题记录伪造个人先后顺序。若投票已经足够，就没有新算法故事。**主会押注 8%–15%**。最大死穴是编译加运行把问题解决了，且学生收到建议后会走别的路径。离线结果无法回答是否更快学会调试。

## 5　C｜混合辅导的检查名额给了谁？失分排序与跨题反复尝试的冲突

**场景与边界**。在有自助提示的学习平台，老师或 AI 助教可以为少量回访事件预备一次主动检查。按失分风险排，可能集中在已经会主动调取提示的人身上。另一类人两道不同题都多次尝试却没有点提示。后者可能在认真探索，甚至学得更好。当前主张只涉及**两类客观事件的覆盖冲突**。如果无法证实额外检查有教育价值，只可作为资源分配的审计问题。10% 是容量敏感性实验中的工作点，没有材料证明平台实际配额是 10%。

**先保留一次失败**。[先前独立检验](logs_notes.md) 固定同一学生，挑一项明天会碰到问题的练习。互补分组 14,716 组，首题无提示多尝试命中差 +1.51 pp，区间 [1.10,1.92]，未过 2 pp 门；均匀抽一题只 +0.924 pp，未过 1 pp 门。**该方案已停。** 下列问题按跨学生名额分配重新定义，仍然是看过数据后的探索，不能借更换分母宣称挽救了第一次检验。其价值取决于控制练习组成后能否成立。

### C1　近邻和最强反证

|论文|已做|剩余主张|
|---|---|---|
|[Who to Help? A Time-Slice Analysis of K-12 Teachers' Decisions in Classes with AI-Supported Tutoring，EDM 2025 poster](https://educationaldatamining.org/edm2025/proceedings/2025.EDM.poster-demo-papers.276/index.html)|分析 AI 支持课堂中教师关注哪些学生，说明注意力分配确有实际使用者。|在回访开始前基于历史预报，不使用学生当下行为。|
|[Improving Hybrid Human-AI Tutoring by Differentiating Human Tutor Roles Based on Student Needs，EDM 2026 full](https://educationaldatamining.org/edm2026/proceedings/2026.EDM.full-papers.266/index.html)，摘要|635 人，按同年级州考中位数划主动或按需支援。|已占“弱者主动、强者按需”。只检验固定容量下以往掌握风险与求助习惯如何冲突，不借其效果证明我们的规则。|
|[Not all who avoid help are lost: The relations between help avoidance and performance in a digital learning platform，Contemporary Educational Psychology 2026](https://doi.org/10.1016/j.cedpsych.2026.102505)，摘要与 Highlights|**最强反证**。ASSISTments 中阈值规则混合了策略性坚持与无效坚持，部分坚持模式与更好成绩相关。|不能把未用提示定义成“拒绝求助”，也不能把它当干预收益。必须另核后续不同题的表现。|
|[Correctness Is Not Homogeneous Evidence: A Correctness-conditioned Evidence-aware Knowledge Tracing Model，arXiv 2608.22267](https://arxiv.org/abs/2608.22267)；[Modeling Hint-Taking Behavior and Knowledge State of Students with Multi-Task Learning，早期先例](https://easychair.org/publications/preprint/DHfn)|已有利用作答时间、提示和尝试次数区分答题行为的 KT，也早有提示与知识联合建模。|仅增加提示特征或两个输出头没有新意。需要画出同一失分覆盖下能否额外覆盖跨题持续事件。|
|[A Risk Adaptive and Evidence-Constrained Framework for Generative AI Feedback in Programming Education，arXiv 2609.29874](https://arxiv.org/abs/2609.29874)，摘要|已在编程里按容量校准干预，固定阈值选择 17.8% 状态并捕获 25.2% 的持续失败。|容量曲线本身已有人做，新增点只能是平台内求助机制导致的系统性错配及受约束的纠正。|
|[Examining Variation in How Guided AI Tutors Resolve Student Impasses，arXiv 2609.38346 v2](https://arxiv.org/pdf/2609.38346)，表 1–2；[Temporal Smoothness Doubly Robust Learning for Debiased Knowledge Tracing，IJCAI 2026](https://ijcai.org/proceedings/2026/415)|分别研究已发生的困境与选择性观测。|只在实际打开练习的回访上评估。不能估计未回访者、未做题或改换干预的反事实。|

### C2　本轮从原始日志算到哪一步

[数据建表](junyi_probe.py) · [队列脚本](junyi_queue.py) · [完整输出](junyi_queue.txt)。同人同练习上一次练习日用过提示，距上次最后记录 24 小时到 30 天。以当天该练习第一道题的开始作为评分时点，只用前日及更早记录。题序按 `problem_number`，不按文件顺序。2,865,684 个人×练习×日组只发现 2 组题号不唯一并剔除，跨日题号逆序与最小号不在最早时间桶均为 0。所有筛选在评分端重建。

- Y 为首题 `is_correct=False`。Z 为首题 `total_attempt_cnt>1` 且 `is_hint_used=False`。R 为 Z 在同日同练习紧接的第二题再现，且两题 `upid` 不同。未观察到第二题时按“未记录 R”计数，并单报第二题存在的条件结果。R 既不表示最终答不出，也不排除学生从别处得到了帮助。
- DuckDB 1.4.5 的用户哈希偶数且早于 2019-02-01 建练习先验；奇数且自该日起做探索。共 75,226 次回访、9,266 人、1,281 项练习。首题 Z 有 5,645 次，其中 5,263 有不同的第二题，841 次 R，占可观察者 15.98%。首题未失分且不用提示时，下一道不同题 Z 仅 7.05%。这是相关性。
- 按周取风险最高的 ⌊10% × 当周回访数⌋，共 7,507 个位置。仅用于离线比较，不声称实时知道一周名单。Y 规则把该练习其他人历史、本人上次该练习日、本人全部过往的平滑失分率相乘。Z 规则换成相应无提示多尝试率。最简单的局部规则只用前一次练习日 `(Z 次数+1)/(题数+10)`。所有候选同分按固定哈希破同分。

|同为 7,507 个检查位置|首题失分 Y|首题用过提示|首题 Z|跨题 R|R 命中率|
|---|---:|---:|---:|---:|---:|
|三项失分率相乘|5,384|4,714|603|119|1.59%|
|三项 Z 率相乘|3,659|2,197|1,348|334|4.45%|
|只看上次该练习日 Z 率|3,445|2,033|1,332|320|4.26%|
|失分分数乘局部 Z 率平方根|5,085|4,098|902|207|2.76%|
|事后知道 R，只追 R|无实用意义|同左|同左|841|11.20%|

**为什么还值得一次 CPU 验尸**。同预算确实能多找到 215 个跨题事件，相对简单直接 Z 规则仍有 507/7,507 = **6.75 pp 的无约束后见空间**。但多找到 215 个的代价是少覆盖 1,725 次 Y，简单局部规则距三项 Z 规则只有 14 个事件。按同练习同周分别取前 10%，剩 2,264 个位置，Y / Z / 局部规则分别捕获 44 / 63 / 50 个 R，差缩到 0.84 pp。还改变了可纳入的练习组成。**未证明同等 Y 覆盖下还有足够空间。** 如果效应完全来自更换练习、重复活跃用户或一个简单计数器，应终止。

### C3　Day-1 证伪协议 [待跑]

1. **首小时不调模型**。重新从 ZIP 建表。使用新哈希盐 `scout-C-20261217` 切学生，前期参照用户与后期评估用户严格分开，按周滚动，测试窗最后 8 个完整周。原数据总体已见，属内部确认。用上周之前的记录确定阈值与平滑量，在 5%、10%、20% 预算比较，主位 10%。另做每人每周只取首次、同周同练习、第二题可见三项敏感性。匹配实验和原比较均在相同可纳入样本上重算。未来周规模、当前题用时、题量、提示、第二题是否出现均不入模。
2. **先算受限上限**。每周令容量为 K，基线命中 Y 数为 B，设最少保留 ⌈0.98B⌉ 个 Y。评分方把事件分成 Y∩R、仅 Y、仅 R、二者皆无四格。先取交集，再预留足够仅 Y 名额，剩余取仅 R，得确切后见 R 最大数。当前样本 R 蕴含 Y时，可直接先取全部容得下的 R，再补 Y。**这仍不说明可预测**。另把历史各规则的整周名单当有限候选，仅在满足约束的名单中计算最优上限，禁止拼接事后逐样本标签。
3. **对照**。历史 Y、直接 Z、局部 Z，另加直接 R 的同维平滑查表、同练习近邻、个人近三日衰减、按 Y 与 R 估计量作线性组合的验证集最优权重。所有对照同享练习先验与全人历史。候选只在原名单边缘交换预估 Y 风险相近但 R 风险明显不同的记录。对照包括直接按 R 换人。先在同练习和相似历史活跃度内打乱求助史，预测任何超额收益应衰减。上周阈值用于流式复查，超额流量另报实际名额。
4. **Go 同时满足**。至少 3,000 个检查位、250 个 R。等 Y 约束下规则候选上限距最强单规则 ≥2 pp，新规则比最强受限对照提升 R 命中 ≥1.5 pp 且相对提升 ≥30%，按学生与周分别重采样区间下界均正。同练习及每人首次两层均 ≥1 pp，换史后优势减半，后续不同题失分覆盖不降。**Stop** 若受限上限 <1 pp、局部计数或简单线性组合在 0.5 pp 内、同练习优势消失、保 Y 后无法改善，或只有把失访都当好转才有效。置信度不足则未决。
5. **成本**。DuckDB 约 3 GB 工作内存，预留 10 GB 磁盘，CPU 预估 1–4 小时。只有过 CPU 门再用 Qwen3-32B 作直接和分解两个对照。输入相近 Y 风险的两条记录、中文练习名、近三练习日统计、间隔、个人与同题先验，问哪条更可能出现 R，禁止提供生成的学生行为。3,000 对 × 2 臂 × 800 输入、32 输出，≤480 万输入、19.2 万输出，约 7.1 小时，API ¥0。

**若幸存**。只保留一条规则，在维持总风险覆盖的可行范围里做边缘交换。最大死穴是这个目标没有实证支持的干预收益，且历史计数已相当强。若不能用第二平台或真实随机分配补证，判作教育数据研究。**主会押注 5%–10%**。这也是我把它排在最后的原因。

## 6　交给第二轮的可复核决定

### 共同约定

- **证据隔离**。现有全量统计都算开发证据。A 已冻结抽样而非盲测，B 的官方切分有重复题，C 的交叉分组仍共享平台。正式结论另需未用于选择规则的外部数据或受控实测。看过的结果不能换名字当测试集。用同一输入、同一分母、相同调用和执行预算。保留短路、超时、无输出和负向消融，运行前记录模型快照、模板、分词器、上下文、解码参数、并发和评分器哈希。禁用按答案好坏选择重跑。
- **统计判据**。Day-1 各臂同样本，温度 0，Qwen 关闭思考模式以守住输出预算。模型只交预测。评分端以 5,000 次配对聚类重采样给双侧 95% 区间，种子 20261217。多个对照取最强时每次重采样都重算最大值。B 按用户与题组分别重采样，C 按学生和周分别重采样，取更保守的判断。只有 Go 条件全满足且无 Stop 才给第二轮预算。样本不足或区间无法区分，单列未决。报告中的现有正态近似区间属于探索描述。
- **花费**。本轮实际只下载公开资料并做 CPU 统计、编译与静态匹配，未调用外部付费模型、未训练、未执行学生源码。Day-1 的 GPU 时间按 300 输入和 20 输出 token/s 推算，串行相加，不是集群实测速率。用现有集群的外部 API 支出为零，GPU 占用和人工时间仍是成本。集群或沙箱配置未验。零训练只用于早期否决，正式投稿需补对应任务的完整学习型强基线。
- **文献否决**。投稿准备前按本页异名和最近稿再查一次，尤其是 [AIED 2026 原议程](https://www.aied-conference.org/2026/program/main-track)、[SIGCSE Virtual 匹配研究](https://sigcsevirtual2026.acm.org/details/sigcse-virtual-2026-papers/24/Do-LLM-Student-Models-Track-the-Student-or-the-Situation-A-Matched-Peer-Study-in-Nov) 和 [ASSISTments 等信息量复核，arXiv 2611.32489](https://arxiv.org/abs/2611.32489)。如已有同标签、同观测时点、同最强控制下的相同结论，撤下相应创新主张。

### 复算入口

1. A 在独立临时目录执行 `git clone --bare --depth 1 https://huggingface.co/datasets/handshake-ai-research/studentbench sb.git`。若上游 HEAD 已变，取回 `304c8d63c726e72b60510bba3a44454fc0726721` 对象。用 Python 3.9+ 分别运行本目录的 `sb_probe.py`、`sb_pairs.py`、`sb_slots.py`，唯一参数为该 bare 仓库路径。只保存聚合和匿名记录索引，不分发原对话。
2. B 按[编程附录](code_notes.md)的四文件下载命令，在 CSV 所在目录以 Python 3.9.6 运行本目录的 `pymeta_probe.py` 与 `pymeta_ast.py`。入口校验四个 SHA-256。解释器的报错定位变化会影响候选顺序，不能直接跨版本比命中。
3. C 按[日志附录](logs_notes.md)取得 2018–19 版三个 CSV。在同一临时工作目录使用 DuckDB 1.4.5 先运行 `junyi_probe.py` 生成 J.db，再运行 `junyi_queue.py`、`junyi_bound.py`。后者会调用前者。J.db 含散列标识，勿分发。其他数学数据的版本和哈希由 [math_check.py](math_check.py) 与 [math_counts.txt](math_counts.txt) 对应。
4. [题录索引](VENUE_INDEX.tsv) 可按会议过滤。附录较早提出的试法若与主文有差异，以这里追加的实算和停机决定为准。

**二轮最有价值的反驳**。A 请优先攻击“即使预测更准，是否只因题单本身已替学生编码难度”，用同分换史和去历史给出相反预测。B 请优先证明“一次最小修复加执行就够”，在这一项核完前不投入训练。C 的结论已是停机。若 A 与 B 都被杀，保留可复算的负结果，再换问题。
