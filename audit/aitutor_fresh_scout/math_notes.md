# 数学诊断与对话数据复核 · 2026-12-17

运行 `python3 audit/aitutor_fresh_scout/math_check.py` 可复算。标准库和 curl，固定上游版本，[运行记录含原始文件 SHA-256](math_counts.txt)。仅有描述统计和一个无需训练的频数对照。没有调用模型，也没有复现论文实验。

## 先杀最容易被想象放大的空间

**不建议在 MIME 上立“同一个错误选项辨别不同明确误解”的跨题主线。** [作者源文件](https://github.com/scrosseye/mime_dataset/tree/5679ec0253bd9725de54774851274ef2192a70ad) 比赛事页更适合核查，它公开了 `Source`。原始收集 38,095，Coedit-XL 衍生 14,368，留出 700 条后公开共 51,763。实读取 `Source=real` 得 37,395，只有 15 道不同题。[论文](https://aclanthology.org/2026.aimecon-main.33/)的 52,000+ 不可当真人样本数。[MAP 规则](https://www.kaggle.com/competitions/map-charting-student-math-misunderstandings/rules) 为 CC BY-NC 4.0。作者 README 的文字与括号缩写不完全一致，这里按非商业研究使用。

1. 真人错选 `Category` 以 `False_` 开头共 12,129。明确误解 7,359，Neither 4,584，Correct 186。此处后两种是**解释**的编码，无从推出隐性心理状态。
2. 固定 `QuestionId × MC_Answer`，在每格用本格最多的 `FinalCode`，所有错选命中 8,291/12,129（68.36%）。若先知道确属明确误解，命中 6,906/7,359（93.84%）。这两项是样本内可分性描述。45 格中，第二大明确误解至少 20 条的只有 4 格。例外很真实，题 31774 选 3 时，Mult 223，SwapDividend 95，FlipChange 28。无法据此把大部分题当成三类机制竞争。
3. 用公开 train 的同格众数，公开 test 的所有错选命中 1,014/1,484，明确误解条件下命中 797/845。即使后者全修复也仅贡献 48/1,484 = **3.23 个百分点**。仅指“是否有明确误解”已经给定、其他样本保持不动、同题总体 micro-accuracy 的残余。余下空间主要来自区分解释证据是否足够。它不能上推为整个数学教学的上限。此 test 已查阅，只能作为探索集。
4. 最近的直接竞品 [Probe Before You Preach: Conformal Ambiguity Sets and Neuro-Symbolic Counterfactual Probing for Diagnosing Algebraic Misconceptions in Middle School Mathematics，arXiv:2611.14557](https://arxiv.org/abs/2611.14557) 已有同错多因、保形集和符号信息增益选探针。作者明确声明其他项目性能表需重算，未声称课堂或诊断性能。仅在生成规则里构造分离样本不能支撑新颖性。须另有真实、足量、跨题分歧和后续作答，才值得重启。

## 数据底座

| 资源及下载 | 可复核口径 | 限制 |
|---|---|---|
| [Eedi 2024](https://www.kaggle.com/competitions/eedi-mining-misconceptions-in-mathematics/data) · [官方数据汇总](https://www.eedi.com/data-and-competitions) | 约 1.8k 训练题，见[官方复盘](https://www.eedischool.com/us/blog/from-wrong-answers-to-real-insights-how-we-used-a-kaggle-challenge-to-map-student-misconceptions) | Kaggle 数据页 CC BY-NC 4.0，需按规则下载。干扰项与专家误解标签，无学生轨迹 |
| [Eedi Misconceptions Graph v1](https://huggingface.co/datasets/Eedi/Eedi-Misconceptions-Graph) | 8,117 误解，2,258 构念，19,294 条边 | CC BY 4.0。权重是误解标签分布，题面、干扰项、学生响应均未附 |
| [MalruleLib 数据及代码](https://github.com/sonkar-lab/malrulelib) · [许可](https://github.com/sonkar-lab/malrulelib/blob/main/LICENSE) | 实读规则 101，原始行 4,991，题面字符串 4,668，跨模板对 7,700，同模板 5,006。论文 498 模板，仓库按规则与 template_id 数得 501 组合，保留两口径 | 自定义非商用、署名、相同授权。明禁训练或评估商业或闭源 LLM。属程序规则；每条 answers_differ 都标 True，[生成器](https://github.com/sonkar-lab/malrulelib/blob/main/datagen.py)过滤同值，不能直接估算随机题命中率。另有精度风险，百分数题 115 的 30% 被存成 34，应为 34.5（见 raw_data.csv，problem_hash=23847a25） |
| [QATD-2k](https://huggingface.co/datasets/Eedi/Question-Anchored-Tutoring-Dialogues-2k) · [PIIvot，EMNLP 2025](https://aclanthology.org/2025.emnlp-main.1397/) | 1,073 学生、25 导师，实读 1,576/395 会话，55,322/13,395 消息 | CC BY-NC 4.0。真实对话与题目元数据，话语行为为模型预测，未附后测，不宜推断跨会话同人 |
| [Trace the Ace](https://platform.k12-ai-infrastructure.org/competitions/3/tutoring-outcomes/) | 匿名真实对话，有同主题下一题正误 | [赛事条款 Data use and code sharing](https://platform.k12-ai-infrastructure.org/competitions/3/tutoring-outcomes/page/8/)默认限赛事目的与时段，不能直接挪作公开底座 |
| [Bridge](https://huggingface.co/datasets/rose-e-wang/bridge) · [平台说明](https://platform.k12-ai-infrastructure.org/datasets/7/bridge/) | 419/71/210，共 700。真实师生对话错处截段、教师标注和参考回复 | CC BY-NC 4.0，无学生看到改写回复后的实测 |
| [MathDial](https://github.com/eth-nlped/mathdial) · [原文](https://aclanthology.org/2023.findings-emnlp.372/) | 2,262/599，共 2,861。真人教师与模型学生 | 2026.11 作者已对齐为 CC BY 4.0，无真人学生结果 |
| [MRBench](https://github.com/kaushal0494/UnifyingAITutorEvaluation) · [NAACL 2025](https://aclanthology.org/2025.naacl-long.57/) | V1 192 行中 53 Bridge、139 MathDial，回复实数 1,589，摘要写 1,596。V2 200 行中 55/145，1,655 条回复。按 conversation_id 两版重叠 188 | 仓库 CC BY-SA 4.0，保留 Bridge 非商用限制。不能将[K12 的 392](https://platform.k12-ai-infrastructure.org/datasets/3/mrbench/version/3/about/) 当成 392 条独立真人会话 |
| [BEA 2025](https://sig-edu.org/sharedtask/2025) · [作者数据](https://github.com/kaushal0494/UnifyingAITutorEvaluation/tree/main/BEA_Shared_Task_2025_Datasets) | 说明写开发 300、测试 200，实读开发 300/2,476 回复，测试 191/1,547 回复 | 同库授权，混合来源。[BEA 2026](https://sig-edu.org/bea/2026/papers/) 两项共享任务分别为英语词汇难度与德语短答评分 |

## 会改变选题的直接竞品

- [MalruleLib: Large-Scale Executable Misconception Reasoning with Step Traces for Modeling Student Thinking in Mathematics，ACL 2026](https://aclanthology.org/2026.acl-long.690/) 已做错误轨迹跨模板预报。摘要报告九模型直接解题 66%，跨模板预测 40%，两任务差值不代表方法增益。
- [The Error Is the Signal: Misconception Discovery via Step-Error Annotation Clustering，AACL 2026](https://aclanthology.org/2026.aacl-long.221/) 已把错误步骤抽取后聚类，摘要报告平均聚类准确率增 0.22。
- [Misconception Diagnosis From Student-Tutor Dialogue: Generate, Retrieve, Rerank，L@S 2026](https://arxiv.org/abs/2602.02414) 在真实对话上做生成、召回、重排。[Tailoring Diagnostic Modeling to Individual Learners: Personalized Distractor Generation via MCTS-Guided Reasoning Reconstruction，ACL 2026](https://aclanthology.org/2026.acl-long.983/)已从个人错误史推理生成个性干扰项。[Can LLMs Model Incorrect Student Reasoning? A Case Study on Distractor Generation for Multiple-Choice Questions，EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.2382/)分析拟错推理。
- [Towards Pedagogically Aligned LLM Tutors for Math Mistake Remediation，BEA 2026](https://aclanthology.org/2026.bea-1.10/) 以 SFT 和 DPO 处理数学纠错。[Interpretable Difficulty-Aware Knowledge Tracing in Tutor-Student Dialogues，BEA 2026](https://aclanthology.org/2026.bea-1.43/)用 IRT 和 LLM 做逐轮难度与能力估计。
- [Is it "the student" or "the misconception"? Scaling feedback with large language models and examining when it helps，arXiv:2612.21169](https://arxiv.org/abs/2612.21169) 两项随机试验共 21,692 人，3,861 常见错答。摘要中前五题全错者相对仅反馈正误，下一题独立作对 42.5% 对 40.8%，第二研究未检出优于教师提示；按错误类型拆分是事后分析。把“给常见错答生成提示”立成贡献会遭遇直接竞品。
