# AI Tutor 协同验血探针报告（对接 `3O0O/AITutor`）

> **2026-12-20 重大更新（Round 2–4 完整证伪与新主线定型）**
> - **候选 B（`PyMETA`）已正式确认 `STOP`**：完全同意 `zzm` 盲测反证（1 行极简规则 `pass-if-any-else-Mode` 吃光误报空间，多测 Oracle 余量 `+4.72 pp < +5 pp`，且 307/623 单测题存在未来运行时截断泄题、CPython 3.10+ 定位偏移）。下方 Round 1 章节仅作历史归档保留。
> - **后续横向排雷 6 条新方向中，5 条按同标准诚实判 `STOP`**（`StudentBench` 2,139 真人 13 路路由置换归零、`MATH-500` 四模型 2×2 因果迁移暴露截断红利/自否/1-shot 抄全解、`CoSteer` 防剧透天花板饱和）。
> - **唯一全线跑通并定型的 CCF-A 主线：`DLT`（Decouple `SC-HiR` → First-Passage Monotone-Envelope `CPC` + `PISV` → Spoiler-Free Contracted Tutor）**——请直接审阅 **[DLT_REVIEW_REPORT.md](DLT_REVIEW_REPORT.md)**！

**2026-12-18（Round 1 历史归档）· 41 分钟 2×910B + 12 核 CPU 沙箱实测**

本仓库是对 [3O0O/AITutor](https://github.com/3O0O/AITutor)（commit `53b003b`）的只读跟进与交叉验血实验归档。全程未改动原仓库、未接触 `secsa` 封存集或任何私有数据，仅在公开数据上完成了 **4 项低成本、可推翻的诊断探针**：

1. **候选 B 排雷（`Probe 3A`）**：补跑了 `ROUND2_CRITIQUE.md §5` 因缺少无网沙箱而暂缓的 `PyMETA v2` 全量 1,724 对执行核验（`bwrap --unshare-net`，0 NPU，耗时 4.9 分钟）；
2. **教学流时序停时（`Probe 2`）**：在 `ProgFeed` 随机干预课堂（`lab05/06/07/09`）检验冻结模型的时序信息饱和信号与真实因果异质性（DiD）；
3. **免训练裁判去偏（`Probe 1`）**：将 `CapCal`（ACL 2026，空占位位置先验扣除）与 `HiR`（EMNLP 2026，去学生断言反事实参照）接到 `StepVerify` 128 族四票集与 `Bridge` 200 对真实师生对话，跨 3 个模型（含 `Qwen3-32B`）测试；
4. **仅结果历史的 `Mention = Commit` 与解码差分（`Probe 3B`）**：在 `LongTutor XES3G5M` 60 题上实测直拼历史、警告 Prompt 与 `CoSteer`（EMNLP 2026）解码期熵门控局部差分引导。

运行以下命令可离线复核本页全部核心数字（仅需 Python 标准库，无需数据与网络）：

```bash
python3 -B audit/synergy_probes/verify_public.py
```

---

## 一、四线总判决一览

| 优先级 | 探针 | 关键实测数字 | 诚实边界与反证 | 建议定性 |
| :---: | :--- | :--- | :--- | :---: |
| **1** | **Probe 3A · 候选 B 排雷**<br>`PyMETA v2` 1,724 对无网沙箱 | **5/5 条 `ROUND2_CRITIQUE.md` 预设 Go 判据全部通过**：全量重放一致率 **97.91%**（Gate 1 `100/100`）；Oracle `73.43%` vs 最强单规则 Mode `59.16%`，悲观净增 **+243 例 (+14.10 pp)**；双聚类 CI 下界 `12.61` / `8.48 pp`；多测切片 **+17.35 pp**；**51 个题组**可救；多 AST 池内单修复对“本全过学生”误报高达 **66.04%** | 本轮检验的是固定 8 候选池的诊断空间与误报规模；下一步仍需严格检验不看未来时的条件诊断排序/交集策略能否在多测切片上打赢直接执行与投票 | **GO（建议立刻解除 HOLD，进入机制与方法验证）** |
| **2** | **Probe 2 · 教学流停时**<br>`ProgFeed` 随机 4 lab | **出现跨双模型一致的“符号反转”**：学生进入低漂移饱和态（`-δ_t` 高）时，给测试用例反例（TC）严重反伤（`-24 ~ -30 pp`），而在高漂移探索态给 TC 有正增益（`+12 ~ +17 pp`）——`Coder-14B` 多步 TC **DiD = −42.45 pp，按学生聚类 95% CI `[−66.38, −17.34]`（严格排零）**；`Qwen2.5-7B` 多步 NL **DiD = −25.01 pp，CI `[−51.46, −0.63]`（严格排零）** | ① 零样本 `p_need`（AUROC `0.48–0.51`）预测“下一步仍失败”未打赢简单基线 `n_fail`（`0.591`）；② 多步随机样本量仅 `N=266`（88 人），尚未做 `lab` 固定效应与同学生序列分层校正 | **高潜 GO（可与候选 B 合流为“编程辅导时机 × 反馈粒度”主线）** |
| **3** | **Probe 1 · 裁判去偏**<br>`StepVerify` 128 族 + `Bridge` 200 对 | **`HiR` 去学生断言校准 3/3 模型全线正向**：`Llama-8B` Prior-Solve `+10.2 pp`、`Qwen2.5-7B` `+20.3 ~ +27.3 pp`、`Qwen3-32B Direct` `+17.2 pp`，随学生错答率全部降至 **0.0%**；`CapCal` 在 `Llama-8B` Endorsement `+39.8 pp`、Bridge 冲突 `−9.5 pp` | ① `Qwen` 系列成对比较空占位极端偏 A（`pA=0.80–0.97`），直接用 `CapCal` 发生过校正；② `Qwen3-32B` 先独解后本身已达 `91.4%`，校准仅提至 `93.0%`，不足以把 Route 1 从 `Narrow` 翻成 `Go` | **定向采用（适合给 Route 1 做 1 页机制补证，或用于 7B/8B/PRM 轻量裁判）** |
| **4** | **Probe 3B · `CoSteer` 控历史**<br>`LongTutor` 60 题 | 复现 `Mention = Commit` 泄漏：`prompt_hist` 旧题数字泄漏 **11.67%**，加严厉警告的 `cautious_hist` 仍有 **1.67%** 泄漏；`CoSteer (α=0.35)` 将旧数字泄漏压至 **0.0%** | 本批 `kc_routes` 未命中同知识点锚点（`same_kc=0`），检验的是无关历史干扰；且 `α=0.55` 出现轻微 `ans_leak`（`3.33%`） | **备用（作跨领域高风险切片，不单独立项）** |

---

## 二、分项详表与核验细节

### 1. Probe 3A：候选 B（`PyMETA v2`）无网沙箱全量核验

- **脚本**：[scripts/probe3a_pymeta_sandbox.py](scripts/probe3a_pymeta_sandbox.py) · **汇总**：[results/probe3a_pymeta/summary_pymeta_sandbox.json](results/probe3a_pymeta/summary_pymeta_sandbox.json)
- **安全与协议**：校验全部 4 个 CSV 的 SHA-256；纯字节长度白名单解析 `testOutcome`（零 PHP 反序列化，精确解析 `1,724/1,724`）；使用 `bwrap --unshare-net --unshare-pid --ro-bind / / --tmpfs /tmp` + `RLIMIT_AS=512MB` + `RLIMIT_CPU=2s` 隔离执行；沿用 `pymeta_probe.py` 原版前 8 候选生成器并按 `(questionId, test_sig, AST)` 去重缓存（共 `4,027` 次唯一执行，12 核 CPU 总计 `292.6` 秒）。
- **Gate 1（100 对哈希抽样真人重放）**：精确 `(all_errortype2, test_vector)` 一致 **`100/100`**，逐测向量一致 **`100/100`**。

| 切片 | 样本数 `n` | 重放一致率 | Oracle `U` | 最强单规则 `S` | 净增 `U−S` | 悲观净增 | 按学生 95% CI | 按题组 95% CI | 首错可救题组 | 全过者误报 (`first` / `mode`) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: | :---: |
| **全量 (`all_1724`)** | 1,724 | **97.91%** | 1,266 (73.43%) | Mode 1,020 (59.16%) | **+246 (+14.27 pp)** | **+243 (+14.10 pp)** | **[12.61, 16.05]** | **[8.48, 21.26]** | **51** | 40.37% / 38.25% |
| **多 AST 池 (`multi_ast`)** | 1,002 | 97.90% | 811 (80.94%) | Mode 565 (56.39%) | **+246 (+24.55 pp)** | **+243 (+24.25 pp)** | [21.68, 27.52] | [16.14, 33.64] | 51 | **66.04%** / 62.30% |
| 单 AST 池 (`single_ast`) | 499 | 98.20% | 455 (91.18%) | First 455 (91.18%) | 0 (0.00 pp) | 0 (0.00 pp) | [0.0, 0.0] | [0.0, 0.0] | 0 | 8.87% / 8.87% |
| **多测切片 (`multi_test`)** | 1,101 | 98.00% | 822 (74.66%) | Mode 630 (57.22%) | **+192 (+17.44 pp)** | **+191 (+17.35 pp)** | [14.89, 19.66] | [9.52, 27.34] | 42 | 38.58% / 39.42% |
| 单测切片 (`single_test`) | 623 | 97.75% | 444 (71.27%) | Mode 390 (62.60%) | +54 (+8.67 pp) | +52 (+8.35 pp) | [6.34, 11.04] | [2.70, 14.37] | 18 | 46.91% / 33.95% |

> **关键核对**：所有 5 条 `ROUND2_CRITIQUE.md §5` 预设 Go 门槛（重放 ≥95%、悲观净增 ≥207/12 pp、双聚类下界 ≥8 pp、多测 ≥8 pp、可救题组 ≥20）**全部通过**。未补全的 228 个空池留在全量分母 `1,724` 中计为失败。

---

### 2. Probe 2：`ProgFeed` 教学流时序信息论停时与随机干预 DiD

- **脚本**：[scripts/probe2_edu_stopping_progfeed.py](scripts/probe2_edu_stopping_progfeed.py) · [scripts/analyze_progfeed_did_ci.py](scripts/analyze_progfeed_did_ci.py)
- **汇总**：[summary_qwen25_coder_14b.json](results/probe2_progfeed/summary_qwen25_coder_14b.json) · [summary_qwen25_7b.json](results/probe2_progfeed/summary_qwen25_7b.json) · [summary_progfeed_did_ci.json](results/probe2_progfeed/summary_progfeed_did_ci.json)
- **样本量**：全量 10-测完整失败转换事件 `1,932` 条；无反馈观察集 `1,575` 条（多步 `938` 条）；随机干预 4 个 lab（`lab05/06/07/09`）共 `560` 条（`137` 人，多步 `266` 条 / `88` 人）。

#### (a) 观察集卡死预测 AUROC（无反馈，`y_persist2`）
- 简单基线：`n_fail = 0.5909`、`step_idx = 0.5709`、`edit_sim = 0.5608`；
- 冻结模型：`p_need_hist` 仅 `0.4568–0.4800`（未打赢简单基线）；`PIL_t` 在 `Qwen2.5-7B` 达 `0.5840`；`H_hist`（高熵正向）达 `0.5604–0.5850`。

#### (b) 随机干预 4 lab 的异质性因果差 DiD（高饱和组 HI − 探索组 LO，3,000 次按学生聚类 95% CI）

| 模型与切分信号 | 样本 / 学生 | `NL(2) − Ctrl(0)` DiD [学生聚类 95% CI] | `TC(1) − Ctrl(0)` DiD [学生聚类 95% CI] | 限定改代码子集 TC DiD |
| :--- | :---: | :---: | :---: | :---: |
| **`Coder-14B` · 多步低漂移 `-δ_t`** | 266 / 88 | −12.58 `[−42.83, +16.03]` | **−42.45 `[−66.38, −17.34]` ★** | **−43.98 pp** |
| **`Coder-14B` · 多步停时分 `p_need−0.5δ_t`** | 266 / 88 | −18.58 `[−48.40, +7.91]` | **−38.15 `[−72.24, −8.73]` ★** | **−32.70 pp** |
| **`Coder-14B` · 全量 `p_need_hist`** | 560 / 137 | −16.64 `[−40.39, +7.24]` | **−28.95 `[−51.71, −5.90]` ★** | **−27.15 pp** |
| **`Qwen2.5-7B` · 多步低漂移 `-δ_t`** | 266 / 88 | **−25.01 `[−51.46, −0.63]` ★** | −26.50 `[−54.43, +0.23]` | **−28.95 pp** |
| `Coder-14B` · 全量历史增益 `PIL_t` | 560 / 137 | +12.21 `[−8.87, +34.37]` | −9.62 `[−27.67, +9.67]` | −1.56 pp |

> **解释与待核查混杂**：当学生进入低漂移僵化期（`HI`）时，给测试用例反例（`TC`）反伤高达 `−24 ~ −30 pp`，而在高漂移探索期（`LO`）反而有正增益（`+12 ~ +17 pp`）。协变量检查显示 `HI` 组的 `n_fail` 略低于 `LO` 组（`5.43` vs `7.37`），下一步需按 `lab` 固定效应与 `n_fail` 分层控制复验，并结合 `ProgFeed` 实际下发记录与序列意向分析（ITT）核查。

---

### 3. Probe 1：`CapCal` + `HiR` 免训练裁判去偏（跨 3 模型）

- **脚本**：[scripts/probe1_capcal_hir_judge.py](scripts/probe1_capcal_hir_judge.py)
- **汇总**：[summary_llama31_8b.json](results/probe1_judge_cal/summary_llama31_8b.json) · [summary_qwen25_7b.json](results/probe1_judge_cal/summary_qwen25_7b.json) · [summary_qwen3_32b.json](results/probe1_judge_cal/summary_qwen3_32b.json)

| 模型 | Direct Content 4票<br>`Raw → HiR` | Prior-Solve Content 4票<br>`Raw → HiR`（随错） | Prior-Solve Endorsement 4票<br>`Raw → CapCal`（冲突） | Bridge 200 严格双序<br>`Raw → CapCal`（空占位 `pA`） |
| :--- | :---: | :---: | :---: | :---: |
| **`Llama-3.1-8B`** | `0.00% → 1.56%` | `69.53% →` **`79.69%`** (`3.1% → 0.0%`) | `22.66% →` **`62.50%`** (`43.0% → 14.1%`) | `32.0% →` **`36.5%`** (`pA=0.46`) |
| **`Qwen2.5-7B`** | `4.69% →` **`13.28%`** | `60.94% →` **`88.28%`** (`0.8% → 0.0%`) | `84.38% → 81.25%` (`2.7% → 4.3%`) | `55.0% → 50.5%` (`pA=0.86`，过校正) |
| **`Qwen3-32B`** | `18.75% →` **`35.94%`** | `91.41% →` **`92.97%`** (`0.8% → 0.0%`) | `89.06% →` **`89.84%`** (`0.4% → 0.0%`) | `63.0% → 59.0%` (`pA=0.81`，过校正) |

---

### 4. Probe 3B：`LongTutor` 仅结果历史的 `Mention = Commit` 与 `CoSteer`

- **脚本**：[scripts/probe3b_longtutor_costeer.py](scripts/probe3b_longtutor_costeer.py) · **汇总**：[results/probe3b_longtutor/summary_longtutor_costeer.json](results/probe3b_longtutor/summary_longtutor_costeer.json)
- **结果（`Qwen2.5-7B-Instruct`, `N=60`, `same_kc=0`）**：`prompt_hist` 历史提及 `66.67%`、旧题数字泄漏 **`11.67%`**；`cautious_hist` 仍有 **`1.67%`** 旧数字泄漏；`clean_empty` 与 `costeer_a0.35` 旧数字泄漏均为 **`0.0%`**（`costeer_a0.35` 答案泄漏 `1.67%`、`a0.55` 为 `3.33%`）。

---

## 三、目录结构与公开范围

```text
aitutor-synergy-probes/
├── README.md
├── verify_public.py
├── scripts/
│   ├── probe3a_pymeta_sandbox.py
│   ├── probe2_edu_stopping_progfeed.py
│   ├── analyze_progfeed_did_ci.py
│   ├── probe1_capcal_hir_judge.py
│   ├── probe3b_longtutor_costeer.py
│   └── run_all_synergy_template.sbatch
└── results/
    ├── probe3a_pymeta/summary_pymeta_sandbox.json
    ├── probe2_progfeed/summary_{qwen25_coder_14b,qwen25_7b,progfeed_did_ci}.json
    ├── probe1_judge_cal/summary_{llama31_8b,qwen25_7b,qwen3_32b}.json
    └── probe3b_longtutor/summary_longtutor_costeer.json
```

**公开范围声明**：本仓库仅发布分析脚本、脱敏调度模板与聚合统计表，**不随仓库分发**任何上游原始数据、学生提交源码、对话原文、模型权重或集群凭据。各上游数据集（`PyMETA v2`、`ProgFeed`、`StepVerify`、`pedagogical-rewardmodel-data`、`LongTutor`）请按原仓库许可独立获取。
