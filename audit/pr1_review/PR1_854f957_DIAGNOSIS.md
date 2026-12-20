# PR #1 (`854f957`) 诊断意见与审查清单

- **审计对象**：[`3O0O/AITutor` PR #1 @ `854f9573295c730ae401cdac29d926bd5304de7f`](https://github.com/3O0O/AITutor/tree/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes)（对比 `903ffd6` 与 `main` `53b003b`）
- **日期**：2026-12-20
- **评审结论**：**Merge = `REQUEST CHANGES`；科研推进 = 暂停 14B/32B 扩展与蒸馏，DLT 降级为小模型定位探索**
- **完整英文法医审计报告与汇总数据**：[DLT_AUDIT_REPORT.md](DLT_AUDIT_REPORT.md) · [dlt_controls.json](dlt_controls.json) · [flash_gate_metrics.json](flash_gate_metrics.json)

以下脚本与报告路径均相对于 [`audit/synergy_probes/`](https://github.com/3O0O/AITutor/tree/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes)（commit `854f957`）。

---

## 一、Merge 阻断项（P0，合并前必须修复）

1. **真实学生事件未脱敏**：[`scripts/probe3b_longtutor_costeer.py:62`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe3b_longtutor_costeer.py#L62) 注释仍包含来自真实数据集的假名学生事件记录；需替换为虚构占位字段。
2. **学生代码执行沙箱不安全**：[`scripts/probe3a_pymeta_sandbox.py:231-255`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe3a_pymeta_sandbox.py#L231-L255) 使用 `--ro-bind / /` 暴露宿主机根目录，且在缺少 `bwrap` 时直接回退到宿主机 Python 执行；需移除该执行路径，或替换为 fail-closed 最小运行时 + seccomp + 启动期隔离自检。
3. **离线校验覆盖不全与重跑输出泄漏**：
   - [`verify_public.py`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/verify_public.py) 仅读取 `15/26` 个 JSON（跳过 ProgFeed、B1、v1/v2 Exp1 & Exp2、v3 judge），第 27 行硬编码 PyMETA 结果；第 46–47 行选取的 HiR 变体输出 Qwen `11.72 / 81.25`，与 [`README.md:88`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/README.md#L88) 展示的 `13.28 / 88.28` 不一致；校验依赖 `assert`（`python -O` 下失效），且未核验负向 valid 对比与完整表格字段。需改用显式异常与完整表-字段映射，并同步修正 `README.md` 清单与 STOP 方向计数。
   - [`scripts/probe_partB_hir_costeer.py:465-479`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_partB_hir_costeer.py#L465-L479)、[`scripts/probe_dlt_v3_final.py:568-646`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L568-L646)、[`scripts/eval_dlt_final_fused.py:88-91`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/eval_dlt_final_fused.py#L88-L91) 重跑会在仓库路径写出逐条原始输出；需强制写入仓库外目录并在校验中禁止原始逐条文件入库，补充数据集版本与模型 checkpoint/license 哈希回执。

---

## 二、数据构造缺陷与捷径（StepVerify & 跨集重叠）

4. **StepVerify 配对有效性的 100.00% 零数学格式捷径**：
   - [`scripts/probe_dlt_v2_cpc.py:54-59, 179-207`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v2_cpc.py#L54-L59) 保留错误侧以纯数字答案结尾的步骤列表，而有效侧由生成散文重新分段。
   - 仅检查最后一步的规则 `re.fullmatch(r"[-+]?\d+(?:[.,]\d+)*", steps[-1].strip()) is not None`（不读取题干、另一侧、金标答案与错步索引）在完整 StepVerify 上命中 **`1,002/1,002`（100.00% BothOK / BalAcc）**，在重建的 PR 150 对上命中 **`150/150`**，在渲染后的完整 prompt 上命中 **`2,004/2,004`**（在 ProcessBench 上触发 0 次，BalAcc 50%）。
   - 仅删末行也无法修复：150 个错误样本共 `888` 步（步均长中位数 `59.0` 字符），有效样本共 `544` 步（`108.3` 字符）；在剔除全部评测题干后的 687 对上拟合的 2 特征（步数 + 步均长）逻辑回归，在 PR 150 对上达到 **`127/150` BothOK（84.67%）/ `91.67%` BalAcc**（按归一化题干 5 折 OOF 为 `793/1,002`）。
   - 需撤回“StepVerify 配对有效性证明数学诊断能力”的主结论；同时按原始论文（EMNLP 2024 *Stepwise Verification*, §§3–4）准确标注其来源为“模型生成错误链 + 改写参考解”。
5. **样本重复、金标冲突与跨集题干重叠**：
   - 1,002 条 StepVerify 仅对应 `612` 个归一化题干；PR 选出的 150 对仅含 `138` 个不同错误输入，其中 **6 组完全相同的输入（13 行）拥有互相冲突的金标首错步**（输入确定性规则的经验 ExLoc 上限为 `144/150`）。
   - Exp 2 的 100 条错误仅含 `96` 个不同题干；选出的 StepVerify 与 ProcessBench-GSM8K 之间存在 **`11` 个重叠归一化题干**。所有划分与 bootstrap 需按归一化题干聚类去重（详见 [dlt_controls.json](dlt_controls.json)）。

---

## 三、Day-1 前沿饱和门（`deepseek-flash`，60/60 独立请求，费用 CN¥0.224558）

6. **廉价模型单次直出已打穿有效性并在 MATH 上大幅反超 37 序列 DLT**：
   - 使用 PR v3 原版 `NoHiR_Mono` prompt（[`scripts/probe_dlt_v3_final.py:81-91`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L81-L91)）、正常开启 thinking（`max_tokens=16384`，0 截断，0 重试，严格终端格式校验 60/60 通过），汇总见 [flash_gate_metrics.json](flash_gate_metrics.json)：
     - **StepVerify（15 错 + 15 对）**：Err `14/15`、Val `15/15`、BalAcc **`96.67%`**、BothOK **`93.33%`**（Wilson 95% CI `70.18–98.81%`）、ExLoc `8/15`、Within-1 `12/15`、PB F1 `69.57%`。
     - **ProcessBench-GSM8K（5 错 + 5 对）**：Err `5/5`、Val `5/5`、BalAcc **`100.00%`**、ExLoc `3/5`、PB F1 **`75.00%`**。
     - **ProcessBench-MATH（10 错 + 10 对）**：Err `9/10`、Val `9/10`、BalAcc **`90.00%`**、ExLoc `8/10`、PB F1 **`84.71%`**（单次调用超过 37 序列 7B/8B DLT 的 `45.85% / 34.98%`）。
   - 有效性识别在 ~CN¥0.0037/次即已高位饱和；尚待检验的窄问题是固定低算力预算下的小模型精确首错定位。

---

## 四、算力不对等、融合增量微弱、指标切换与消融混杂

7. **严重算力不对等与缺失强基线**：
   - 在 `K=5` 且全链路触发时：`NoHiR_Mono` 为 `1` 序列（上限 `320` tok）、`HiR_Mono` 为 `2`（`1,088`）、`E2E_Direct/Strong` 为 `1`（`200`）、`HiR_Tutor` 为 `6`（`4,040`），而 **`DLT_v3_Fused` 为 `37` 序列（上限 `15,159` tok），`DLT_Final_Fused` 冷启动为 `39` 序列（`15,469` tok）**。仓库未提交各臂实际 token/prefill/延迟台账。
   - 缺少同等 token/延迟预算的同底座基线（多数投票 critic、多次校验聚合、Best-of-N）以及在完全相同输入切片上复跑的训练式验证器（如 `Qwen2.5-Math-PRM-7B`）。
8. **融合增量微弱与报告指标切换**：
   - 在每模型 350 个错误样本上，PISV / CPC / Fused 精确命中数分别为 Qwen `171 / 176 / 171`、Llama `141 / 164 / 173`；描述性 **`Fused − CPC = +4/700`（`+0.57 pp`）**，Fused 仅在 `2/6` 个模型×数据集单元的 PB F1 上同时超过两分量。
   - 6 个 `Fused − PISV` ExLoc 95% CI 中仅 **1/6 严格为正**（Llama GSM8K `+24 [13, 35]`）；Qwen GSM8K `[0, 22]` 触零；**Qwen MATH 显著为负（`−8 [−15, −1]`，F1 `−8.20 pp`）**；Llama MATH `−3 [−11, 5]`（F1 `−3.36 pp`）；Qwen StepVerify `−2 [−12, 7.33]`；Llama StepVerify `+7.33 [−2, 17.33]`。
   - [`DLT_REVIEW_REPORT.md:8-11, 26, 66, 86, 111`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/DLT_REVIEW_REPORT.md#L8-L11) 存在指标切换：GSM8K 的 `+11/+24` 属于 ExLoc（PB F1 增量为 `+8.31/+18.51`）；Qwen GSM8K 最高 F1 `74.12` 来自 `CPC_Mono_Only`（`DLT_v3_Fused` 为 `73.42`）；`+37/+17` 属于 CPC-only 相对 HiR 的 ExLoc；Llama MATH `54.5%` 仅在终端日志（`v3:78`）而不在 JSON 中。
9. **消融变量未解耦**：
   - `SC_HiR_Mono`、`PISV_Only`、`CPC_Mono_Only`、`Fused`、`Refined` 共享完全相同的上游二分类门控（[`scripts/probe_dlt_v3_final.py:148-175, 217-270`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L148-L175)），且该门控本身已使用 `max(PISV margin)`；有效性提升（BothOK）全部来自上游门控。
   - [`scripts/probe_dlt_v3_final.py:320-358`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L320-L358) 中，PISV 优先取“首个解析为错的步骤”，Fused 在无 CPC 时改取最大语义分，CPC-only 在无 rollout 资格时回退到 PISV；对比 Fused 与 PISV 时同时改变了评分函数与选择规则。需冻结同一门控并在相同候选上分别对比 max-margin、相邻差分、running-min 差分与融合分。

---

## 五、数学定义与代码实现 Bug

10. **Running-minimum 递减的数学性质与数值 Bug（[`scripts/probe_dlt_v3_final.py:333-358`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L333-L358)）**：
    - `d_k = B_{k-1} - B_k` 给出的是裂项恒等式，既无法识别因果效应，也无法保证定位首错：对曲线 `[1, 0.8, 0.8, 0]`，即使步 1 已出错仍会选中步 3；在 `n=5, p=0.4` 下每个前缀有 `0.6^5 = 7.776%` 的概率偶然 roll 出 `0`，直接归零后续所有信号。
    - `v3:339-342` 使用浮点减法，对 `[0.6, 0.4, 0.2, 0]`（数学上三步跌幅相等）会因浮点精度误差选到步 2 而破坏最早步平局规则；需改用整数五分计数（`0..5`）。
    - 准确表述应为“自解可恢复率的新低最大跌幅”，避免“因果定位”表述。
11. **重复题干参考解错位 Bug（[`scripts/probe_dlt_v3_final.py:532-540`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L532-L540) vs [`571-587`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L571-L587)）**：
    - 求解阶段按题干文本建字典（重复题干覆盖为最后一个位置），Exp 2 读取阶段按原始行号索引；在重建数据上导致 **`10/100` 个错误轮次和 `7/50` 个有效轮次**拼接到不同位置采样的参考解。需按唯一题干生成并全程按同一主键关联。
12. **解析与防剧透缺陷**：
    - [`scripts/probe_dlt_v3_final.py:213`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v3_final.py#L213) 中非结构化 `"INVALID"` 包含子串 `"VALID"`；
    - [`scripts/probe_dlt_v2_cpc.py:66-163, 237-290`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v2_cpc.py#L66-L163) 会将裸 `1/2` 解析为 `2`、`#1/2` 解析为 `1`，并将无法识别的 verdict 默认判为 `CORRECT`，且 within-1 指标缺少步号范围边界校验；
    - [`scripts/probe_dlt_v2_cpc.py:320-326`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/probe_dlt_v2_cpc.py#L320-L326) 的数字防剧透正则放过单位数、标点邻接形式及等价表达式；
    - [`scripts/eval_dlt_final_fused.py:148-164`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/eval_dlt_final_fused.py#L148-L164) 贪婪提取 JSON，将解析失败转成 `0`，并用 `bool()` 把字符串 `"false"` / `"0"` 转成 `True`。需改为严格类型解析并单列解析失败与弃权率。

---

## 六、验证集复用与 Exp 2 评审偏差

13. **同一评测切片上的多轮开发迭代（Dev-on-Test）**：
    - `B1 → v1 → v2 → v3 → Final`（[`scripts/eval_dlt_final_fused.py:1-6, 22-90`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/eval_dlt_final_fused.py#L1-L6)）在复用的 StepVerify 150 对 + GSM8K 200 + MATH 200 + Exp 2 100 切片上反复调整阈值（`0.8/0.6/0.4`）、margin（`0.5/3.5`）、rollout 数（`3→5`）、running-min 融合和撤回 refinement（共暴露 `140` 个单元、`174` 组对比），缺少全新未触碰的留出测试集。报告中新提出的“按 `0.8` 门控 CPC 以修复 MATH”也需在独立验证集上检验。
    - 固定 `NoHiR_Mono` prompt 在 v2→v3 间亦出现波动（如 Qwen MATH ExLoc `6→3`，Llama GSM8K BalAcc `65→61.5`）；需锁定数据/ID/模型权重/seed 并报告复跑方差。
14. **Exp 2 单评审耦合、回测漂移与无真实学习收益**：
    - [`scripts/eval_dlt_final_fused.py:96-196`](https://github.com/3O0O/AITutor/blob/854f9573295c730ae401cdac29d926bd5304de7f/audit/synergy_probes/scripts/eval_dlt_final_fused.py#L96-L196) 仅由单个 `Qwen3-32B` 评审（可见真值标签、金标答案、错步与错误描述），且评审定位准则直接奖励 DLT 契约强制输出的格式（`11/12` 行满足 `ErrDiag == ErrAll3`）；重跑复用缓存回复时出现评审分漂移（Qwen HiR `26→25`、Refined `40→39`）。
    - Qwen 有效保留率 `ValPres` 从 `44/50` 降至 `40/50`（`−8 pp`，报告 CI `[−16, −2]`，精确双侧 McNemar `p ≥ 0.125`），大概率源于上游门控误判 `WRONG` 触发纠错契约；需公开 `gate × 真值 × judge × parse` 联表，补充盲评人工校验与多评审一致性。
    - 当前均为单轮离线回复评分，尚无真实学习者交互或后测结果，需将 Exp 2 明确标注为“金标知情离线评审实验”。

---

## 七、2025–2026 先前工作撞车与引用修正

15. **方法组件撞车（截至 2026-12-20 文献核查）**：
    - **前缀 rollout + 消除回弹**：*Math-Shepherd* (ACL 2024)、*OmegaPRM* (2024)、*Rewarding Progress* (ICLR 2025)、***GenPRM* (`arXiv:2504.00891`, §§3.2.2, 4.4, Eq. 10 — 已比较相邻 MC 值并在首次归零后将后续置零)**、*DuaShepherd* (`2506.17533`)、*PURE* (NeurIPS 2025)。
    - **免训练测试时定位与强 PRM 基准线**：*Temporal Consistency* (EMNLP Findings 2025 — 免训练重复验证 + 多数投票/辩论基线)、*ProcessBench* (ACL 2025, App. F Table 5 — 8 采样多数投票 critic)、***Qwen2.5-Math-PRM-7B*（完整 ProcessBench `82.4 / 77.6` F1）**、***TIPS* (`2609.36641`，训练 4B 思考模型平均 ProcessBench F1 `85.2`）**。
    - **验证→定位→辅导流水线**：***Stepwise Verification and Remediation* (EMNLP 2024, §§3–4)** 已实现参考解引导的逐步验证→首错定位→辅导回复生成；其余重叠见 *Bridge* (NAACL 2024)、*SocraticLM* (NeurIPS 2024)、*MathTutorBench* (EMNLP 2025)、*TutorRL* (`2505.15607`)、*ScaffoldLM* (ACL 2026)、*Preregistered Judge Audit* (`2607.28128`)、*Scaffolded Error Correction* (`2611.20061`)。
    - **引用核对**：当前可查的 `HiR` 论文（`2026.findings-emnlp.1927`）研究的是长对话 QA 分层记忆，需明确说明当前参考解门控的准确出处；`MiP-PRM` 未检索到唯一可核验的原始文献，暂勿引用。

---

## 八、若继续保留 DLT（仅限小模型固定算力定位方向）的单一前瞻门控

在**全新、按题干严格去重、正负样本格式完全统一**（且首错边界独立复核）的切片上，固定同一套上游参考解/门控与**实测等 token/延迟预算**，将冻结后的 `Fused` 与：① max-margin PISV、② 原始差分与 running-min CPC、③ 等预算多数投票独立 critic、④ 在外部校准阈值的 `Qwen2.5-Math-PRM-7B` 做同题头对头对比；按题干聚类 bootstrap，要求每个声称底座上相对最强同预算基线均满足 **`ExLoc ≥ +5 pp`、配对 95% CI 下界 > 0、且 `ValPres` 无退化**。未通过则直接停止，通过前暂停 14B/32B 扩展、Exp 2 辅导与 LoRA 蒸馏。
