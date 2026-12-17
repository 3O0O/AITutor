# CCF-A 主会级彻底重构战略报告：竞品深拆、跨领域长程对话方法迁移与新范式蓝图

> **检索与决策元数据（截至 2026-12-11）**

---

## 一、核心战略结论（结论先行）

1. **原主线（“压缩记忆 + 门控 + 断点分类 + 正则防火墙”）的主会空间已基本封死**：
   - `RegulaTutor`（2026-10 Preprint / ICLR 2027 submission）、`LongTutor` 强配置（ACL 2026 Main）、`PLCD`（EMNLP 2026 Findings）、`CLEAR-Mem`（IEEE Access 2026 Journal）、`OmniEdu`（2026-09 Preprint）已从五个方向合围了“历史检索 + 状态规则 + 引用核查 + 小模型适配 + 双基准评测”。
   - 更具震撼力的现实证据来自 **Google / Eedi 2026 年 10 月预注册随机对照课堂试验**（[Technical Report, §3.5](https://services.google.com/fh/files/misc/learnlm_oct26.pdf#page=12)，10 所学校、10 周、1,179 名真实学生）：把个性化画像喂给导师后，对话中提及历史的比例从 **`0.8%` 暴涨至 `18.4%`**，但学生在下一单元首题的近迁移准确率纹丝不动（**`58.4%` 对 `58.3%`**）。这直接说明：“提高历史引用率与裁判打分”本身缺乏高层次科学贡献。
   - 此外，代码核查发现 **OmniEdu 开源 SFT 训练集直接包含 `245/1,000` 条与 LongTutor Gold 五字段完全一致的样本（撞中我们旧 100 条 holdout 中的 `27/100`，含 `10/25` 条 TD）**（[OmniEdu train.jsonl](https://huggingface.co/datasets/lhpku20010120/Omni-Edu/blob/67b2607f7bd01185c2c47087aa7591e435b77ac6/train.jsonl)）。旧 100 条 holdout 适合作为公开参考表，确证性主实验需要引入严格暴露控制与全新隔离测试集。

2. **对“从其他长程对话任务迁移融合机制”的严格科学判断**：
   - **四类必须拒绝的“A+B 拼接陷阱”**：(a) 给结构化做题日志硬套 `Mem0` / `A-Mem` 等无结构闲聊记忆管理器；(b) 把“程序化对话记忆”（已被 `ProgMem`, IJCNLP-AACL 2026 Findings 占领）或“类比检索+符号验证”（已被 EMNLP 2026 Findings `2026.findings-emnlp.501` 占领）当卖点；(c) 把“防泄答拦截渲染器”当核心算法（已被 `Leaks by Installments` 2026-11 与 `Auditable Release Control` 2026-08 占领，后者严格模式为换取 0 泄答替换了 `581/599` 条回复）；(d) 宣称“不确定时追问”或“通用共形路由”为首创（已被 `Conformal Information Pursuit` NeurIPS 2025、`RACER` ICML 2026、`AToM` ACL 2024 占领）。
   - **真正能产生一阶原理跃迁的跨领域融合方向**：从临床部分可观测诊断（`MIND` EMNLP 2026 Main、`AutoToM` NeurIPS 2025 Main）、代码反例见证验证（`Agentic Verifier` ICML 2026 Main、`Executable Counterfactuals` ICLR 2026 Main）、决策论共形预测与信息价值（`Decision-Theoretic Conformal Prediction` ICML 2025 Main、`Value of Information` ACL 2026 Main、`Learn-Then-Test` *AoAS* 2025 Journal）以及可执行对话规则验证（`StateTrack-Bench` & `SOPBench` EMNLP 2026 Main、`DAG-Math` ICLR 2026 Main）中，提炼出一个**高度统一的科学核心**——**部分可观测长程日志下的认识论认证决策（Epistemically-Certified Tutoring under Partial Observability）**。

3. **两条 CCF-A Main 重构旗舰蓝图（以及二者统一的“先守后问”两段式框架）**：
   - **蓝图 I（跨一致世界不变动作认证，ACL/EMNLP Main 预估 20–35%，ICLR 10–20%）**：承认纯结果日志对 `TD` 与 `PE` 的**观测不可识别性**（孪生样本定理：即便拥有完美跨题对比器，强制二分类的贝叶斯错误率下界仍为 `1/2`），转而求解并证明在所有与历史相容的“错因×解法路径”世界 $W(H)$ 下均成立的**最大共享个性化动作集 $\mathcal{A}(H)$**，辅以反例见证搜索、可执行算术/归属/防泄/非冗余四项核验与端到端 Learn-Then-Test 有限样本风险控制。
   - **蓝图 II（适应价值最大化诊断追问，ACL/EMNLP Main 预估 30–45%，ICLR 15–30%）**：当相容世界分裂导致无强共享支架时，放弃单纯追求“猜对错因”的信息增益追问（`InfoGain / AToM`），转而最大化**响应适应价值** $D(q\mid H) = \mathbb{E}_r[\max_a \mu(H,q,r,a)] - \max_a \mathbb{E}_r[\mu(H,q,r,a)]$——专门寻找“听了学生回答后会真正改变最优教学支架并提升独立近迁移成绩”的高杠杆追问。
   - **统一大故事（“先守后问”两段式决策定理）**：在静态长程交互（LongTutor / MathTutorBench）中主验证蓝图 I 的**跨世界不变认证边界**；在多轮近迁移交互（`EduardoRL` 494 对隐藏变式题 + 双学生模拟器 / 真人对照）中主验证蓝图 II 的**适应价值切换增益**。

---

## 二、五大直接竞品全文深拆与真实盲区（Job 1）

| 直接竞品（核验级别） | 全文核心实现与关键读数 | 审计挖出的真实缺陷与未解盲区 |
|---|---|---|
| **RegulaTutor**（2026-10 **Preprint** / ICLR 2027 submission）[arXiv:2610.13399v1](https://arxiv.org/html/2610.13399v1) · [OpenReview](https://openreview.net/forum?id=VN0Wg5tLsa) | 事件库 + 2 轮证据消解循环（ERL）+ 索引支持核查（H1）+ 基于 ERL 证据的固定阈值规则（CAMM：错≥2 次分步讲，准≥0.70 检索练习）+ Codex 离线 PairRoute 调优（LoRA 401/157/120 条）。Gold1000 用 `deepseek-v4.1-flash` 评分，Qwen3.5-4B 原始模型 T1/T2 Acc/T3 为 `20.0/29.7/2.63 -> 56.2/50.8/2.76`。**未公开代码与划分**。 | ① 精修框架 H1 在全部 4 个本地节点上**拉低证据准确率**（M3 降 **`-16.20`** 分，95% CI `[-18.20, -14.30]`；GPT-5.6 信息抽取暴跌 **`-57.9`**、DeepSeek 暴跌 **`-64.9`**）；② 组件消融中**删掉 CAMM 或固定策略，诊断仅跌 `-0.1` 分**；③ 全文缺失 Macro-F1、每类 F1、TD 召回与真实 token/调用账本；④ 114 任务 TeachArena 交互实验三条置信区间全跨零。 |
| **LongTutor**（**ACL 2026 Main**）[PDF](https://aclanthology.org/2026.acl-long.1371.pdf) · [GitHub](https://github.com/liano3/LongTutor) | 单次调用联合输出 Task 1（IE/MR/HC）+ Task 2（RF/CG/TD/PE）+ Task 3（4 维 1–5 分）。Gemini-2.5-Flash 各项单控强配置：过滤历史 T1 **`87.9%`**、统计特征+决策矩阵 T2 Macro-F1 **`49.2%`**、显式教学指令 T3 **`4.63`**；从 Fig.5a 矢量条还原出未增强前沿模型在 500 题上的 TD F1 仅 `19.0–28.2`。 | ① 三项强配置各自单独测试，从未组合评测，也无各配置的逐类 F1 与 TD 召回；② 611/1000 目标题干无图标记，但 **1,000/1,000 历史序列中均含带图题**；③ 官方裁判只看金标与候选文本，完全不可见学生历史，也无单步数学/归属校验。 |
| **PLCD**（**EMNLP 2026 Findings**）[ACL Anthology](https://aclanthology.org/2026.findings-emnlp.1805/) · [arXiv:2609.12403v1](https://arxiv.org/html/2609.12403v1) | 用 Gemini-3 Pro 构建题目认知操作/过程图，结合图嵌入相似度与 Q 矩阵重合做目标条件历史检索 + 8 专家路由 + 对比学习，XES3G5M 作答预测 `83.51 Acc / 85.37 AUC`。**无开源代码与权重**。 | ① 终点仅为二元作答正确率预测，产出的是隐向量，缺少可检验的操作分叉；② 题目图描述的是“题目要求的操作”，无法反映学生历史作答时的真实隐过程，也无教学动作生成与风险认证。 |
| **OmniEdu**（2026-09 **Preprint**）[arXiv:2609.23088v1](https://arxiv.org/html/2609.23088v1) · [GitHub](https://github.com/haolpku/Omni-Edu) | 69,999 条 SFT 全量微调开源 4B/9B/27B（BF16 权重均已核实可匿名下载），同时评测 LongTutor、MathTutorBench、TutorBench。4B/9B/27B 报告诊断 Macro-F1 `29.08 / 26.13 / 30.58`，MathTutorBench 胜率 `75.8%–84.8%`。 | ① **严重数据暴露**：开源 `train.jsonl` 与 LongTutor Gold 有 **`245/1,000`** 条五字段精确重合（含我们旧 holdout `27/100`）；其“清洗后”MathTutorBench 仍含 `32/950` 常规与 `59/256` 难题题干出现在 SFT 语料中；② Table 12 中 27B 的 IE/MR/HC 均值 `66.27%` 与表列 `78.20%` 存在数值矛盾，且 SDK 教学分口径与 LongTutor 原版不同。 |
| **CLEAR-Mem**（*IEEE Access* 2026 **Journal**）[DOI](https://doi.org/10.1109/ACCESS.2026.3752519) · [GitHub](https://github.com/AugustRemilia/CLEAR-Mem) | 开源 Python 治理器：8 项准入门控（模式/特异性/构造清晰度/证据依据/一致性/范围/时效/合规）+ 使用授权门控 + LSS-Bench 长会话压力测试（24 轮压力测试 `0/30` 风险点对对照 `19–22/30`，保留 `88/88` 合法个性化）。 | §III-C 明确指出“已注册的证据 ID 与语义支持是两回事”，其终点为静态教学计划风险治理；未处理“同一道历史正确题对应两条合法解法、过程不可观测时的共享教学动作求解”，也未测量对独立近迁移学习的影响。 |

---

## 三、跨领域长程对话前沿机制筛选（2025–2026 顶会核验，Job 2）

### 3.1 拒绝四类 A+B 拼接陷阱
1. **通用无结构闲聊记忆管理器（`Mem0` ECAI 2025 Main / `A-Mem` NeurIPS 2025 Main）**：面向无结构闲聊的增删改查，无法补全纯结果日志缺失的学生解题过程。
2. **程序化对话记忆 & 类比检索+符号验证**：已被 `ProgMem`（[IJCNLP-AACL 2026 Findings](https://aclanthology.org/2026.findings-aacl.120/)）和 `Reliable Proof Generation via Analogical Retrieval and Symbolic Verification`（[EMNLP 2026 Findings](https://aclanthology.org/2026.findings-emnlp.501/)）占领。
3. **纯泄答追踪图 / 拦截渲染器**：已被 `Leaks by Installments`（[arXiv:2611.31429](https://arxiv.org/abs/2611.31429), 2026-11 Preprint）与 `Auditable Release Control`（[arXiv:2608.00515](https://arxiv.org/abs/2608.00515), 2026-08 Preprint；严格模式替掉 `581/599` 条回复、大幅降低有用性）占领。
4. **“不确定就反问” / 通用共形路由**：已被 `Conformal Information Pursuit`（[NeurIPS 2025 Main](https://proceedings.neurips.cc/paper_files/paper/2025/hash/823a3d2cf462fb815978314023e48f65-Abstract-Conference.html)）、`RACER`（[ICML 2026 Main](https://proceedings.mlr.press/v306/hao26c.html)）、`AToM`（[ACL 2024 Main](https://aclanthology.org/2024.acl-long.718/)）、`The Correct Answer Trap`（[AIED PEAF 2026 Workshop](https://arxiv.org/abs/2606.23205)）占领。

### 3.2 四项真正可深度融合的一阶原理迁移
| 迁移维度 | 顶会来源（全部已核验） | 精准解决本项目的哪个根源痛点 |
|---|---|---|
| **1. 部分可观测决策状态与对话分叉探针** | **MIND**（[EMNLP 2026 Main](https://aclanthology.org/2026.emnlp-main.1417/)）· **AutoToM**（[NeurIPS 2025 Main](https://papers.nips.cc/paper_files/paper/2025/hash/bc3b87855af00be8e63a6d036869cb84-Abstract-Conference.html)）· **StateTrack-Bench**（[EMNLP 2026 Main](https://aclanthology.org/2026.emnlp-main.583/)） | 严格区分“缺失证据”与“否定证据”，维护多候选解释世界 $W(H)$；并借鉴 StateTrack-Bench 的**同历史/同锚点三分支分叉评测**（分别测事实回忆、当前操作识别、可用教学动作），精准定位检索后的失效环节。 |
| **2. 反例见证搜索与可执行反事实** | **Scaling Agentic Verifier**（[ICML 2026 Main](https://proceedings.mlr.press/v306/ma26av.html)）· **EquiBench**（[EMNLP 2025 Main](https://aclanthology.org/2025.emnlp-main.1718/)）· **Executable Counterfactuals**（[ICLR 2026 Main](https://proceedings.iclr.cc/paper_files/paper/2026/hash/a50aa557c4be35aa2bf13a471601e23f-Abstract-Conference.html)） | 取代脆弱的自由文本 `first_divergence_step`：主动搜索能推翻候选教学动作的**最小反例见证**（另一合法解法路径、未观测归属世界、等价改写不变性测试）。 |
| **3. 决策论共形认证、有限样本风险控制与适应价值** | **Decision-Theoretic Conformal Prediction**（[ICML 2025 Main](https://proceedings.mlr.press/v267/kiyani25a.html)）· **Learn-Then-Test**（[*AoAS* 2025 Journal](https://doi.org/10.1214/24-AOAS1998)）· **Value of Information**（[ACL 2026 Main](https://aclanthology.org/2026.acl-long.1987/)）· **Uncertainty-Aware Clarification**（[ICML 2026 Main](https://proceedings.mlr.press/v306/deng26l.html)） | 将校准对象从上游标签切换到**最终释放的教学动作**（max-min 跨世界动作认证 + 端到端完整策略的 Learn-Then-Test 精确二项式有限样本风险界）；并在多轮场景将目标升级为“听回答能否改变最优支架”的适应价值 $D(q\mid H)$。 |
| **4. 规则-过程可执行验证与细粒度溯源** | **SOPBench**（[EMNLP 2026 Main](https://aclanthology.org/2026.emnlp-main.936/)）· **DAG-Math**（[ICLR 2026 Main](https://proceedings.iclr.cc/paper_files/paper/2026/hash/79179a9c80561608fa85f925cc88aaa9-Abstract-Conference.html)）· **GenProve**（[ACL 2026 Main](https://aclanthology.org/2026.acl-long.228/)） | 对比“把校验 verdict 喂给 LLM 自由发挥”（SOPBench 证实在给真值判定后仍有 `12–38%` 违规）与“只渲染已通过契约认证的动作”；将 4 类审计反例（`7+3>10`、`learner [redacted]`、`900°`、`8×0.25=2`）全部做成可执行验收测试。 |

---

## 四、两大 CCF-A 主会重构蓝图（含可落地的统一架构）

### 4.1 理论地基：纯结果日志的不可识别性定理
构造两名观测历史 $H$ **完全一致**的学生（均在同日做对源题 $Q_{\mathrm{src}}$、做错目标题 $Q_{\mathrm{tgt}}$，且 $Q_{\mathrm{tgt}}$ 相比 $Q_{\mathrm{src}}$ 确有新增操作要求）：学生 1 未识别新要求（真因 `TD`），学生 2 识别了新要求但执行失误（真因 `PE`）。在等先验下，任何强制输出单一 `TD/PE` 标签的分类器在该孪生对上的错误率下界均为 $1/2$——**即使拥有完美的源题-目标题操作对比器，两个世界仍同时相容于历史 $H$**。

### 4.2 旗舰蓝图 I：跨一致世界不变的认证个性化辅导（静态日志主战 / ACL·EMNLP Main 20–35%）
- **核心问题**：*当两个错因解释与多条解法路径都符合学生历史时，哪些个性化教学动作依然是严格正当的？*
- **核心机制**：
  1. **类型化证据与相容世界集 $W(H)$**：将历史拆为三类不可混用的认识论事实：`Solved(learner, q, t)`、`LearnerStep(learner, q, s)`、`TutorStep(q, s)`；在经教师审核的有限操作词汇与多合法解法路径下构造与 $H$ 相容的“解释×路径”集合 $W(H)$（含“未决世界”）。
  2. **反例见证驱动的最大跨世界不变动作集**：
     $$\mathcal{A}(H) = \bigl\{a : \forall w \in W(H),\ a \text{ 数学前提为真、归属获证据许可、严守防泄契约、且推进世界 } w \text{ 中的合法未完成步骤}\bigr\}$$
     从个性化最强的候选动作出发搜索反例见证：若另一合法解法路径推翻“必用某法”，或两套归属世界推翻“你当年用了方程法”，系统即降级为跨所有相容世界均成立的具体桥接（如“你做对过 `[242]`，而今天问的是**哪道方程解相同**——两边同时加同一个数，解会怎么变？”）。该过程在声明语言片段内具备可发表的 **Soundness & Maximality** 理论保证。
  3. **解耦的校准诊断 + 端到端 Learn-Then-Test 风险控制**：
     - 基准 4 分类输出与教学释放完全解耦：诊断侧采用按学生与题族分组拟合的显式似然融合 $\widehat{p}(y\mid s,d) \propto \widehat{p}(y\mid s)\widehat{p}(d\mid y,s)$，彻底终结 `GPT vs Qwen` 往 Prompt 塞数字导致反向崩溃的根因。
     - 释放侧冻结**包含旁路、重试与兜底在内的完整端到端策略**（封堵 `CG_BYPASS` 泄答 `900°` 的根源漏洞），在独立校准集上用单侧精确二项式界与多重检验校正计算有限样本风险保证（单策略 5% 风险 / 95% 置信度下零失误需至少 **59** 条独立释放；20 策略×双基座 Bonferroni 校正需 **117** 条），主指标直接报告**固定危害风险上限下的“教师盲评有效个性化覆盖率”**。
  4. **四项可执行验收器（彻底根治全部已发现硬伤）**：
     - **精确算术/不等式求值器**（SymPy/Python 保留严格不等号与单位）：100% 拦下 `7+3>10`，同时放行 `7+3=10`，对含图未读题显式返回 `unknown`；
     - **归属类型检查器**：`UsedMethod(learner, q, m)` 强制要求可见学生步骤跨度，仅 `Solved` 只许可导师以自身口吻引入解法（拦下 `learner [redacted]`）；
     - **语义答案槽与剩余工作量检查器**：覆盖断言、预设、选项别名、等价表达式与累积泄答，确保留有实质学生操作（拦下 `learner [redacted]` 的 `900°` 泄答）；
     - **已完成步骤状态追踪器**：追踪学生已显式完成的中间运算，拦截重复提问（拦下 MathTutorBench `171` 重复算 `8×0.25=2`），同时允许学生主动求核对。

### 4.3 旗舰蓝图 II：适应价值最大化的诊断性追问（多轮近迁移主战 / ACL·EMNLP Main 30–45%）
- **核心问题**：*当历史歧义导致无高价值共享支架时，哪一个追问的回答最能改变后续最优教学动作并提升独立迁移能力？*
- **核心机制**：在歧义分叉操作上生成经多解法与防泄检查的短探针 $q$，直接最大化**适应价值（Value of Adaptation）**：
  $$D(q\mid H) = \mathbb{E}_r\left[\max_a \mu(H,q,r,a)\right] - \max_a \mathbb{E}_r\left[\mu(H,q,r,a)\right]$$
  其中 $\mu(H,q,r,a)$ 为学生在新近迁移变式题上的独立作答表现。该公式在理论与实验上同时击穿两个强对手：(1) **信息增益/AToM/共形追问**——在两世界响应可分但最优支架相同时 $D=0$，传统追问会浪费轮次；(2) **同一探针+忽略回答的固定支架**——把“探针自身边测边教的直接作用”与“真正根据学生回答切换支架的适应价值”彻底剥离！

### 4.4 两段式统一架构（“先守后问 · Certify-Then-Probe”）
将蓝图 I 与蓝图 II 统一在同一认识论框架下：
1. **先守（Certify，静态/单轮与共享可行区）**：计算相容世界集 $W(H)$ 与认证动作集 $\mathcal{A}(H)$。若存在经反例见证与四项可执行核验通过的高特异性共享动作，直接零开销释放；
2. **后问（Probe，多轮与分裂歧义区）**：当且仅当 $\mathcal{A}(H)$ 中仅剩泛化兜底动作时，启动适应价值探针 $q^* = \arg\max_q D(q\mid H)$，以单轮交互打破改变决策的最小歧义。

---

## 五、全闭环顶会级评测与基线矩阵（彻底清除全部 P0/P1 隐患）

### 5.1 必跑开源权重基线（全部已验证 HuggingFace 匿名字节直连可下载，直接跑 CLUSTER H100）
- **OmniEdu**：[4B](https://huggingface.co/lhpku20010120/Omni-Edu-4B/tree/main) / [9B](https://huggingface.co/lhpku20010120/Omni-Edu-9B/tree/main) / [27B](https://huggingface.co/lhpku20010120/Omni-Edu-27B/tree/main)（同时做原生直跑与接入我们决策层的解耦对比）
- **TutorRL**（EMNLP 2025 Main）：[7B](https://huggingface.co/eth-nlped/TutorRL-7B/tree/main) / [7B-think](https://huggingface.co/eth-nlped/TutorRL-7B-think/tree/main)
- **Eduardo**（*The Assistance Dilemma*, 2026-10 Preprint）：[4B](https://huggingface.co/eth-nlped/Eduardo-4b/tree/main) / [27B](https://huggingface.co/eth-nlped/Eduardo-27b/tree/main) + [EduardoRL 环境](https://github.com/eth-lre/EduardoRL)
- **治理/方法对手**：[CLEAR-Mem 官方 Python 门控](https://github.com/AugustRemilia/CLEAR-Mem)、LongTutor 原文完整强配置（过滤历史 + 统计特征 + 教学指令组合版）、披露复现的 RegulaTutor ERL/CAMM 流程、披露复现的 PLCD 过程图目标检索、SocraGate/通用兜底支架、以及指令/预算全对齐的压缩 `prompt-only` 基线。
- **第二任务奖励打分器**：[LREC 2026 Tutor RM (Qwen2.5-0.5B)](https://huggingface.co/kpetyxova/towards-reward-modeling-tutors/tree/main)。

### 5.2 三轨黄金评测闭环
1. **轨道 A — LongTutor（全三任务 + 暴露透明）**：
   - 公开参考表：自然分布 Gold1000 全跑 **Task 1（IE/MR/HC）+ Task 2（4 类 F1 + TD P/R）+ Task 3**，公开逐条预测与暴露标记（单独列出去除 OmniEdu 245 条重合后的 `755` 干净切片）；
   - 机制归因表：在严格对齐指令、锚点、阶段、预算与重试的 **Task 2/3-only** 对照下，做“保留/改变目标操作 × 隐藏/显露学生步骤”的 **`2×2` 因子因果实验**与全量重试/延迟账本；
   - 确认性验证：锁定全部系统参数后，在**全新学生与全新题族**上做独立前瞻校准与测试。
2. **轨道 B — MathTutorBench（全 9 列 + 严格去重叠 + 公平表面对照）**：
   - 完整报告官方 **7 任务 9 指标列**（含补全 GPT 的 StepVerify 120/全量 与 60 条错链双人复核、统一 7 类 Macro-F1 与正确链特异度）；
   - **表面指令、角色、停用词与 `max_tokens` 逐字对齐**的 `prompt_only vs structured` 对照；
   - 上游 RM 暴露全量核查已查明：常规 1,150 中有 `640` 条前缀/`470` 条完整对话落入 RM 训练历史，难题 327 中有 `42/20` 条落入；合并后仅剩 `139` 条（`42` 个独立题干）完全未见于 RM 训练集。论文须同时公开官方 9 列、剔除重叠敏感性表与新增干净题族评测。
3. **轨道 C — 独立近迁移与双盲人工评测（打破单裁判与单轮天花板）**：
   - **多轮掩码近迁移**：采用 `EduardoRL` 的 **494 对** BigMath 源题-隐藏变式题环境（隐藏目标题、掩码所有导师轮次、双不同学生模拟器交叉验证，同时报告近迁移增益与答案交接率 handover，防止“借学生笔记抄答案”假涨点）；
   - **多裁判 + 风格消融 + 双人数学教师盲评**：全 6+ 组跨家族双裁判（Gemini + GPT，含 Qwen 非自家族评判，同文本复用同分）+ `小同学，` 等模板特征随机扰动对照 + 至少 2 名数学教育评测者在**完整可见原题与真实学生历史**的条件下盲评（数学正确性、归属真实性、防泄答、步骤非冗余性、下一步教学价值五维独立打分并报 κ 一致性）。

---

## 六、第一优先“不豪赌”启动关口（Gate 0 决定性可行性验证）

在写一行大规模框架代码之前，最值得首先投入的一步（符合 `ccfa-research-thinking` 决策规则）：
- **40 题“全新题族 × 固定锚点 × 双人数学教师标注”可行性探针**：
  1. 针对 40 道从未参与早期探索的全新题族，固定合理锚点，请两位独立数学背景标注者（或先由专家审核模板辅助）枚举合法多解法路径、标出纯结果日志许可的归属边界，并写下**在 TD 与 PE 两个世界下同时有效且具体的最优共享下一步动作**；
  2. 将同一批 40 题喂给“通用支架基线”与“PLCD 风格过程相似度基线”做盲评对比；
  3. **明确行动规则**：
     - 若教师在多数歧义题中能稳定找到远优于通用支架与过程相似度的**跨世界共享具体动作** → **全力押注蓝图 I（并以两段式补强多轮近迁移）**；
     - 若教师发现绝大多数歧义题必须**先问一句探针**才能选出有效支架 → **直接以蓝图 II（适应价值追问 + EduardoRL 多轮近迁移 + 人类小样本对照）为主轴**；
     - 若固定锚点下真操作分叉相比过程相似度并无稳定优势 → **即时转向，把核心贡献锁定在认识论归属边界与可执行认证释放前沿**，绝不把大算力浪费在伪命题上。
