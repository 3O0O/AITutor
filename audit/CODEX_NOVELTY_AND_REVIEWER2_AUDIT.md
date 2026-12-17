# Codex `ultra` 双路严格检索与审稿审计总报告（文献新颖性 + Reviewer 2 代码/数据/口径核查）

> **审计元数据**
> - **执行引擎**：本地 OpenAI Codex App（`gpt-6.2-astra`，`reasoning_effort="ultra"`，`sandbox="read-only"`，零代码/数据修改）

---

## 一、总裁决（结论先行）

1. **直接按现状投稿 CCF-A 主会的裁决：Reject（就绪度 `3.5 / 10`）**。
   - Codex Reviewer 2 估算当前证据直接冲击主会的录用概率：**ACL Main `5%` / EMNLP Main `6%` / NeurIPS `2%`**。
   - **当前证据下最匹配的现实定位**：修正口径与图表事实错误后，瞄准 **ACL/EMNLP Findings** 或 **AIED**；若补齐最小高 ROI 公平对照与固定锚点断点消融并胜出，冲击 **ACL/EMNLP Main** 才具实质竞争力；AAAI Main 在纯算法新颖性上偏吃力。
2. **两条经受住严格代码回算检验的真实正信号**：
   - 在 LongTutor 冻结集（`N=100`，`clean98` 一致）上，`gpt-5-mini` 与 `Qwen2.5-7B-Instruct` 采用 `M2` 后，在官方 Gemini 评测下均大幅胜过官方全历史 `B0`（含小模型 `Qwen M2-soft` 胜过前沿模型 `gpt-5-mini B0`，`T-Avg +1.325`，`89W/6T/5L`）。
   - 在 MathTutorBench 上，即便剔除审计新发现的 **22 条训练子串重叠对话**，`m2_structured` 在官方 RM 上依然保持显著胜率（GPT `156/178`、Qwen `138/178`；在 `21` 道训练完全未见题干上为 GPT `21/21`、Qwen `17/21`）。
3. **当前成果被拒的五大核心短板**：
   - **外部直接撞车（`RegulaTutor` & `OmniEdu` & `PLCD`）**：2026 年 10 月已有 `RegulaTutor` 直接在**同一份 LongTutor 199 条历史**上做了证据检索+学生状态解释+引用校验+小模型（4B）评测；`OmniEdu` 已同时测了 LongTutor 与 MathTutorBench；`LongTutor` 原文已公开统计特征与教学指令强配置。
   - **归因混淆（`P0.1` + `P0.2`）**：LongTutor 缺少剔除 Task 1 且对齐指令/阶段/预算的压缩对照（`dev30` 上 `R2` 已拿回 `78.5%` 教学增益、`M1` 教学分还高于 `M2`）；MathTutorBench 仅 `m2_structured` 显式写入“问题结尾 + 禁泄答案”且解码上限高出数倍。
   - **RM 独立性宣称失实（`P0.3`）**：原冻结脚本只查整段前缀全等，漏掉了 **`24/200`** 条可见前缀与 **`22/200`** 条完整对话（含被扣留参考教师回复）原样包含在更长 RM 训练历史中的子串重叠。
   - **自动裁判/正则与真实教学质量脱节（`P0.4`）**：跨裁判下 GPT `hard vs B0` 教学均分差从 `+1.715` 缩水至 `+0.0075`（`40W/16T/44L`）；原始日志中存在多条通过校验或拿高分的硬伤反例（如 Qwen 连续 12 条写出 `7+3>10`、捏造学生列方程过程拿高分、说出 `900°` 再反问 `900°` 绕过正则）。
   - **Figure 1 存在硬性事实错误与主报告多处口径偏差**：Figure 1 把 `learner [redacted]`（`[2189]+[767]`）画成了 `M2-soft -> TD`，而实际 `GPT M2-soft` 与 `Qwen M2-soft` 均将该条判为 `PE`。

---

## 二、2025–2026 实时文献检索与新颖性威胁矩阵（Job A）

> 机制编号：`N1` 证据压缩与正锚点；`N2` 学习门控与软先验；`N3` 跨题操作断点；`N4` 私有解/公开提示与归属声明；`N5` 确定性校验与修复。

| 文献与核验级别 | 精确重叠点 | 威胁等级 | Reviewer 2 攻击点 |
|---|---|---|---|
| **RegulaTutor** — 2026-10 **Preprint**（共同作者主页列 under review）[arXiv:2610.13399v1](https://arxiv.org/html/2610.13399v1) · [作者履历](https://dylansheng.github.io/assets/files/RuiSHENG.pdf#page=3) | **N1, N2, N4, N5**：同源 LongTutor Human Gold1000 与 199 条历史；证据检索、引用/结构核查、重复消解、统计约束，含小模型 Qwen3.5-4B（在其划分下诊断准确率 `29.7% -> 50.8%`） | **高（最接近系统）** | 仅拿全历史 `B0` 当主对手远远不够；必须对标同信息预算的 RegulaTutor 风格系统 |
| **LongTutor** — **ACL 2026 Main** [PDF](https://aclanthology.org/2026.acl-long.1371.pdf) | **N1–N4**：原文公开统计特征、有序 RF/CG/TD/PE 矩阵、显式历史引用指令、Fig. 7 锯木头→爬楼梯示例，且已测过滤历史与 Top-20 RAG | **高** | 原文统计特征已把 Gemini-2.5-Flash 诊断 F1 拉升 `28.1 -> 49.2`，教学指令把教学分拉升 `3.88 -> 4.63`；M2 必须胜过原作者强配置 |
| **PLCD: Beyond ID Embeddings** — **EMNLP 2026 Findings** [ACL Anthology](https://aclanthology.org/2026.findings-emnlp.1805/) · [arXiv:2609.12403v1](https://arxiv.org/html/2609.12403v1) | **N1–N3**：同在 `XES3G5M` 上用认知操作与过程图表示题目、做目标条件化历史检索与状态校准（终点为作答预测） | **高（最接近 N3 表征）** | 过程感知相似度可能直接复现 `first_divergence_step` 的收益，需正面消融对比 |
| **OmniEdu** — 2026-09 **Preprint** [arXiv:2609.23088v1](https://arxiv.org/html/2609.23088v1) · [GitHub](https://github.com/haolpku/Omni-Edu) | **N1 与双基准评测**：开源 4B/9B/27B 教育模型，同时评测 **LongTutor + MathTutorBench + TutorBench** | **高** | 双基准联测与小模型有效本身已无先发权，开源 4B/9B 成为缺失基线 |
| **ScaffoldLM**（**ACL 2026 Main** [链接](https://aclanthology.org/2026.acl-long.325/)）& **REAT**（**EMNLP 2026 Main** [链接](https://aclanthology.org/2026.emnlp-main.605/)） | **N1, N2, N4**：维护解题计划、学习者状态与步骤进度，或从历史对话蒸馏可复用策略并按状态检索 | **高（记忆引导支架）** | “记忆+评估驱动下一步教学动作”已有主会先例；M2 的区分点在于“单名学生带时间戳的纯结果成功记录” |
| **TutorLLM**（**INTERACT 2025 Main** [链接](https://link.springer.com/chapter/10.1007/978-3-032-05005-2_8)）& **CoLearn**（**EMNLP 2026 System Demos** [链接](https://aclanthology.org/2026.emnlp-demos.6/)）& **DialogueKT**（**LAK 2025 Main** [PDF](https://people.umass.edu/~andrewlan/papers/25lak-dialoguekt.pdf)） | **N1, N2**：KT/软证据 BKT 更新数值学习者状态并驱动 LLM 辅导或出题 | **高（广义软状态）** | 数值状态驱动 LLM 辅导已有先例；M2 需把差异收敛到“选择性旁路 + 叶频先验注入残差四分类” |
| **ExRec**（**NeurIPS 2025 Main** [链接](https://proceedings.nips.cc/paper_files/paper/2025/hash/13707aad517ddd6c09ea02e0f55e1e7a-Abstract-Conference.html)）& **Pangu-ACE**（2026-04 **Preprint** [arXiv:2604.14828](https://arxiv.org/abs/2604.14828), on **EduBench ACL 2026 Main** [链接](https://aclanthology.org/2026.acl-long.987/)）& **HippoRAG-Edu**（*JKSUCIS* **Journal**, 2026-12-09 [链接](https://link.springer.com/article/10.1007/s44443-026-01576-8)） | **N1–N3**：XES3G5M 步骤级 KC 匹配；1B→7B 选择性教育路由（`19.7%` 直接放行）；上下文预算下的时间感知个性化检索 | **中** | 选择性教育推理与紧凑时间记忆均已有发表；需展示诊断纯度、弃权覆盖率与错判代价权衡 |
| **Stepwise Verification** — **EMNLP 2024 Main** [链接](https://aclanthology.org/2024.emnlp-main.478/) | **N3–N5**：在 1,002 条**可见**学生解题链上标注首个错误步骤并由验证器引导纠错 | **高** | 需严格区分“两道题任务要求的首个分叉点”与“学生真实犯错步”——纯结果日志只支持前者 |
| **MWPTutor**（**L@S 2024 Main** [DOI](https://doi.org/10.1145/3657604.3662041)）& **SocraGate**（*Applied Sciences* 2026 **Journal** [链接](https://www.mdpi.com/2076-3417/16/21/10561)）& **Strong Solvers, Leaky Tutors**（**JCDL 2026 Poster/Demo** [DOI](https://doi.org/10.1145/3805696.3846495)）& **TutorRL**（**EMNLP 2025 Main** [链接](https://aclanthology.org/2025.emnlp-main.15/)） | **N4, N5**：先生成私有解法再出公开提示；确定性答案等价检查 + 语义筛查 + 重生成回退（SocraGate 泄答率 `0.168 -> 0.032`） | **高** | “私有解→公开提示”和“生成-校验-重试”均属成熟范式，须放弃将其包装成核心算法创新 |
| **CLEAR-Mem**（*IEEE Access* 2026 **Journal** [DOI](https://doi.org/10.1109/ACCESS.2026.3752519)）& **HaluMem**（**EMNLP 2026 Main** [PDF](https://aclanthology.org/2026.emnlp-main.220.pdf)） | **N4, N5**：证据绑定学习者主张的准入/修订/教学使用；检测助手提及但用户未确认的虚假记忆 | **高** | M2 的独特切入点是可实验检验的**方法归属错误**：真实做对的题号仍可支撑虚假的“你当年用了某方法”声明 |
| **MisconceptDialogue**（**IJCNLP-AACL 2026 Main** [链接](https://aclanthology.org/2026.aacl-long.112/)）& **Rethinking LLM-Judged Helpfulness**（2026 **Preprint** [arXiv:2607.28128](https://arxiv.org/abs/2607.28128)）& **MathTutorBench**（**EMNLP 2025 Main** [PDF](https://aclanthology.org/2025.emnlp-main.11.pdf)）& **LREC 2026 Tutor RM**（**LREC 2026 Main** [链接](https://aclanthology.org/2026.lrec-1.232/)） | **N3 诊断互换 & 裁判审计**：已有误解替换检验、1,179 条固定回复重评导致排序反转、以及 MathTutorBench 自身对通用裁判缺陷的讨论 | **高** | MathTutorBench 的 Qwen2.5-1.5B RM 属于微调语言模型奖励打分器，须停用“非 LLM”表述；裁判审计亮点应聚焦 LongTutor 维度特异性分裂 |

### 必须修正的文献定性勘误
- **TutorBench**：实为 **ICLR 2026 DATA-FM Workshop（non-archival）**，[官方录用列表](https://data-fm-iclr2026.github.io/assets/data/papers.js)。
- **TASA**：实为 **AAAI 2026 Workshop**，[arXiv:2511.15163](https://arxiv.org/abs/2511.15163) · [日程](https://ai4ed.cc/workshops/aaai2026)。
- **PELICAN**：实为 **ICLR 2026 Rejected**，[OpenReview](https://openreview.net/forum?id=NIvqiJ8R4J&noteId=ZIzCrDoMzQ) · [存档决策](https://huggingface.co/datasets/latkes/ai-research-index-iclr-openreview/blob/a0edfce088df956a224135959bddd23100c78157/raw/iclr2026.jsonl)。
- **Thought-Hiding**：未检索到该确切标题的辅导论文；对应机制应引用 **Strong Solvers, Leaky Tutors（JCDL 2026 Poster/Demo）** 与 **TutorRL（EMNLP 2025 Main）**。
- **SocraticLM / Bridge / LearnLM / MathChat**：分别为 **NeurIPS 2024 Main**、**NAACL 2024 Main**、**2024 Technical Report Preprint**、**2024 Preprint**。

### 分模块原创性定级
- **`N3` 跨题操作断点（`first_divergence_step`）**：**唯一真正的原创候选（窄而尚未单变量证成）**。在仅记录对错结果的日志下，显式比较源题与目标题的操作分叉以区分 `TD/PE`，目前未见完全相同实现，但尚未通过固定锚点消融隔离其因果贡献。
- **`N1` / `N2` / `N4` 归属声明 / `N5` 结果日志引用契约 / 跨裁判审计**：**精巧的工程适配与组合（Clever adaptation / integration）**。
- **`N4` 私有/公开字段隔离 & `N5` 生成-校验-重试框架**：**已有成熟先例（Already known）**。

---

## 三、原始数据精确回算与主报告勘误（Job B）

### 3.1 LongTutor 全口径回算（`all100 / clean98`）

| 方案 | 准确率（all / clean） | Macro-F1（all / clean） | RF / CG / PE / TD F1（all） | Gemini T-Avg（all / clean） | History（all / clean） |
|---|---:|---:|---|---:|---:|
| S1 RandomForest | 68 / 67 | .607 / .608 | .960 / .844 / .625 / **0.000** | — | — |
| S1 Tree (`d=3`) | **70 / 69** | .624 / .625 | .960 / .894 / .641 / **0.000** | — | — |
| S2 Audited Rules | 56 / 55 | .516 / .514 | .750 / .781 / .532 / 0.000 | — | — |
| S2 Learned Gate | 57 / 56 | .525 / .523 | .781 / .781 / **.538**（原报告误作 `.541`） / 0.000 | — | — |
| GPT `B0` | 29 / 29 | .188 / .192 | 0 / .350 / .400 / 0 | 1.915 / 1.916 | 1.030 / 1.031 |
| GPT `M2-v1.0` | 61 / 60 | .635 / .637 | .781 / .781 / .500 / .480 | 3.630 / 3.643 | 3.360 / 3.388 |
| GPT `M2-soft` | 68 / 67 | **.656 / .659** | .889 / .844 / .625 / .267 | 3.605 / 3.605 | 3.400 / 3.408 |
| Qwen `B0` | 23 / 23 | .144 / .147 | 0 / .222 / .354 / 0 | 1.860 / 1.860 | 1.060 / 1.061 |
| Qwen `M2-v1.0` | 58 / 57 | .545 / .545 | .781 / .781 / .544 / .077 | 3.295 / 3.319 | 3.160 / 3.184 |
| Qwen `M2-soft` | 63 / 62 | .630 / .632 | .818 / .741 / .552 / .409 | 3.240 / 3.255 | 3.040 / 3.061 |

- **配对显著性关键边界**：
  - `GPT soft vs hard`：准确率 `16W/9L`（McNemar `p=0.2295`），QID 聚类 Bootstrap 95% CI **`[-3.0, +16.0] pp`**；`T-Avg -0.025`（`39W/15T/46L, p=0.5154`）。
  - `Qwen soft vs hard`：准确率 `14W/9L`（McNemar `p=0.4049`），QID 聚类 Bootstrap 95% CI **`[-5.3, +19.7] pp`**；`T-Avg -0.055`（`38W/21T/41L, p=0.8221`）。
  - `GPT soft vs S1-Tree (d=3)`：准确率 `6W/8L`（`p=0.791`），`M2-soft` 领先在四类均衡（`TD F1 0.267 vs 0`）与教学产出。
  - 门控 `32/32` 旁路精度的 95% Wilson 置信区间为 **`89.3%–100%`**（RF `16/16` 与 CG `16/16` 各自下界为 `80.6%`）。

### 3.2 Token 与调用全量账本（含全部重试与推理 Token）

| GPT 组别 | 逻辑调用 | 实际尝试 | Prompt Token | Completion Token（含 Reasoning） | 总 Tutor Token | 对 B0 输入比 / 总量比 |
|---|---:|---:|---:|---:|---:|---|
| `B0`（含 300 条 Task 1） | 100 | 100 | 2,340,514 | 111,152（含 64,832 推理） | **2,451,666** | 1.00× / 1.00× |
| `M2-v1.0`（跳过 Task 1） | 168 | 182 | **231,759** | 165,693（含 114,944 推理） | **397,452** | **10.10× / 6.17×** |
| `M2-soft`（跳过 Task 1） | 168 | 175 | **237,959** | 145,195（含 100,352 推理） | **383,154** | **9.84× / 6.40×** |

- 原报告 `213,224` 仅计入“最终采纳调用”的输入 token（对应 soft 采纳输入为 `228,462`，高于原报告估计的 `~215k`）；且 `M2` 输出与推理 token 高于 `B0`。
- Qwen 侧通过精确分词器重构的基础逻辑 Prompt 为：`B0 = 2,549,702`、`Hard = 203,880 (12.51×)`、`Soft = 222,278 (11.47×)`；首次通过率依次为 `96.0% (96/100) -> 83.3% (140/168) -> 75.0% (126/168)`（额外生成尝试 `5 / 35 / 50` 次）。本地工作区缺失 Qwen 逐次尝试日志，暂无法回算 Qwen 全部重试的输出/总 token。

### 3.3 主报告其余关键数值勘误
1. **GPT `B0` 有效历史引用实为 `0/100`**（[predictions.jsonl:87](file://<REPO_ROOT>/audit/longtutor/frozen/stage3_runs/stage3_holdout__B0__learned_gate__gpt-5-mini__judge-gemini-3-flash-preview__b158cfc27111b/predictions.jsonl#L87) 的 `[212]` 是当前题本身）；`B0` 无 `selected_anchor_qid` 字段，“100/100 精确一致”仅覆盖 `M2` 变体且允许空对空（`null == null`）。
2. **`13%` vs `19%` 泄答差因**：来自是否对 `EXPLICIT_ANSWER` 做 Unicode NFKC 归一化（多出 6 条全角冒号样本：行 `2, 26, 54, 71, 94, 96`）；且两种正则均会漏检直接答案（如 row 1 直接给出“能，不能”）。
3. **跨基座 `p=5.378e-6`**：对应的是准确率差 `+34 pp` 的 McNemar 检验，须从 Macro-F1 差值（`+0.442`）旁移回准确率列。
4. **`StepVerify`（Qwen `N=120`）**：`direct` 原生 Macro-F1 为 `.284479`（应为 `.284`，原报告二次舍入为 `.285`）；固定到金标 7 类（`0–6`）后，`direct = .366`、`prompt_only = .307`、`structured = .379`（`structured vs direct` 差值从 `.095` 缩至 `.014`，精确率 McNemar `p=0.296`）；`structured` 误拒 `41/60` 条正确解题链（特异度 `31.7%`）。
5. **Qwen2.5-Math-7B Pilot 的 `3.1%`（`1/32`）**：实为 `32/32` 结构化公开输出全空字符串的格式崩坏（唯一胜局是空串击败参考回复），`0/72` 解析成功，反映的是该配置下的格式输出故障。

---

## 四、按严重度排序的完整缺陷清单（P0 / P1 / P2）

### P0：投稿前必须修复或收窄宣称的致命阻断点

1. **`P0.1` LongTutor 主对比缺少归因对照**
   - **证据**：`B0` 单次调用完成 Task 1+2+3，而 `M2` 跳过 Task 1、拆成 2 次调用、并追加完整教学风格/禁泄答/引用指令。`stage3_holdout` 缺失 `R1/R2/M1` 或等指令压缩对照；在 `dev30` 上 `R2`（`3.292`）已拿回 `M2-B0`（`3.642 vs 2.017`）教学分差的 `78.5%`，`M1`（`3.867`）高于 `M2`（[run_stage3_longtutor.py:306](file://<REPO_ROOT>/audit/longtutor/scripts/run_stage3_longtutor.py#L306) · [dev30 对比](file://<REPO_ROOT>/audit/longtutor/runs/comparison_dev30_B0_R1_R2_M1_SymRules_M2__judge-gemini-3-flash-preview.md#L128)）。
   - **最小修复**：在相同 `100` 条 holdout 上补跑：(a) Task 2/3-only 全历史 `B0`；(b) 证据、风格指令、阶段数与重试预算全部对齐的压缩两阶段 `prompt-only` 基线；(c) 固定锚点下的 `first_divergence_step` 单变量消融。

2. **`P0.2` MathTutorBench 存在表面指令与算力预算双重混淆**
   - **证据**：仅 `m2_structured` 显式写明 `End with one concrete, doable question` 与 `Never reveal the final answer`，`m2_prompt_only` 缺失这两句（[freeze_pilot.py:24](file://<REPO_ROOT>/audit/mathtutorbench/scripts/freeze_pilot.py#L24) · [run_stage3_mathtutorbench_gpu.py:76](file://<REPO_ROOT>/audit/mathtutorbench/scripts/run_stage3_mathtutorbench_gpu.py#L76)）；而官方 RM 评分细则直接奖励提问并惩罚直给答案。此外解码上限与 token 预算不等（本地 `96 vs 512` / `8 vs 640`；GPT `1,024 vs 2,048`，实际输出 `130,810 vs 78,925`）。
   - **最小修复**：把公开回复的每一条指令逐字复制到 `prompt_only`，统一消息角色、停用词与 `max_tokens`，仅单变量切换“是否生成私有结构化推理字段”，重评 200 条对话。

3. **`P0.3` MathTutorBench “0/200 RM 训练重叠” 宣称失实**
   - **证据**：[freeze_full_clean320.py:118](file://<REPO_ROOT>/audit/mathtutorbench/scripts/freeze_full_clean320.py#L118) 仅检查整段前缀全等。按归一化题干+有序对话轮次子串检索：190 条非空题干中 **169 条**出现在官方 RM 训练集；**`24/200`** 可见前缀完整包含于更长训练历史中，其中 **`22/200`** 连被扣留参考教师回复也原样出现在训练历史里（如 regular source `154` ⊂ train row `7749`，hard source `99` ⊂ train row `4257`）。
   - **最小修复（零新推理即可完成）**：立刻更正口径并报告完整敏感性——剔除 22 条完整子串重叠后，GPT `D/P/S` 胜参考为 **`32/54/156 of 178`**，Qwen 为 **`54/94/138 of 178`**；在 `21` 道训练完全未见题干上分别为 **`4/7/21`** 与 **`8/13/17`**。

4. **`P0.4` 自动裁判偏好与语法校验被过度表述为“已核验教学质量”**
   - **证据**：
     - 跨裁判检验中，同一批 GPT `B0 vs hard` 回复下，Gemini `T-Avg` 涨 `+1.715`，GPT 裁判仅 `+0.0075`（`40W/16T/44L, p=0.7436`），除 `history_score` 外其余 3 维方向全反（[inter_judge_agreement.json:48](file://<REPO_ROOT>/audit/longtutor/option1_cross_judge/inter_judge_agreement.json#L48)）。
     - LongTutor 裁判仅输入金标文本与候选文本，完全不可见学生真实历史（[compute_ai_tutor_eval_metrics.py:91](file://<REPO_ROOT>/third_party/LongTutor/scripts/compute_ai_tutor_eval_metrics.py#L91)）。
     - 原始预测存在硬伤反例：Qwen 在 `QID 2194` 上全部 12 条 hard/soft 回复写出 **`7+3>10`**（[qwen/M2-soft/predictions.jsonl:8](file://<REPO_ROOT>/audit/longtutor/option1_outputs/qwen/M2-soft/predictions.jsonl#L8)）；`learner [redacted]` 捏造学生列方程步骤绕过正则并获 Gemini `history=4, strategy=5`（[qwen/M2-v1.0/predictions.jsonl:25](file://<REPO_ROOT>/audit/longtutor/option1_outputs/qwen/M2-v1.0/predictions.jsonl#L25)）；`learner [redacted]` 直接说出 `900°` 再提问同一答案绕过泄答检测（[qwen/M2-soft/predictions.jsonl:57](file://<REPO_ROOT>/audit/longtutor/option1_outputs/qwen/M2-soft/predictions.jsonl#L57)）；MathTutorBench hard source `171` 让学生重复计算刚刚算对的 `8×0.25=2` 却拿到 `+14.8438` RM 分。
   - **最小修复**：将“核验”严格收窄为“Schema 与合法历史题号约束”；引入至少 2 名数学教育背景评测者，向其提供完整原题与真实做题历史，对平衡配对子集做盲评（数学正确性、虚假归因、答案泄露、下一步引导价值分项打分）。

5. **`P0.5` Figure 1 走例与数据流箭头存在事实错误**
   - **证据**：[build_fig1_ccfa.py:259](file://<REPO_ROOT>/paper/figures/fig1_m2_method/build_fig1_ccfa.py#L259) 将 `[2189]+[767]`（即 `learner [redacted]`, row 6）标为 `M2-soft -> TD`，实测中 `GPT M2-soft` 与 `Qwen M2-soft` 均将该条判为 **`PE`**（[GPT soft row 6](file://<REPO_ROOT>/audit/longtutor/option1_outputs/stage3_holdout__M2-soft__learned_gate__gpt-5-mini__judge-gemini-3-flash-preview__d499bc095056/predictions.jsonl#L6) · [Qwen soft row 6](file://<REPO_ROOT>/audit/longtutor/option1_outputs/qwen/M2-soft/predictions.jsonl#L6)）；同时图面缺少 `N3 -> N5` 的诊断级独立校验边，导致回流箭头 `E8a` 看起来像教学失败可改写诊断；且“无手工常数”“无泄露”“11×”在图上缺少限定条件。
   - **最小修复**：替换为一条**实际在 `M2-soft` 中走通并命中 `TD`**的完整真实记录（如 `learner [redacted]` 配 `[768]`），补全分阶段校验箭头，并按实测契约重写节点标注。

---

### P1：审稿人几乎必打的重大质疑

- **`P1.1` `M2-soft` 双基座反向行为与 `none` 断点漏洞**：GPT 上 `TD` 预测从 `25 -> 5`（9 条原本正确的 `TD` 改判 `PE`，即使文本里写出了额外除法/5 秒先发/隐藏角等断点）；Qwen 上 `TD` 预测从 `1 -> 19`，其中 **7/19** 条 `first_divergence_step == "none"`（含 3 条真阳）却被校验器直接放行。需在校验器中禁止 `TD` 配 `"none"` 断点，并通过四分类开关 × 先验开关的 `2×2` 因子实验拆解原因。
- **`P1.2` 跨裁判归因与 Gemini 模板风格偏置**：GPT `B0` 内部 19 条泄答回复的 GPT 策略分（`4.158`）低于其余 81 条（`4.444`），长度与 GPT `T-Avg` 的 Spearman 相关为 `-0.007`，实证支持的是“GPT 裁判对泄答宽容度高”，尚无证据支持“GPT 因冗长或泄答而额外加分”；同时金标 `97/100` 以 `小同学，` 开头（M2 `89–100%` 模仿，`B0` `0%`），存在未测量的 Gemini 风格偏置；且 Qwen 32 条相同旁路回复在两次 Gemini 评分间有 `18/32` 出现维度分波动（最大 1.0 分）。需补齐全部 6 组（含 Qwen 与 soft）双裁判互评并对相同文本复用同次评分。
- **`P1.3` 共有题库暴露、高频题聚集与历史探索接触**：`45/47` holdout 目标 QID（覆盖 `96/100` 样本）出现在训练学生历史序列中；`QID 2288 (14)`、`1125 (12)` 高度集中；门控 5 折 CV 未按 QID 分组（`621/840` 折外样本共享折内 QID）；历史探索期曾查看全量 1000 标签分布。需改用 QID 分组 CV 与聚类 Bootstrap 区间，并在锁定方法后于全新题族做一次前瞻性验证。
- **`P1.4` 归因与互换消融的混杂**：`no-provenance` 新增了显式固定锚点指令（且 `18` 新增/`6` 消除，`p=0.0227`，但 `T-Avg` 等价性未做 TOST 检验）；`td-pe-swap` 同时改了标签、策略名与定向教学提示词，且同 62 条上**不改标签**的 `no-provenance` 重写 bigram 距离已达 `.793`（swap 为 `.803`）。需补一条同标签、同固定锚点、同完整归因的基线重绘。
- **`P1.5` `StepVerify` 选择性缺失、低特异度与金标噪声**：GPT 全量 120 条缺失；Qwen 误拒 `41/60` 正确链；金标本身存在明显误标（source `44` 把正确的 `10×4=40` 标成错步，source `957` 把正确的 10 英里步标成错步）。若保留定位主张，需补齐 GPT 120 条并对 60 条错链做双人盲审并行报告原始/复核标签。
- **`P1.6` 跨基准复现与单轮静态评估边界**：MathTutorBench 是单次调用的英文适配，未复用 199 轮蒸馏、学习门控与双调用架构；官方 RM 与 Qwen 生成器同属 Qwen 家族，且其验证集上仅凭“问号结尾”启发式即可达 `66.29%` 期望准确率；所有实验均为离线单轮输出评估，未观测学生续答或真实学习增益，且每组仅单次运行。

### P2：工程可复现性与报告规范打磨
- 将 `build_fig1_ccfa.py` 对用户级 `paper_style` 路径的外部依赖内联或打包至项目目录，并将示例记录的键名与哈希写入 `manifest.json`。
- 找回并归档 CLUSTER H100 上 Qwen LongTutor 逐次尝试日志与 MathTutorBench Qwen 逐条原始响应；把 `shards_sha256` 改为真实权重摘要（或明确改名为 `shards_stat_fingerprint`）。
- 完整记录代理端点的实际返回模型 ID、日期、单/双边检验与多重比较说明；单独统计文本控制字符损坏（如 Qwen hard row 5 `learner [redacted]` 含退格符）、空回复（如 GPT `prompt_only` 2 条与 `structured` 1 条）与提取失败。

---

## 五、最小高 ROI 补救与升级路线（按优先级与收益排序）

| 优先级 | 行动项 | 预算与工程量 | 对录用概率的影响 |
|---|---|---|---|
| **第 1 步（零新推理，立即可做）** | **全面纠偏主报告与重绘 Figure 1**：发布 `all100/clean98`、全部尝试/总 token 账本、MathTutorBench 22 条子串重叠与 21 条未见题干敏感性、统一 7 类 `StepVerify` Macro-F1、删除“非 LLM RM / 0 重叠 / 100% 核验”等过度宣称；Figure 1 更换为真实 `M2-soft -> TD` 样本并修正阶段校验箭头。 | 零 API / GPU 成本 | 立即消除全部“事实自相矛盾”直接拒稿项 |
| **第 2 步（决定能否投 ACL/EMNLP Main 的生死实验）** | **补跑 LongTutor 公平对照 + 断点单变量消融（同一 100 条）**：(1) Task 2/3-only `B0`；(2) 与 `M2` 共享同一套压缩证据、教学风格指令、阶段数与重试预算的 `prompt-only` / `LongTutor 规则+指令` / `RegulaTutor 风格` 对照；(3) **固定锚点下对比**：直接 `TD/PE` 判断 vs 操作相似度 vs 显式 `first_divergence_step`（并禁止 `TD` 配 `"none"`）；(4) 补跑 `no-provenance` 同标签同锚点基线。 | 中低（约 300–500 次轻量 API 调用 + H100 短作业） | 直接决定 `N3` 能否作为主会核心贡献成立；若 `first_divergence_step` 在固定锚点下显著胜出，冲 **ACL/EMNLP Main** 成立 |
| **第 3 步（补平 MathTutorBench 公平性）** | **跑表面指令与预算完全对齐的 MathTutorBench `prompt_only` 对照**：逐字复制公开回复指令，统一角色/停用词/`max_tokens`，仅单变量开关私有结构化字段，双基座重评 200 条（若保留 `StepVerify` 主张则补跑 GPT 120 条并复核 60 条错链标签）。 | 低（200 次 API + 200 条 Qwen H100 秒级推理） | 把 MathTutorBench 从“提示词不公平对照”变成干净的“私有结构化推演价值”证据 |
| **第 4 步（解决自动裁判信任危机）** | **补齐 6 组双裁判交叉评 + 轻量双人数学教师盲评**：用 `gpt-5-mini` 补评 Qwen 三路（真正的跨家族非自评！）与 GPT `M2-soft`（相同文本复用评分）；组织 2 名数学背景评测者（给原题+真实学生历史）盲评 60–80 对代表样本，分项打分：数学正确性、虚假归因、答案泄露、下一步引导价值。 | 低 API 成本 + 少量人工盲审 | 直接回应审稿人对自动裁判与真实教学质量的头号质疑 |
| **第 5 步（若冲主会）** | **锁定方案后在全新题族做一次小规模前瞻验证**（并在门控 CV 改为 QID 分组），彻底隔离“历史探索期看过 1000 标签分布”的方法论隐患。 | 中等（仅在确认冲 Main 时执行） | 封死“回顾性划分与单次运行方差”的最后审稿口子 |
