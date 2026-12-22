# 长时程 AI Tutor 深度审计本地知识库｜总索引

> **建立与核验日期**：2026-12-22  
> **目录位置**：`knowledge_base/long_horizon_aitutor/`  
> **建设目的**：完整沉淀外部 2025–2026 一手论文、基准数据集、强竞品、时序方法数学边界、本工作区全部历史实验复盘以及真实原始失败病例，避免长对话遗忘，为后续方法选型与顶会研究提供长期可追溯的事实底座。

---

## 一、知识库文档导航

| 文档 | 核心内容 | 覆盖范围与核验深度 |
|---|---|---|
| [01_benchmarks_and_datasets.md](01_benchmarks_and_datasets.md) | 外部基准与真人/模拟数据集全量审计 | 13 项基准与数据集（`EduClaw-Bench`、`UserLM/EngagementRL`、`SafeTutors`、`EPFL ACL 2026.1412`、`TutorMoments`、`LongTutor`、`EduardoRL`、`StudentBench`、`Eedi QATD-2k`、`ProgFeed`、`TutorTrace`、`Watching the Work`、`MTM v1`），全部核验到正文、官方代码仓、评分脚本与许可边界 |
| [02_rivals_and_ts_methods.md](02_rivals_and_ts_methods.md) | 2025–2026 强竞品与 9 类时序方法边界审计 | 12 项强竞品（`EduardoRL`、`TutorForge`、`DICE`、`MHPO`、`UCO`、`RegulaTutor`、`CLEAR-Mem`、`Leaks by Installments`、`SocraGate`、`Chung et al.`、`HTR-Miner`、`Do et al.`，11 项全文核验，`CLEAR-Mem` 经公开代码与结果表+OpenAlex 核验）+ 9 类时序方法（`B1–B9` 原文公式、适用条件与反例） |
| [03_workspace_experiments_autopsy.md](03_workspace_experiments_autopsy.md) | 本工作区五簇历史实验客观复盘 | 逐项核对 `TS-Diag-Gate v1.0`、`LongTutor / Option 1 / MathTutorBench`、`VCEG / Route 1 / Teachable Calibration / Final Gate`、`PR #1 DLT & PR #2 IB-Gate/Decode`、`Fresh Scout A–E / Wave D / Track 3 / PyMETA`；清晰区分“证据确凿的结论”与“原实验设计疏漏” |
| [04_raw_failure_cases.md](04_raw_failure_cases.md) | 28 例真实原始失败/对照病例逐字解剖 | `StudentBench Quant` 16 例严格匿名配对病例（`A01–A16`，含同后测对照）+ 4 例坏键异常（`K1–K4`）+ `XES3G5M` 8 例高置信末错（`X1–X8`，含 T6 内存逐参数 logit 分解）+ 3 例工程存档输出（鸽子题、加班题、舞者变式） |
| [05_route_comparison_ready.md](05_route_comparison_ready.md) | 跨文档纠偏、四条候选路线对比与选型手册 | 8 条跨文档一致性纠偏与新发现 + 统一核心科学矛盾 + 4 条重构后的候选路线横向对照（含时序方法真实定位、零付费 API 先导验证方案与顶会门槛） |
| [06_story3_validation_protocol.md](06_story3_validation_protocol.md) | 故事三主方法与双人并行验证协议（**五阶段渐进定稿 v1.2**） | 完整合并对抗审计（16 P0 / 20 P1 / 21 P2）与防撞车终审纠偏，拆为每步 2–8 小时的 **Stage 0 → Stage 4 短周期检查点**（先查瓶颈再放量），并按**协作者多卡华为昇腾 910B 主力 × H100 轻校准**重平衡算力分配 |
| [07_novelty_and_collision_audit.md](07_novelty_and_collision_audit.md) | 故事三与主方法 Z 终审防撞车与全量文献库（139 篇一手核验） | 覆盖 2024–2026.12 教学泄露与支架（41 篇）、通用多轮安全与推理期规划（39 篇）、竞争风险与概率约束 MDP 理论渊源（30 篇）、多轮归属追踪（11 篇）及 18 项旧竞品复核；终审判级 **ORANGE（无 RED 直接撞车，分模块高重叠）**，明确护城河定位与防重复发明轮子话术 |

---

## 二、快速查阅：核心硬结论速查表

### 1. 哪些本地历史结论已确凿，哪些属于旧实验盲点？
- **证据确凿，无需重做**：
  - `PyMETA` 盲测（`-8.54 pp`，固定候选池事后上限仅 `+52 < +56`）；`Final Gate`（`-0.34 pp`，事后上限 `+8 < +18`）；`Track 3` DeepSeek Flash 饱和（同批 `58/58`，迁移 `512/512`）。
  - `TS-Diag-Gate v1.0` 的具体三档标量递推 `M2` 在 `StudentBench Quant H2` 上无效（`-0.004783`，5×5 交叉桶 `-0.000724`，剔除 `K1–K4` 后 `-0.005052`）。
  - `StepVerify` 末行纯数字格式捷径（`1002/1002`）；`IB` 探针存在 `20/30` 题重合、`M5L1_456` 坏键、首 token 熵对称性及关 thinking 改写混杂。
- **旧实验存在明显疏漏，并未否定底层科研问题**：
  - `TS-Diag-Gate` 将 `Quant H2` 末块 **`440/484`** 全部压进同一档 `a_R=0.5`，抹平了导师完整代解（`A05`）与学生自行消元（`A06`）的本质差异；`482/484` 在 `R` 到 `H2` 间仍有同概念后续导师消息（中位数 `5` 条）；计划的 60 条 LLM 语义读者对照因 `HTTP 403` 未执行（`0` 次请求）；序列平均仅 `3.58` 块。
  - `StudentBench Quant H1b`（恢复后下一道同概念新题首答）真实错率高达 **`42.20%`**（`492/1102`，`600` 场），说明“改对后仍无法独立迁移”是真实且高频的现象。
  - `XES3G5M Gold` 1,000 条中 **`491/1,000`** 存在同秒历史、**`362/1,000`** Gold 理由引用了同秒非末题事件、**`457/1,000`** 严格更早历史无同完整路径题（`RF` 为 `138/212`），且 `X8` 暴露粗标签“图形认知”跨 54 天拿面积题预测等腰三角形底角。

### 2. 2026 外部基准与竞品的真实水位（勿再误判）
- **已有真实人类验证的强竞品**：`TutorForge`（AAAI 2027，步骤级归属 + 动态减援，10 人 4 天无笔记交叉 `+8.4 pp`）、`Chung et al.`（5 个月 10 所高中 $N=716$，粒子滤波+MPC，`+0.150 SD`）。
- **立即可用的开源强基线/基准**：`DICE`（MIT 代码 + `DICE-Bench` 20,477 决策点）、`CLEAR-Mem`（Apache-2.0 代码 + `LSS-Bench`）、`EduardoRL`（4B/27B 权重 + 10k 变体）、`EngagementRL / UserLM`（代码 + 权重 + `UserLM-8b`）、`EPFL ACL 2026.1412`（MIT 代码 + 240 题 + 对抗学生权重）、`TutorMoments`（520 冻结切点 + 7,280 回放，Plain Rigor 连 GPT-6 Astra 仅 `0.327`）、`Do et al. StuSim-Faithfulness`（T/M/G 忠实度检验代码）、`ProgFeed`（CC BY 4.0 真实学期代码提交与反馈）。
- **关键使用警戒线**：`EduClaw-Bench` 公开 `run_scorer.py` 与论文公式不一致且跨学生 LLM 的 ΔSolve 排名 Kendall $\tau$ 仅 `0.24 / -0.09 / 0.21`；冻结 LLM 学生上完全清空历史只能作负对照；`SafeTutors` 当前数据门控且仓库缺评测脚本。

### 3. 四条备选研究路线一览（详参 [05_route_comparison_ready.md](05_route_comparison_ready.md)）
1. **路线 1：操作级独立能力证据与迁移判断**（解决 `A05 vs A06`、`A13`、`X1–X4`、`X8` 的状态观测盲点；当前无需强套复杂 TS 骨干）
2. **路线 2：主动消除假说歧义的最小诊断性追问**（解决 `A14` $P(7,1)=C(7,1)=7$ 类观测不可识别问题；核心是序贯信息价值/多步决策）
3. **路线 3：目标相关的累积推理披露与诚实求助保护**（解决跨轮渐进泄露与不误杀“鸽子题”正常纠错之间的帕累托平衡；核心是来源与目标感知的累积账本）
4. **路线 4：操作特异的跨期证据修订与保持预测**（解决粗标签错觉、旧证修订与真实时间衰减；**最正统需要时序建模的路线**，前提是先对齐操作并控同秒与混杂）

---

## 三、本地数据与运行环境备忘
- **本地数据位置**：
  - `LongTutor (XES3G5M / MOOCRadar)`：`<REPO_ROOT>/third_party/LongTutor/data/`
  - `StudentBench` 镜像缓存：`<STUDENTBENCH_MIRROR_GIT>`（固定提交 `304c8d63c726e72b60510bba3a44454fc0726721`）
  - `TS-Diag-Gate v1.0` 完整代码与折外结果：`<REPO_ROOT>/audit/ts_diag_gate/`
- **可用 Python 环境**：`<REPO_ROOT>/audit/longtutor/.venv/bin/python`（Python 3.12.14，含 `numpy/scipy/pandas/sklearn/matplotlib`；画图时设置 `MPLCONFIGDIR=/tmp/mpl_ts_diag`）
- **算力与 API 状态**：本地 Mac + H100 / 4090 Slurm GPU 集群可用于开源模型训练与评测；`.env` 中 DeepSeek (`402`) 与 ChatAnywhere (`403`) 当前余额不足，需付费调用前应先确认充值或改用集群开源模型。
