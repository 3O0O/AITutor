# AI Tutor · V7 全规模评估与 V6.1 三对象教学控制

**[从协作者方法指南开始](COLLABORATOR_METHOD_GUIDE_V6_1.md)**。导师每轮先判断学生缺什么，再决定该补一条常识、确认学生已经得到的结论，还是留出关键一步让学生自己推。V7 主方法为 `V6_1_Uniform`。复现 V6.1 开发实验时选 `--policy Bo5_Native`，历史默认值 `V6_1` 对应机制扩展 V6.1-Full。

开发盲评中，Uniform 在 32 个真实课堂切点通过 28 个，Vanilla-Bo5 通过 23 个。两者在 16 道多轮题上的独立里程碑占比同为 52.60%。复核答案提取漏判后，Uniform 的遮蔽迁移准确率高 7.81 个百分点。这些数字来自开发集。

V7 第一阶段已启动在线生成。Track A 使用 320 个题族，嵌套 160、100 和 40 题子集。Track B 经筛选保留 151 个独立 Eedi 问题及另两组各 16 个场景。项目方会在两位数学审阅者独立核验里程碑表后开放 IW 盲评与结果分析。协作者可先按下表完成四卡环境预检，正式盲评使用项目方分批提供的匿名包。

| 要做的事 | 入口 |
|---|---|
| 运行 V7、核对分片和盲评流程 | [V7 全规模评估说明](v7_full_eval/README.md) · [分片注册表](v7_full_eval/registry/v3_shard_registry.json) · [完整提示词](v7_full_eval/rendered_prompts_v7.md) |
| 使用四卡昇腾 910B 协作 | [V7 协作操作手册](v7_full_eval/COLLABORATOR_910B_RUNBOOK_V7.md) · [预检与盲评脚本](v7_full_eval/collaborator_910b_v7.py) |
| 看懂三对象边界、五阶段流程与实验读数 | [方法指南](COLLABORATOR_METHOD_GUIDE_V6_1.md) · [交接与待办](HANDOFF_2026_12_31.md) |
| 复现 V6.1 开发实验、读生成和选择逻辑 | [运行说明](v6_closed_loop/README.md) · [策略源码](v6_closed_loop/policies_v6.py) · [测试](v6_closed_loop/tests/) |
| 核对模型收到的消息 | [V6.1 完整提示词](v6_closed_loop/rendered_prompts_v6.md) · [Vanilla-Bo5 对照](v6_closed_loop/rendered_prompts_vanilla_bo5.md) |
| 查开发复核和盲评结果 | [Step 1](v6_closed_loop/step1_report_v61.md) · [课堂 32](v6_closed_loop/reports/step2_track_b_eedi32_scoreboard.md) · [Eduardo 八题](v6_closed_loop/reports/step2_track_a_edu8_scoreboard.md) · [Qwen 八题](v6_closed_loop/reports/step2_track_a_qwen8_scoreboard.md) |
| 查与已有工作的区别 | [70 篇文献审计](ccfa-workfiles/literature/pedagogical-closed-loop-audit/novelty_and_collision_audit.md) · [10 篇同行实验设计](ccfa-workfiles/experiments/full-scale-protocol/peer_verbatim_experiment_design.md) |
| 复查正式规模、消融、盲评和双卡加速 | [V3 全量实验定稿](docs/handoff_2026-12-31/03_FINAL_LOCKED_PLAN_V3_pyramid_320_160_100_and_acceleration.md) |

---

以下按原样保留早期工程验收和研究归档。各节的状态与运行条件对应当时版本。

# AI Tutor · Engineering Qualification — Day 0

**Phase 0 · 2026-12-23 · Protocol 1.2 · Public contract 1.1**

The collaborator release qualifies the environment, tokenizer, inference path and synthetic interfaces. Real study execution is on hold. Start with the [910B guide](validation_story3/README_COLLABORATOR_910B.md) and the [Wave-2 review (§10)](validation_story3/reports/OVERNIGHT_REPORT_20261223.md). Historical protocols below describe earlier plans.

## Versioned Readiness Matrix

| Version | Scope | Decision | Evidence required |
|---|---|---|---|
| Phase 0 | Synthetic tests, companion validation and offline reader checks | **GO today** | Clean checkout, exact schemas, synthetic fixture receipts |
| Phase 0 | Day-0 environment, tokenizer and NPU diagnostics | **GO today** | Per-subsystem receipt. Unrun checks stay UNVERIFIED |
| Phase 0 | Native or service preflight on synthetic prompts | **GO today** | Native single vs batch agreement or 70 valid service responses |
| Phase 2A | Real D1, D2, D3, prelocation and blind-judge jobs | **HOLD / GATED** | NPU backend and isolation, authenticated version-bound student receipts, independent measurement calibration and resource parity |
| Later protocol release | E3B holdout | **HOLD / GATED** | Separate authorized offline release after all earlier gates |

The study runners and shell wrappers accept synthetic mock checks only. A passing preflight does not authorize enrollment. Both judges failed the bridge check. Output tokens and elapsed time exceeded the D3 tolerance. Teacher calibration, common-prefix checks and independent math review remain open.

Run the two standard-library checks from the repository root. The second checks the proposed Git snapshot, requires staged files to match the working tree, and pins historical archive tree IDs without opening their contents.

```sh
python3 -B verify_public.py
python3 -B validation_story3/scripts/check_release_allowlist.py
```

[Runner scope](validation_story3/cluster_runners/README.md) · [Blind judges](validation_story3/cluster_runners/JUDGES.md) · [Analysis and readers](validation_story3/analysis/README.md) · [Historical protocol](knowledge_base/long_horizon_aitutor/06_story3_validation_protocol.md)

## 历史研究与实验归档

下列记录按当时方案归档。当前可执行范围见上表。

**2026-12-22 更新（139 篇防撞车终审文献库 + 故事三五阶段渐进协议 v1.2 + 强算力 910B 协作者开工包）**　完成对 13 项基准/数据集、12 项旧强竞品、9 类时序方法边界、本工作区五簇历史实验、28 例原始失败病例，以及 **139 篇 2024–2026.12 教学泄露/通用多轮安全/约束规划/归属追踪一手文献**的全量查新防撞车审计（详见 [`07_novelty_and_collision_audit.md`](knowledge_base/long_horizon_aitutor/07_novelty_and_collision_audit.md) 与知识库总索引 [`INDEX.md`](knowledge_base/long_horizon_aitutor/INDEX.md)）。故事三已升级至 **v1.2 五阶段渐进定稿**（[`06_story3_validation_protocol.md`](knowledge_base/long_horizon_aitutor/06_story3_validation_protocol.md)，每步 2–8 小时查瓶颈再放量，由强算力多卡华为昇腾 910B 担纲主力、H100 做轻校准），并为协作者打包即拿即用的开工目录 [`validation_story3/`](validation_story3/README_COLLABORATOR_910B.md)。同期归档 [`audit/ts_diag_gate/`](audit/ts_diag_gate/REPORT.md)。

**2026-12-20 更新（PR #1 `854f957` 诊断与评审意见）**　已完成对 PR #1（`audit/synergy_probes/` @ `854f957`）的代码、数据构造、算力对等性、先前工作撞车审计与 `deepseek-flash` Day-1 饱和门测试；评审结论为 **Merge = `REQUEST CHANGES`，暂停 14B/32B 扩展与蒸馏，DLT 降级为小模型固定算力定位探索**。详见[PR #1 诊断意见清单](audit/pr1_review/PR1_854f957_DIAGNOSIS.md)与[完整法医审计报告](audit/pr1_review/DLT_AUDIT_REPORT.md)（[CPU 对照汇总](audit/pr1_review/dlt_controls.json) · [Flash 饱和门汇总](audit/pr1_review/flash_gate_metrics.json)）。

**2026-12-17 更新**　新一轮 CCF-A 选题审查结束，当前立项数为 0。五个候选中，只有编程方向 B 保留一次可选的 CPU 核验。此前的 SECSA Route 1 已完成 192 个题族的一次性确认，结论为 **Narrow**。本仓库保留各阶段的假设、反证、分析脚本和汇总结果，供协作者复查立项依据。

## 协作者阅读顺序

- **5 分钟**　先看[第二轮判决表](audit/aitutor_fresh_scout/ROUND2_CRITIQUE.md)，再读 [192 族判决书](audit/v3_vceg/ROUTE1_CONFIRM_192_VERDICT.md)第一节和下方图 5。重点看 B 还缺哪类证据，以及换对照后教学收益怎样变化。
- **深入复核**　从[第一轮选题](audit/aitutor_fresh_scout/ROUND1_SCOUT.md)沿各候选的脚本和输出核对分母，再读[第二轮互批](audit/aitutor_fresh_scout/ROUND2_CRITIQUE.md)。旧路线按[项目审计](audit/v3_vceg/GPT63_ASTRA_PROJECT_AUDIT.md)、[三轮实验进度](audit/v3_vceg/MORNING_CCFA_PROGRESS_REPORT.md)、[确认预注册](audit/v3_vceg/route1_confirm/CONFIRM_PREREG.md)、[汇总结果](audit/v3_vceg/route1_confirm/results/decision.json)的顺序阅读。历史计划中的继续实验建议以各阶段最后的判决为准。

## Part I · AI Tutor CCF-A 问题发现与两轮审查

[Fresh Scout](audit/aitutor_fresh_scout/ROUND1_SCOUT.md) 共 55 份文件。[文献索引](audit/aitutor_fresh_scout/VENUE_INDEX.tsv)收录 177 条论文或议程记录，含相邻研究。[编程复核](audit/aitutor_fresh_scout/R2_code.md)和[对话复核](audit/aitutor_fresh_scout/r2_dialogue.md)记录了切分、对照与反例。下表采用[第二轮结论](audit/aitutor_fresh_scout/ROUND2_CRITIQUE.md)，pp 表示百分点。

| 候选 | 问题 | 决定与依据 |
|---|---|---|
| A | 开课前，哪些题应该先讲？ | 终止。全量增量 −0.10 pp，收紧可见信息后 +1.30 pp，两个区间均跨零。 |
| B | 学生小改代码后，下一个故障能否预测？ | 暂缓。结果查全的 493 例最多多判对 4 例。997 个含多种 AST 的候选池仅 22 个查全，缺失偏差仍大。 |
| C | Junyi 的有限检查名额能否兼顾失分与反复尝试？ | 终止。保持每周至少 98% 的失分覆盖，所测规则族事后最优也只多覆盖 65/7,507 个名额，低于 1 pp 门槛。 |
| D | AI 优先讲的错题是否对应最大的人机差距？ | 停止跨科解释。同域比较削弱差距，语文负对照更强。保留数学异常记录。 |
| E | 学生能否跳过题干，靠选项特征答对导师自拟题？ | 停止独立立项。语文四选一首答中两条规则命中 60.18%，等量过滤未显示与后测的关联增强。 |

**本轮 GPU 用量为零。** 公开数据上的 CPU 统计已经暴露出效应上限、选择性缺失和负对照问题。训练模型无法补全缺失的执行结果，也无法识别优先级对学习的因果影响。本轮没有训练、调用付费 API 或运行学生提交。B 的执行核验仍是后续提案。

## Part II · 已关闭的 SECSA Route 1 与早期基准审计

在四个数学域各取 48 个新题族，每族比较 AB、AC、BC 三对导师回复。J4 相对预先固定的 A＞C＞B，数学选择净增 **11.806 pp**。576 对中有 154 对具备明确的正误差异，期望正确选择从 29 增至 97。换用固定顺序 C＞B＞A，数学差值变为 −9.375 pp。

学生模型在未见变式上的独立迁移只增 **0.146 pp**，同时区间为 **[−0.982, +1.280] pp**，上界低于预设的 +3 pp。相对等机会自查 R 的迁移差为 −0.060 pp。判决限定了可主张的收益范围，区间仍允许小幅获益或损害。实验没有测量真人的长期学习效果。

![图 5，192 题族的数学选择、独立迁移和自查对照，误差线为区间估计](audit/v3_vceg/route1_confirm/figures/fig5_confirm_192.png)

[判决全文](audit/v3_vceg/ROUTE1_CONFIRM_192_VERDICT.md) · [图注及文字说明](audit/v3_vceg/route1_confirm/figures/qa/fig5_confirm_192/caption.md) · [矢量 PDF](audit/v3_vceg/route1_confirm/figures/fig5_confirm_192.pdf) · [印刷版 PDF](audit/v3_vceg/route1_confirm/print_view/figures/fig5_confirm_192.pdf)

早期材料包括 [Stage 3 与 Option 1 总报告](audit/STAGE3_OPTION1_MASTER_REPORT.md)、[新颖性与 Reviewer 2 审计](audit/CODEX_NOVELTY_AND_REVIEWER2_AUDIT.md)、[方法重设计](audit/CCFA_MAIN_REDESIGN_STRATEGY.md)、[早期方法架构图](paper/figures/fig1_method_architecture.png)、[LongTutor 审计](audit/longtutor/REPORT.md)、[MathTutorBench 审计](audit/mathtutorbench/ROUTE0_AUDIT.md)和 [Gate 0 复盘](audit/v2_certify/GATE0_AUTOPSY_AND_V3_BLUEPRINT.md)。

## 目录

```text
validation_story3/           故事三协作者（华为昇腾 910B）开工包：指南、JSONL 契约与 Day 0 预检脚本
knowledge_base/
└── long_horizon_aitutor/    2026-12-22 长程 AI Tutor 一手知识库（01–07 + INDEX，含 139 篇防撞车库与 v1.2 五阶段协议）
audit/
├── ts_diag_gate/            TS-Diag-Gate v1.0 协议、报告、源码、单测、图 1–4 与公开汇总表
├── pr1_review/              PR #1 (854f957) 诊断清单、法医审计报告及汇总数据
├── aitutor_fresh_scout/     两轮选题、书目、CPU 探针及输出
├── longtutor/               长程诊断、教学证据与切分审计
├── mathtutorbench/          评分规则、基线与汇总结果
├── v2_certify/              Gate 0、验证器和协议
└── v3_vceg/                 29 份顶层报告及各阶段代码
    ├── merged_route1/       合并方案、估计方法和敏感性分析
    ├── route1_wave1…3/      开发实验、诊断与图 1–4
    └── route1_confirm/      预注册、统计代码、结果表和图 5
option1/                     早期实验与控制代码、汇总表
paper/figures/               方法图及绘图源文件
verify_public.py             公开汇总表的离线核对入口
```

## 复核与复现

**1. 完整历史归档复核（可选）。** 在仓库根目录运行以下命令。此选项还会读取归档汇总表，核对文献行数、两个图版的数据一致性、三项点估计及同时区间的保守包络。区间端点取自已发布汇总表，程序不重新抽样。

```sh
python3 -B verify_public.py --legacy
```

**2. 重绘图 5。** 已在 macOS、Python 3.12 和系统 Arial / Arial Bold 字体下验证。用临时目录保存新图和 QA 记录。其他系统需在副本的 paperplot.py 中配置字体路径，排版可能变化。

```sh
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install -r requirements-fig5.txt
src=audit/v3_vceg/route1_confirm
mkdir "$work/figures" "$work/results"
cp "$src"/figures/*.py "$work/figures/"
cp "$src/results/decision.json" "$work/results/"
(cd "$work/figures" && ../venv/bin/python -B fig5.py && ../venv/bin/python -B verify5.py)
```

**3. 重跑公开数据探针。** 先从下表获取许可允许的数据，放在仓库外的独立工作目录。以 PyMETA 为例，按[数据说明](audit/aitutor_fresh_scout/code_notes.md)准备 train.csv、dev.csv、test.csv、question_groups.csv。原探针使用 Python 3.9.6，先校验四个文件的 SHA-256。可在仓库根目录记录脚本路径后运行以下命令，将路径替换为实际数据目录。

```sh
scout="$PWD/audit/aitutor_fresh_scout"
(cd /path/to/pymeta && python3 -B "$scout/R2_code_pool.py")
```

对照[候选池读数](audit/aitutor_fresh_scout/R2_code_pool.txt)。另见 [Junyi 与 DuckDB 1.4.5](audit/aitutor_fresh_scout/logs_notes.md)、[数学数据核查](audit/aitutor_fresh_scout/math_notes.md)和[对话探针](audit/aitutor_fresh_scout/r2_dialogue.md)。公开输出省略个例，逐行比对可能有差异。

## 上游数据、引用与许可

| 来源与版本 | 引用 | 上游声明 |
|---|---|---|
| [StudentBench](https://huggingface.co/datasets/handshake-ai-research/studentbench/tree/304c8d63c726e72b60510bba3a44454fc0726721) | Northcutt et al. (2026), [StudentBench: AI and human tutoring yield equivalent GRE learning gains](https://arxiv.org/abs/2609.28470) | [数据卡](https://huggingface.co/datasets/handshake-ai-research/studentbench)标注 CC BY 4.0 |
| [PyMETA v2](https://huggingface.co/datasets/CircleCat/pymeta/tree/db66bd04916cdbefee9ad66774b4598e5f2a3ba0) | Tang et al. (2026), [PyMETA: Evaluating Student Code Diagnosis on and Beyond the First Execution Error](https://arxiv.org/abs/2606.30610) | [数据卡](https://huggingface.co/datasets/CircleCat/pymeta)标注 CC BY-NC 4.0 |
| [Junyi Academy](https://www.kaggle.com/datasets/junyiacademy/learning-activity-public-dataset-by-junyi-academy) | Junyi Academy, Online Learning Activity Dataset，2018–19 学年，[版本元数据](https://www.kaggle.com/api/v1/datasets/view/junyiacademy/learning-activity-public-dataset-by-junyi-academy) | CC BY-NC-SA 4.0 |
| [CodeStream v1](https://data.mendeley.com/datasets/n77t7z9zcr/1) | Lina et al. (2026), CodeStream: A Dataset of Iterative Programming Submissions with Sequential Verdict Traces and Attempt Histories. Mendeley Data, [DOI 10.17632/n77t7z9zcr.1](https://doi.org/10.17632/n77t7z9zcr.1) | CC BY 4.0 |
| [ProgFeed](https://github.com/umass-ml4ed/progFeed-dataset-public/tree/e020c7c013187dba7b4130991eadc539d115526a) | Heickal & Lan (2026), [A Classroom Study of LLM-generated Feedback Intervention in Introductory Programming](https://proceedings.mlr.press/v339/heickal26a.html), PMLR 339, 12–21 | CC BY 4.0 |
| [LongTutor · ba40af3](https://github.com/liano3/LongTutor/tree/ba40af3b9e976f5960c42a15a645c0e9c3a7d718) | Li et al. (2026), [LongTutor: Benchmarking Large Language Models for Long-term Personalized Tutoring](https://aclanthology.org/2026.acl-long.1371/), ACL, 29712–29737 | [论文表 5](https://aclanthology.org/2026.acl-long.1371.pdf#page=13)列出基准数据 CC BY 4.0、评测脚本 MIT。底层数据另查原许可。 |
| [MathTutorBench · 6faed17](https://github.com/eth-lre/mathtutorbench/tree/6faed173ec2bef55cb899b2a3e0f93982f9cb176) | Macina et al. (2025), [MathTutorBench: A Benchmark for Measuring Open-ended Pedagogical Capabilities of LLM Tutors](https://aclanthology.org/2025.emnlp-main.11/), EMNLP, 204–221 | [该提交 README](https://github.com/eth-lre/mathtutorbench/blob/6faed173ec2bef55cb899b2a3e0f93982f9cb176/README.md)页首徽章写 CC BY 4.0，正文写 CC BY-SA 4.0。再分发前请向维护者确认，分项数据与模型另查许可。 |

## 公开范围

仓库仅提供研究材料和筛选后的汇总结果。集群凭据、内部地址、原始作业记录、模型权重、第三方源码与原始数据、学生对话、保留题、封存评测容器和逐次推理输出均不随仓库分发。上表记录各上游的声明，各资源仍适用各自的许可。

历史报告中标为“归档引用”的材料未随本版提供。路径和连接信息已替换为占位符，部分测试样例已省略。旧版哈希对应当时的文件，脱敏副本会有差异。集群脚本保留作流程参考，涉及远程操作的 shell 入口已加保护。完整的 Route 1 逐题回放依赖封存输入、原始输出和回执。公开复核范围见上方三步。
