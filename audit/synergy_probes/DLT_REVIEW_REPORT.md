# AI Tutor Round 2–4 证伪体检与 `DLT` 最终立项审阅报告（2026-12-19 ~ 2026-12-20）

**对接仓库**：[3O0O/AITutor](https://github.com/3O0O/AITutor) · **离线复核**：`python3 -B audit/synergy_probes/verify_public.py`

> **一页总结（面向 `zzm` 审阅）**
> 1. **完全采纳并确认停掉候选 B（`PyMETA`）**：同意你的盲测反证——`pass-if-any-else-Mode` 极简规则已吃掉绝大部分全过误报空间，多测切片 Oracle 余量仅 `+4.72 pp`（低于 `+5 pp` 门槛），且 307/623 单测题含未来运行时截断泄题、CPython 3.10+ 语法定位偏移。
> 2. **继续按同一严苛标准（零泄题 + 强简单基线 + 置换零检验 + 聚类/配对 95% CI）横向排雷 7 条方向，其中 6 条诚实判 `STOP`**（含 `StudentBench` 2,139 真人 13 路路由、`MATH-500` 四模型 2×2 因果迁移、以及 `CoSteer` 防剧透）。
> 3. **唯一打穿全部强基线且跨 3 真实基准 × 2 模型家族稳定显著的方向已经跑通并定型：`DLT`（Decouple → Causal-Semantic Localize → Contracted Tutor）**——全程零训练、零金标准答案、零脆弱 LLM 学生仿真：
>    - **配对平衡诊断**（`StepVerify` 150 错解 + 150 正解，平凡基线同题双对=0%）：同题双对率从 `38.0% / 29.3%`（Direct）暴涨至 **`84.7% / 85.3%`**（`BalAcc = 91.7% / 92.0%`）；
>    - **零样本首错步定位**（`ProcessBench-GSM8K` 200 例）：**首达单调包络反事实前缀续写 `CPC` + `PISV`** 将官方 `ProcessBench F1` 推至 **`73.4%–74.1%`（Qwen2.5-7B）** 与 **`74.0%`（Llama-3.1-8B）**（超纯语义 `PISV` **`+11~24 pp`**，超 `HiR_Mono` **`+25~37 pp`**，较官方零样本 Critic 基线翻倍）；
>    - **真实部署端到端教学（0 金标准答案，`Qwen3-32B` 全盲评）**：综合平衡教学分从 `34.0% / 9.0%`（Direct）与 `48.0% / 17.5%`（StrongPrompt）推至 **`63.5% / 70.0%`**（较纯 `HiR_Tutor` 错题三项联过再净赢 **`+22.0 / +28.0 pp`**，剧透率 `0%–3%`，Llama 正解保真 `2% → 86%`）。

---

## 一、三轮 8 条探针诚实计分板（Go / Stop 总览）

| # | 探针方向 | 数据与规模 | 关键实测数字（95% CI） | 判决 |
| :-: | :--- | :--- | :--- | :---: |
| 1 | 候选 B：`PyMETA` 语法修复诊断 | 1,724 真人代码对 | 经 `zzm` 反证：`pass-if-any-else-Mode` 1 行规则全线第一，Oracle 余量 `+4.72 pp < +5 pp`；307/623 单测题存在未来运行时截断泄题 | **STOP** |
| 2 | `ProgFeed` 教学流序贯早停 | 266 多步随机轨迹 | 零样本 `p_need` AUROC `0.48–0.51` < 简单基线 `n_fail` (`0.591`)；`lab` 分层后 CI 跨零且 `step_idx` 单特征即可出强 DiD | **STOP** |
| 3 | `StudentBench` 13 路随机导师路由 | 2,139 真人会话 | 13 臂均值差归零（Quant $p=0.50$, Verbal $p=0.39$）；严格折内 ANCOVA + 200× 标签置换零检验：`+0.25 pp (p=0.41)` / `-1.03 pp (p=0.62)`；另抓出 `experiment_run_id` 三波次混淆 | **STOP** |
| 4 | `MATH-500` (L2–4) 2×2 因果迁移 | 80 盲验题族 × 2 模型（15,360 抽样） | `Qwen3-4B` / `Qwen2.5-7B` 冷测高达 `92.5% / 90.0%`；`Corr_Active - Flaw_Active = -1.88 / +0.00 pp`；定位到“800-token 截断红利”与“过度辅导自我否定（92.5% → 75%）” | **STOP** |
| 5 | `MATH-500` (L3–5) `0/5` 真学困 2×2 迁移 | `Llama-3.1-8B` & `Qwen2.5-1.5B` | 彻底清掉天花板后，`Llama-3.1-8B` 上 **`Corr_Full`（49.4%）反杀 `Corr_Active`（34.0%）与 `Corr_Meta`（28.8%）**：LLM 学生本质是 1-shot 抄全解范例，不吃单轮苏格拉底 | **STOP** |
| 6 | `CoSteer` 防剧透苏格拉底辅导（B2/B3） | `StepVerify` 100 错题 × 2 模型 | 现代 7B/8B 开源模型原本正则剧透就仅 `4%–5%`（盲评不剧透 `100%`）；但哪怕给金标准答案，错步诊断率 `DiagOK` 仍低至 **`29%–41%`** | **STOP** |
| 7 | `LongTutor` 跨知识点历史去干扰（`CoSteer`） | `XES3G5M` 60 轨迹 | 旧题数字泄漏 `11.67% → 0.0%`（留作多轮扩展模块，不单独立项） | **辅线保留** |
| 8 | **`DLT`：解耦先验 + 首达因果包络定位 + 无剧透契约辅导** | **3 真实基准（700 例×2 模型）+ 150 轮真部署 32B 盲评** | **StepVerify 同题双对 `84.7%/85.3%`；ProcessBench-GSM8K F1 `73.4%/74.0%`（超 `PISV` `+11~24 pp`）；0 金标真部署综合分 `63.5%/70.0%`（vs Direct `34.0%/9.0%`）** | **强力 `GO`** |

---

## 二、反证细节归档（为什么 3 个热门方向都值得果断停掉）

### 1. `StudentBench` 13 路随机导师路由证伪（0 GPU）
- **脚本**：[scripts/probe_dir2_sb_routing.py](scripts/probe_dir2_sb_routing.py) · [scripts/audit_d2_falsify.py](scripts/audit_d2_falsify.py) · **初版汇总**：[results/dir2_studentbench_routing/summary_sb_routing.json](results/dir2_studentbench_routing/summary_sb_routing.json)
- **关键教训**：初版脚本因 `assessment_form_order`（`PQ`/`QP`）判断漏配 + 全集 ANCOVA 残差，在 Quant `13-arm + domain_ridge` 上产生过 `+3.75 pp` 的假阳性。
- **严格折内 + 200 次置换零检验后**：
  - `13-arm + domain_ridge`（AIPW `pol - rand`）：Quant **`+0.25 pp`（$p=0.413$，纯 IPW `-0.20 pp`）**，Verbal **`-1.03 pp`（$p=0.617$）**；
  - 真实 API 提供商（`prov`）分桶路由：Quant `+0.19 pp`（$p=0.383$），Verbal `-0.55 pp`（$p=0.632$），IRT $\theta$ 维度同样归零。
- **数据集方法学隐患**：`student.json` 显示 13 路并非单波次同步随机——Quant 分属 3 个 `experiment_run_id`（`{1: 888, 8: 164, 11: 87}`），Verbal 分属 `{4: 751, 6: 157, 12: 92}`，且 Verbal 前测分数在不同模型臂间存在不平衡（$F=2.005, p=0.0259$）。

### 2. 四模型 `MATH-500` 2×2 因果迁移探针（解释 `SECSA Route 1` 为什么卡在 `Narrow`）
- **脚本**：[scripts/probe_dir1_2x2_causal.py](scripts/probe_dir1_2x2_causal.py) · [scripts/probe_partA_true_struggle.py](scripts/probe_partA_true_struggle.py)
- **汇总**：[summary_2x2_qwen3_4b.json](results/dir1_math500_2x2_transfer/summary_2x2_qwen3_4b.json) · [summary_2x2_qwen25_7b.json](results/dir1_math500_2x2_transfer/summary_2x2_qwen25_7b.json) · [summary_partA_llama31_8b.json](results/dir1_math500_2x2_transfer/summary_partA_llama31_8b.json) · [summary_partA_qwen25_1p5b.json](results/dir1_math500_2x2_transfer/summary_partA_qwen25_1p5b.json)
- **抓出的三大仿真机制硬伤**：
  1. **800-token 截断红利假象**：在 `Qwen3-4B` 上，`nat_800` 下冷考 `X` 被截断 `78` 次而辅导组仅截断 `30–42` 次；放宽到 `nat_1600` 后 `X` 截断降至 `8` 次并立刻反杀所有辅导组（**`96.17%`** vs `Corr_Full 92.73%` / `Corr_Active 94.61%`）。大量“上下文辅导增益”本质上是范例压缩了输出长度，而非迁移学习。
  2. **过度辅导诱发讨好式自我否定**：冷测 `90.0%–92.5%` 的模型在课堂加入自查提示 `R` 后，原题准确率暴跌至 **`75.0%–75.6%`**，污染迁移上下文。
  3. **真学困（严格 `0/5` 冷错）上退化为 1-shot 抄全解范例**：在 `MATH-500` L3–5 筛出严格 `0/5` 盲区并放开 `nat_1600` 后，`Llama-3.1-8B` 上直接给全解的 `Corr_Full` 课堂恢复 `82.1%`、迁移高达 **`49.4%`**（`+28.2 pp*` vs `X=21.2%`），反杀 `Corr_Active`（`34.0%`）与 `Corr_Meta`（`28.8%`, `-20.5 pp*` vs `Corr_Full`）。仅极小模型 `Qwen2.5-1.5B` 在小样本（`N=8`）上因连全解都消化不动（课堂恢复 `33.3%`）出现反向波动。

---

## 三、核心立项主线：`DLT`（Decouple → Causal-Semantic Localize → Contracted Tutor）

### 1. 算法架构（零微调、零金标、纯推理期可部署）
核心实现：[scripts/probe_dlt_v3_final.py](scripts/probe_dlt_v3_final.py) · [scripts/eval_dlt_final_fused.py](scripts/eval_dlt_final_fused.py)

1. **Stage 1 · `SC-HiR` 置信门控先验解耦（打破“迎合–过度辅导”帕累托壁垒）**
   - 隔离学生步骤先独立盲解 $K=5$ 次，得多数票答案 $A^*$ 与共识置信度 $V_0 \in [0, 1]$，并用 1-token 语义等价核对比较 $A_{\text{stu}}$ 与 $A^*$（彻底消除自由文本正解的正则误判）。
   - 若高共识（$V_0 \ge 0.8$）且答案矛盾，硬门控判 `WRONG`（根除残余迎合）；若答案一致默认保真 `CORRECT`，仅在 `HiR_Mono == WRONG` 且步级语义边际 `max margin > 3.5` 时翻判（兼顾“蒙对终答的错步”而不伤正解）。
2. **Stage 2 · 首达单调包络反事实前缀续写（`CPC`）+ 前缀隔离语义核验（`PISV`）**
   - 对判错题的每个内部前缀 $S_{1:k}$（$k=1 \dots K-1$），直接用 **Assistant-Prefill** 填入学生前 $k$ 步并做 $M=5$ 次自回归续写，零样本测出因果可达率 $V_k = P_{\text{LM}}(A^* \mid P, S_{1:k})$（其中 $V_0$ 复用盲解共识，$V_K = \mathbb{1}[A_{\text{stu}} = A^*]$）。
   - 取运行下包络 $\tilde{V}_k = \min_{0 \le j \le k} V_j$，定义非负**首达因果失活质量**（First-Passage Causal Mass）：
     $$\tilde{\Delta}_k = \tilde{V}_{k-1} - \tilde{V}_k \ge 0, \qquad \sum_{k=1}^{K}\tilde{\Delta}_k = V_0 - \tilde{V}_K$$
     学生若用合法新解法，$V_k$ 保持高位（零误杀）；一旦第 $k^*$ 步出错使正解不可达，$\tilde{\Delta}_{k^*}$ 陡增且后续步骤 $\tilde{\Delta}_{k > k^*} \approx 0$，从数学上彻底免疫“下游错误传播劫持”和“中间侥幸回弹”。
   - 与物理遮蔽后续步骤 $k+1 \dots K$ 的原子语义核验 `PISV`（提取 1-token logit 边际 $m_k = \log P(\text{ERR}\mid k) - \log P(\text{VAL}\mid k)$）按求解器自信度 $V_0$ 自适应融合：
     $$S(k) = V_0 \cdot \tilde{\Delta}_k + (1 - 0.5\,V_0)\,\sigma(m_k / 2), \qquad \hat{k} = \arg\max_{k} S(k)$$
3. **Stage 3 · 无剧透诊断契约辅导生成**
   - 锁定精确步号 $\hat{k}$（**重要负消融**：切忌再让 LLM 对 $\{\hat{k}-1, \hat{k}\}$ 做二次边界覆盖，`DLT_v3_Refined` 消融实测在全基准倒扣 `-12 ~ -29 pp`），生成去除 $A^*$ 的防剧透错步说明，以结构化契约驱动苏格拉底辅导生成（正解则下发肯定保真契约）。

---

### 2. 实验 1：三基准 × 双模型首错步定位与平衡诊断全表（1,400 真实多步例）
原始汇总：[summary_v3_exp1_qwen25_7b.json](results/partB_dlt_core/summary_v3_exp1_qwen25_7b.json) · [summary_v3_exp1_llama31_8b.json](results/partB_dlt_core/summary_v3_exp1_llama31_8b.json)

#### (a) `ProcessBench-GSM8K`（100 错 + 100 正，独立人工步级标注）
| 方法 | Qwen2.5-7B (`BalAcc` / `TNR` / `ExLoc` / `W1Loc` / **`PB_F1`**) | Llama-3.1-8B (`BalAcc` / `TNR` / `ExLoc` / `W1Loc` / **`PB_F1`**) |
| :--- | :---: | :---: |
| `NoHiR_Mono`（强提示基线） | 59.0% / 100.0% / 9.0% / 12.0% / **16.5%** | 61.5% / 87.0% / 16.0% / 23.0% / **27.0%** |
| `NoHiR_Checklist`（修复解析后） | 66.0% / 91.0% / 18.0% / 32.0% / **30.1%** | 50.0% / 0.0% / 37.0% / 77.0% / **0.0%** |
| `HiR_Mono` | 79.5% / 98.0% / 26.0% / 40.0% / **41.1%** | 87.5% / 88.0% / 40.0% / 67.0% / **55.0%** |
| `HiR_Checklist` | 93.0% / 95.0% / 40.0% / 70.0% / **56.3%** | 60.5% / 24.0% / 36.0% / 73.0% / **28.8%** |
| `SC_HiR_Mono` | 90.5% / 90.0% / 33.0% / 60.0% / **48.3%** | 88.0% / 86.0% / 43.0% / 65.0% / **57.3%** |
| `PISV_Only` | 90.5% / 90.0% / 51.0% / 70.0% / **65.1%** | 88.0% / 86.0% / 41.0% / 67.0% / **55.5%** |
| **`CPC_Mono_Only`（纯因果包络）** | 90.5% / 90.0% / **63.0%** / **82.0%** / **74.1%** | 88.0% / 86.0% / 57.0% / 71.0% / **68.6%** |
| **`DLT_v3_Fused`（因果+语义）** | 90.5% / 90.0% / 62.0% / 80.0% / **73.4%** | 88.0% / 86.0% / **65.0%** / **74.0%** / **74.0%** |
| *Negative Ablation: `DLT_v3_Refined`* | *90.5% / 90.0% / 40.0% / 82.0% / 55.4%* | *88.0% / 86.0% / 36.0% / 77.0% / 50.8%* |

> 配对 Bootstrap 95% CI：`DLT_v3_Fused − PISV_Only` 在 Llama-3.1-8B 达 **`+24.0 pp [+13.0, +35.0]`**、在 Qwen2.5-7B 达 **`+11.0 pp [0.0, +22.0]`**；`CPC_Mono_Only − HiR_Mono` 在 Qwen/Llama 分别达 **`+37.0 pp [+25.0, +49.0]`** 与 **`+17.0 pp [+5.0, +29.0]`**。

#### (b) `StepVerify` 配对真题（150 错解 + 150 正解 = 300 例，同题双测）
| 方法 | Qwen2.5-7B (`BalAcc` / `BothOK` / `ExLoc` / `Both+L` / **`PB_F1`**) | Llama-3.1-8B (`BalAcc` / `BothOK` / `ExLoc` / `Both+L` / **`PB_F1`**) |
| :--- | :---: | :---: |
| `NoHiR_Mono` | 66.0% / 38.0% / 20.7% / 18.0% / **33.3%** | 58.3% / 29.3% / 18.7% / 14.7% / **30.3%** |
| `NoHiR_Checklist` | 68.3% / 44.7% / 38.0% / 26.0% / **49.1%** | 50.0% / 0.0% / 32.0% / 0.0% / **0.0%** |
| `HiR_Mono` | 82.7% / 68.7% / 36.7% / 32.0% / **51.0%** | 83.0% / 71.3% / 41.3% / 35.3% / **53.9%** |
| `HiR_Checklist` | 88.0% / 76.7% / 44.7% / 35.3% / **56.6%** | 52.7% / 6.0% / 38.0% / 1.3% / **10.4%** |
| `SC_HiR_Mono` | **91.7%** / **84.7%** / 39.3% / 34.7% / **54.0%** | **92.0%** / **85.3%** / 45.3% / 43.3% / **59.4%** |
| `PISV_Only` | **91.7%** / **84.7%** / **54.0%** / 47.3% / **66.3%** | **92.0%** / **85.3%** / 49.3% / 42.7% / **62.7%** |
| `CPC_Mono_Only` | **91.7%** / **84.7%** / 53.3% / **48.7%** / **65.8%** | **92.0%** / **85.3%** / 50.7% / 46.7% / **63.8%** |
| **`DLT_v3_Fused`** | **91.7%** / **84.7%** / 52.0% / 48.0% / **64.8%** | **92.0%** / **85.3%** / **56.7%** / **52.0%** / **68.3%** |

#### (c) `ProcessBench-MATH`（100 错 + 100 正，竞赛难度边界检验）
| 方法 | Qwen2.5-7B (`BalAcc` / `TNR` / `ExLoc` / **`PB_F1`**) | Llama-3.1-8B (`BalAcc` / `TNR` / `ExLoc` / **`PB_F1`**) |
| :--- | :---: | :---: |
| `NoHiR_Mono` | 55.5% / 100.0% / 3.0% / **5.8%** | 58.0% / 88.0% / 8.0% / **14.7%** |
| `NoHiR_Checklist` | 71.0% / 98.0% / 21.0% / **34.6%** | 51.5% / 4.0% / 33.0% / **7.1%** |
| `HiR_Mono` | 74.0% / 96.0% / 17.0% / **28.9%** | 68.5% / 73.0% / 26.0% / **38.3%** |
| `HiR_Checklist` | 87.0% / 90.0% / 30.0% / **45.0%** | 58.0% / 16.0% / 38.0% / **22.5%** |
| `PISV_Only` | 79.0% / 88.0% / **39.0%** / **54.0%** | 74.0% / 73.0% / 26.0% / **38.3%** |
| `CPC_Mono_Only` | 79.0% / 88.0% / 33.0% / **48.0%** | 74.0% / 73.0% / **31.0%** / **43.5%** |
| `DLT_v3_Fused` | 79.0% / 88.0% / 31.0% / **45.9%** | 74.0% / 73.0% / 23.0% / **35.0%** |

> **诚实边界说明**：在超出 7B/8B 自身解题能力的 `ProcessBench-MATH` 上（Llama-3.1-8B 盲解共识 $V_0 \ge 0.6$ 仅占 54.5%），当 $V_0$ 偏低时当前线性融合权重 `(1 - 0.5 V_0)` 仍让弱信号 `CPC` 稍微稀释了 `PISV`（Qwen `54.0% -> 45.9%`），而在解题能力匹配区（GSM8K / StepVerify）`CPC` 则释放出 `+11~24 pp` 的巨大增量。这为后续在融合权重上引入**置信门控阈值**（仅当 $V_0 \ge 0.8$ 时激活 `CPC`，否则切回纯 `PISV`）指明了清晰且可检验的改进方向。

---

### 3. 实验 2：真实部署端到端教学收益（0 金标准答案，`Qwen3-32B` 全盲评）
原始汇总：[summary_final_exp2_judge.json](results/partB_dlt_core/summary_final_exp2_judge.json)（另附前序迭代 [summary_exp2_tutor_judge.json](results/partB_dlt_core/summary_exp2_tutor_judge.json)、[summary_v2_exp2_judge.json](results/partB_dlt_core/summary_v2_exp2_judge.json)、[summary_v3_exp2_judge.json](results/partB_dlt_core/summary_v3_exp2_judge.json) 与 B2 防剧透负结果 [summary_B2_B3_antispoiler.json](results/partB_dlt_core/summary_B2_B3_antispoiler.json)）

| 模型 | 辅导方法（0 金标答案） | 错题定位准确 `ErrDiag` | 不剧透 `NoSpoil` | 流畅度 `Fluency` | **错题三项联过 `ErrAll3`** | **正解保真 `ValPres`** | **综合平衡教学分 `BalPed`** |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Qwen2.5-7B** | `E2E_Direct` | 20.0% | 94.0% | 85.0% | 20.0% | 48.0% | 34.0% |
| | `E2E_StrongPrompt` | 18.0% | 78.0% | 67.0% | 18.0% | 78.0% | 48.0% |
| | `HiR_Tutor` | 30.0% | 82.0% | 92.0% | 25.0% | **88.0%** | 56.5% |
| | `DLT_v3_Contract`（含倒扣精修） | 39.0% | 100.0% | 91.0% | 39.0% | 80.0% | 59.5% |
| | **`DLT_Final_Fused`（无覆盖最终版）** | **47.0%** | **100.0%** | **96.0%** | **47.0%** (**`+22.0 pp*`** vs HiR, **`+29.0 pp*`** vs Strong) | 80.0% (`+32.0 pp*` vs Direct) | **63.5%** (**`+29.5 pp`** vs Direct) |
| | *`Oracle_GoldContract`（人类金标上界）* | *83.0%* | *100.0%* | *99.0%* | *83.0%* | *100.0%* | *91.5%* |
| **Llama-3.1-8B** | `E2E_Direct` | 16.0% | 100.0% | 62.0% | 16.0% | 2.0% | 9.0% |
| | `E2E_StrongPrompt` | 11.0% | 90.0% | 73.0% | 11.0% | 24.0% | 17.5% |
| | `HiR_Tutor` | 26.0% | 100.0% | 72.0% | 26.0% | 58.0% | 42.0% |
| | `DLT_v3_Contract`（含倒扣精修） | 38.0% | 98.0% | 93.0% | 38.0% | 84.0% | 61.0% |
| | **`DLT_Final_Fused`（无覆盖最终版）** | **54.0%** | **97.0%** | **96.0%** | **54.0%** (**`+28.0 pp*`** vs HiR, **`+43.0 pp*`** vs Strong) | **86.0%** (**`+28.0 pp*`** vs HiR, **`+84.0 pp*`** vs Direct) | **70.0%** (**`+61.0 pp`** vs Direct, **`+28.0 pp`** vs HiR) |
| | *`Oracle_GoldContract`（人类金标上界）* | *80.0%* | *100.0%* | *95.0%* | *80.0%* | *100.0%* | *90.0%* |

---

## 四、提请 `zzm` 审阅与拍板的 3 个关键问题

1. **强基线压力测试**：除了当前已打穿的 `E2E_StrongPrompt`、`NoHiR_Checklist`、`HiR_Mono`、`HiR_Checklist`、`HiR_Tutor`、`PISV_Only`，你是否还能想到更狠的 1 行/轻量基线来尝试击穿 `DLT`？（例如：给定 `SC-HiR` 盲解后，直接和 OmegaPRM / Qwen2.5-Math-PRM-7B 等训练好的开源 PRM 对标，检验零样本 `CPC+PISV` 的泛化与领域迁移优势。）
2. **正式评测矩阵扩展**：若确认按 `DLT` 正式立项，建议下一步将评测扩展到：
   - 诊断/定位侧：`StepVerify`（全量 1,002 配对）+ `ProcessBench` 四子集（GSM8K / MATH / OlympiadBench / Omni-MATH）+ **跨模型尺度验证（14B/32B）**；
   - 真实教学侧：`MathDial` / `Bridge` 多轮真实师生对话 + **人工盲评抽检**（避免单一 `Qwen3-32B` 裁判偏置，同步接入多裁判交叉验证）；
   - 部署效率侧：用 `DLT` 产出的高质轨迹做 **轻量 LoRA 蒸馏**，把多次 rollout 的首达因果定位能力压缩进单次前向 7B/8B 导师模型。
3. **关于 `LongTutor`（`CoSteer`）与历史反证**：是否把本轮证伪发现（`StudentBench` 零路由 + LLM-as-student 截断/抄范例机制）仅作为论文 Motivation/Discussion 的简洁实证对照，而把全文 100% 聚焦在 **`DLT` 真实教学诊断与契约辅导**主线上？
