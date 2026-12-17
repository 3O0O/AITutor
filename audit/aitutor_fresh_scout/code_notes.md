# 编程辅导证据附录

## 真实数据与近邻

|资源与入口|规模和权限|可用范围|
|---|---|---|
|[PyMETA v2](https://huggingface.co/datasets/CircleCat/pymeta/tree/db66bd04916cdbefee9ad66774b4598e5f2a3ba0) · [卡片与已知问题](https://huggingface.co/datasets/CircleCat/pymeta)|本轮实下 48,646 行，579 人，153 题号对应 75 组，CC BY-NC 4.0|真实 Moodle Python 提交，题干、模板、参考实现、逐测试执行。官方 test 的 9 个 ID 均有同题在 train。按 problem_group、用户隔离。|
|[CodeStream](https://data.mendeley.com/datasets/n77t7z9zcr/1) · [可下载 ZIP](https://data.mendeley.com/public-api/zip/n77t7z9zcr/download/1) · [DataCite 权利字段](https://api.datacite.org/dois/10.17632/n77t7z9zcr.1) · [采集设计](https://pmc.ncbi.nlm.nih.gov/articles/PMC13208106/)|CC BY 4.0。实下两个 CSV，5,482 提交，202 人，46 题。C 2,112、Java 2,086、C++ 1,284|监考下本科低年级，源码、真实顺序、测试与判决。1,043 编译错误、1,656 Wrong Answer，跨语言复核，勿假定所有轨迹跑完所有测试。|
|[ProgFeed](https://github.com/umass-ml4ed/progFeed-dataset-public/tree/e020c7c013187dba7b4130991eadc539d115526a) · [Heickal 与 Lan，PMLR 339 教育研讨会，2026](https://proceedings.mlr.press/v339/heickal26a.html)|CC BY 4.0，论文 6,693 提交、215 人、17 个 lab，实下 CSV 17,385 条函数/测试记录、215 人|含随机干预、原反馈、提交、判分器。仅 lab05/06/07/09 随机。分组和实发不可混。|
|[CodeWorkout Spring 2019](https://splice.cs.vt.edu/datasetcatalog/item/7) · [DataShop](https://pslcdatashop.web.cmu.edu/Files?datasetId=3458) · [EDM 实用切片 §4.1](https://educationaldatamining.org/edm2023/proceedings/2023.EDM-long-papers.3/)|目录 413，论文分析 410 人 × 50 题；DataShop 注册，未核到自由再分发许可|Java CS1，总通过比例。[ProgSnap2](https://cssplice.org/progsnap2/index.html) 是交换格式。|
|[CodeInsight](https://huggingface.co/datasets/CodeInsightTeam/code_insights_csv/blob/main/README.md) · [A Dataset for Modeling Iterative Problem-Solving，Findings EMNLP 2026](https://aclanthology.org/2026.findings-emnlp.2179/)|卡片正文 3,074,795 提交、3,286 人、394 题、3,888 个测试。院系审批，限定教育用途|已做 next-attempt 预测，RSSM 在四课程单元中三个领先。不能算即用。|
|[Socratic Debugging](https://huggingface.co/datasets/taisazero/socratic-debugging-benchmark) · [BEA 2023 §3](https://aclanthology.org/2023.bea-1.57.pdf)|HF 卡 MIT，原文 86 段主对话|人工编写的教程对话，不能充当真人行为。|

## 有条件保留的窄问题

编译报错后，导师常按自己设想的修复版本预告下一处问题。**仅凭当前源码和错误，能否给出一条附带具体修改条件的后续诊断，并使该诊断在学习者实际所做的小改之后仍成立？** 例如 `attemptstepid 12262→12263` 全角冒号改成半角后，调用的 get_age_status 仍未定义。相同字符改动 `251957→251966` 全过五测。不得声称前者说明所有修法都失败。

最强前作已经删除大部分新颖性。

- [Tang 等，PyMETA: Evaluating Student Code Diagnosis on and Beyond the First Execution Error，2606.30610 v4，2026-11-26](https://arxiv.org/pdf/2606.30610) §3、§5–6、表 5 已有 97 个专家反复修复并执行的条件错误集，提示也要求先最小修正再查逻辑。四个模型整集命中 43.3–48.5%，45 个无逻辑错误样本中多标签误报 46.7–57.8%。这些数字仅指精选子集。这里要检验的是**专家假想改法的诊断能否随真人实际修订保持有效**。
- [Considine，Syntax Repair as Language Intersection，2507.11873](https://arxiv.org/abs/2507.11873) 给出了固定编辑距离内所有合语法修复的枚举方法。只做多候选语法修复将撞车。[PyDex，OOPSLA 2024](https://www.cs.yale.edu/homes/piskac/papers/2024OOPSLA.pdf) 已联合修复语法与语义，必须防止直接重写。
- [Patel 等，A Dataset for Modeling Iterative Problem-Solving，Findings EMNLP 2026](https://aclanthology.org/2026.findings-emnlp.2179/) 已预测学生下一尝试表现。只猜下一次对不对也撞车。[McMining: Automated Discovery of Misconceptions in Student Code，EACL 2026 short](https://aclanthology.org/2026.eacl-short.10.pdf) 挖误解，其限制讨论单主误解。[SocraticRepair: Planning-Guided Socratic Tutoring for Program Debugging and Misconception Repair，2610.15204](https://arxiv.org/abs/2610.15204) 用合成对话训练规划与提问。
- [A Classroom Study of LLM-generated Feedback Intervention in Introductory Programming，2026](https://proceedings.mlr.press/v339/heickal26a.html) 已区分反例、自然语言、无反馈三组。[It's Complicated: Factors Influencing the Effectiveness of LLM-Generated Feedback in a Live Programming Course，2610.25244](https://arxiv.org/abs/2610.25244) 较长反馈与更差下一提交表现相关，不能推出提前告知更多错误有益。
- [Benchmarking Code Improvement with Progressive, Adaptive, and Interactive Feedback，2607.01360](https://arxiv.org/abs/2607.01360) 已测修改进步、回退和未提示用例。[DiffTestGen: Change-Directed LLM-Based Testing for Exposing Behavioral Differences，2607.16024](https://arxiv.org/abs/2607.16024) 对两个已知版本生成差异测试。这些都是换题前要防的相邻工作。

### 本轮可复核探针

[小规模预实验] 运行 [pymeta_probe.py](pymeta_probe.py)，Python 3.9.6，仅编译，在任何阶段均未执行下载代码。用卡片的 SHA 固定下载，在临时目录运行。

```sh
base=https://huggingface.co/datasets/CircleCat/pymeta/resolve/db66bd04916cdbefee9ad66774b4598e5f2a3ba0
for f in train.csv dev.csv test.csv metadata/question_groups.csv
do
  curl -fLsS "$base/$f" -o "${f##*/}"
done
python3 <REPO_ROOT>/audit/aitutor_fresh_scout/pymeta_probe.py
```

剔除题号 215/241/519/236/2923，按 attemptId 分组、attemptstepid 升序作为相邻已收录提交的代理，未核到独立时间戳，不断言没有跳步。同 attemptId 未发现跨人跨题。要求 status 2→1、错误类改变、前项显式错误、同总行数、恰一行有改、SequenceMatcher 修改段两端长度最大值之和在 1–3 内。选择依赖下一个行为，结论只覆盖**已知后来做了局部改动且能运行**的切片。部署前要按当前报错全量评估失访和大改。

- 1,724 对，392 人，71 题组，初始源码 1,595 种。753 过、586 LogicError、385 其他。623 对只有 1 测，其余 1,101 有 2–8 测。逐测 iscorrect 零值数与 R_errorcount 全部一致。题号内排除本人多数类 917/1724，只是弱参照。
- 对初始程序尝试 Unicode NFKC、报错行及邻行补标点、调整缩进和局部替换等，保留前 8 个能编译的不同候选。与真人下一源码匹配（忽略行尾空白及首尾空行）第 1 个 679，前 2 个 863，前 4 个 950，前 8 个 1,019。**固定池有 340/1,724 = 19.72 个百分点的额外真实源码覆盖空间**。等价实现或不同程序也能给一致诊断，不能声称下游指标有同等增益。
- 题号与源码完全相同且跨人的 49 组共 167 条，下一版源码不同有 27 组 117 条，后果（错误标签、逐测向量）不同只有 11 组 49 条。**仅研究完全同源代码的路径歧义应停。**

### Day-1 最先杀的方法

[未运行] 当前题面、模板、源码、编译错误和私有评测工具，隐去下一版与后果。开发和审计按人及题组分别设不交叉集合，另做双隔离交集。先在隔离环境重放真人小改程序，禁网、只读、限时、限内存。若不能重现 ≥95% 逐测向量，停。只从早先版本构造候选，禁止把真人版本注入候选池。

以真实下一版的错误类型和完整通过向量联合命中为主，同时报三类准确率、对实际全过者的错误预警率。比较语法修复首个可译+执行、固定池执行多数、Qwen3-32B 先修后查原提示及单个最小修复+执行、Mistral-Small-24B 异模复查。先用 400 对、≥30 题组、≥120 人，按人和题组各做配对重采样。每样本两次 Qwen 与一次 Mistral，各限输入 1,500、输出 256，≤180 万输入、30.72 万输出，假设持续 20 输出 token/s 约 4.3 小时解码，另计预填和沙箱，预算 1–2 天，集群零外部 API。强基线包含能用执行器的模型。

**Go 须全过** 固定池联合命中 oracle 高于最强单修复 ≥12pp；不看未来的候选排序超最强基线 ≥5pp 且两种 95% 区间下界均正；实际全过者误报不升；多测试层同方向。强单修复 ≥93% 或 oracle 优势 <8pp 或只改善源码相似度立即 Stop，其余为证据不足。若幸存，按学习者在其他题的过往小改模式给局部修法加权，再把执行结果聚合成一个带具体修法条件的诊断，测试打乱个人历史后效应是否消失。真实修改可用作离线核查，不能推出学生收到该诊断会更快学会。当前主会机会低，最可能死于编译后跑一次就够了，或定位退化成软件工程的修复排序。
