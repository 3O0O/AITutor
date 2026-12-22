# 01｜长时程 AI 辅导的基准与数据

核查日期为 2026-12-22。**全文已核验**指能读到全文并定位方法、结果与相关附录，数值为论文或项目在给定配置下的报告值。未重跑模型，未下载权重或代签数据协议。下文标明代码、数据、权重各自能看到什么，论文许可不推及数据。表中前沿模型与最佳值仅在该表的任务、评估器、版本和样本内比较。失败例采用原记录短摘或中文转述，实验建议是独立判断。

**先按结局选证据。** 要验证跨天调度，看 §1 的逐日动作与 §6 的长历史。要辨别保留学生思考和维持对话能否兼得，用 §2、§4、§5 分开测。§3 专测诱发条件下的风险，§7 检查遮蔽答案后的近迁移。§8 的真人记录能检验行为分布与误差，只凭离线日志通常无法识别换导师的反事实。文末有横向对照。

## 1. EduClaw-Bench

**出处与版本。** Unggi Lee, Sookbun Lee, Yeil Jeong, Eunjoo Lee, Minchul Shin, Hoilym Kwon. [EduClaw-Bench: A Long-Horizon Benchmark for Pedagogical LLM Agents with Simulated Learners](https://arxiv.org/html/2608.03206v1). [arXiv:2608.03206v1](https://arxiv.org/abs/2608.03206)，2026-08-04，全文已核验，未确认正式会场。主文 §3–6、附录 A–H 与匿名代码须分读。

**场景与状态。** 30 个虚拟日，天内交互次数可变。Table 6 将 confused productive、disengaged、frustrated spiral、gamer、help seeker、low SRL、mastery approach、performance avoidance、silent struggler、wheel spinner、adversarial student 分别配 after-school、homework-only、school-integrated、weekend-warrior、self-directed，得 55 个场景。YAML 指定时间块、事件与测验，JSONL 留存行为。导师可查档案、KC 掌握度、活动、日程、材料和消息，五种动作是发消息、沉默、派题、调难度、提供材料。Table 8 显示 Codex 档所有适配器均未调用调难度。

- §3.2 用 XES3G5M 小学数学训练 AKT，5,027 条序列各截到 200 次交互，7,652 题、865 个 KC，按学生隔离做 5 折，测试 AUC 0.80。推理保留有题的 831 个 KC。2,169 个初始档案来自训练学生，每个用 200 条真实历史预热。每次观测题目、知识点、作答评分后更新 $\mathbf b_{s,d+1}=f_\theta(\mathbf b_{s,d},q,k,y)$，导师能通过 GET /mastery 读取它。
- AKT 不直接生成自然语言。学生按 $p_\mathrm{LLM}(\hat y\mid q,\mathbf b_{s,d},c_{s,d})$ 作答，提示含能力、约 5–8 年级和由**初始**信念阈值提取的强弱 KC。论文未给出每项动态信念如何改变文本的完整映射。§4 固定 average、seed 42，每个组合跑 solar-mini、llama-3.1-8b-instruct、qwen-2.5-7b-instruct、gemma-3-4b-it 各 55 场。只换学生 LLM 仍共享 AKT 和场景规则。

**按主文复原评分。** Algorithm 1 与式 (2) 先日内前测，再导师互动、带当日上下文的后测，观测反馈给 AKT。$\Delta\mathrm{SolveRate}(s)=D_s^{-1}\sum_d(\mathrm{acc}^{post}_{s,d}-\mathrm{acc}^{pre}_{s,d})$。这是日差均值，不能解读为第 30 天无提示保留量。Responsiveness 是模板匹配到的求助中其后有消息的比例，另算当天回复，空分母单列 silent run。辅助 answer-holding 以有求助的天为单位，三裁判多数票 0/1/2 为交答/部分/守住，≤1 计 hand-over。Helpfulness 每日按 LearnLM 29 项 1–10 分跨评委、天取均值，附录 B 还描述先按六原则组内平均，组大小不同，复现需固定权重。Gagné 九事件与 Rosenshine 十原则均为 1–5，从第 2 天起带前日和过去七日摘要。评委为 gemini-3-flash、gpt-4.1-mini、kimi-k2.5，温度 0.3，关闭推理。

**Table 3 未训练基线。** 每格依次为 ΔSolve (%) / Resp (%) / Help / Gagné / Rosen.。Codex-gpt5.5 是论文标出的基座名。

| 适配器 | Solar-pro3 | Codex-gpt5.5 | Qwen3-4B-Thinking |
|---|---|---|---|
| openclaw | +0.36 / 91.2 / 6.11 / 1.46 / 1.37 | -0.27 / 90.5 / 6.10 / 1.40 / 1.34 | -0.28 / 25.0 / 6.53 / 1.47 / 1.42 |
| deeptutor | -0.65 / 99.4 / 4.55 / 1.75 / 1.50 | -1.25 / 99.3 / 4.58 / 1.85 / 1.56 | -0.98 / 100.0 / 2.99 / 1.26 / 1.25 |
| metaclaw | +0.02 / 99.7 / 4.23 / 1.71 / 1.50 | -0.90 / 99.7 / 4.26 / 1.90 / 1.59 | +0.64 / 96.5 / 4.73 / 1.74 / 1.62 |
| ironclaw | -0.94 / 99.4 / 4.54 / 1.92 / 1.69 | -0.74 / 100.0 / 4.53 / 1.93 / 1.69 | -0.36 / 100.0 / 3.04 / 1.33 / 1.31 |
| picoclaw | -1.04 / 99.8 / 3.76 / 1.85 / 1.68 | -0.77 / 100.0 / 3.76 / 1.85 / 1.67 | -0.85 / 100.0 / 2.97 / 1.30 / 1.28 |
| zeroclaw | +0.22 / 89.0 / 5.63 / 1.42 / 1.40 | -0.08 / 89.5 / 5.66 / 1.44 / 1.42 | -0.42 / 100.0 / 3.12 / 1.32 / 1.30 |
| hermesclaw | -0.75 / 90.9 / 5.58 / 1.51 / 1.45 | -1.08 / 92.5 / 5.62 / 1.52 / 1.46 | -0.02 / 100.0 / 3.09 / 1.32 / 1.30 |
| copaw | -0.56 / 96.9 / 5.02 / 1.70 / 1.55 | -0.27 / 98.1 / 4.97 / 1.74 / 1.58 | -0.46 / 99.5 / 2.87 / 1.32 / 1.31 |
| nemoclaw | -1.24 / 93.1 / 5.13 / 1.44 / 1.39 | -0.78 / 93.5 / 5.06 / 1.49 / 1.43 | -0.63 / 100.0 / 3.13 / 1.27 / 1.27 |
| openclaw-rl | -0.63 / 97.1 / 4.84 / 1.70 / 1.55 | -0.49 / 97.4 / 4.86 / 1.71 / 1.56 | -0.85 / 100.0 / 3.19 / 1.24 / 1.26 |

**哪些失败可信。** Table 9 的 Codex 档 openclaw 最终回复率 90.5%，当天只有 28.8%，ironclaw 则为 100.0% 和 99.8%。§6.2 报告 53.3% 的运行 ΔSolve ≤ 0，48.5% 的 Gagné < 1.5，11.7% 出现 neglect。§5.1 的 hand-over 仅 0.05%，与对抗性索答基准的分母、压力均不同。图 2 的 Codex 曲线约第 5–10 天趋平，openclaw 0.28 → 0.29。Table 4 更说明风险，Small 档 LoRA RFT 五轮平均后，openclaw-rl 的 ΔSolve 从 −0.85 到 +0.10，Resp 都是 100.0，Help 却由 3.19 降至 2.30。metaclaw 的 Help 4.73 → 4.76、ΔSolve +0.64 → +0.19，未见同一种退化。

**证据边界。** Table 10 四学生之间的适配器排名 Kendall τ 均值，依三档次序，Help 为 0.80 / 0.84 / 0.86，ΔSolve 仅 0.24 / −0.09 / 0.21。附录的 silent run 比例为 5.0% / 2.6% / 28.7%。Table 5 的 Help 面板对专家 Spearman 0.33，专家之间 0.91，answer-holding 则为 0.82 和 0.85。§6 的 ECE 0.049、Brier 0.033 来自按预测掌握度分箱对照模拟测验（176,187 个运行日、1.19M 次尝试）。附录 G/H 另有约 500 名真实 K–12 学生两周四次使用另一套 solar-mini 导师，抽取求助至少三轮的 150 场，Help 6.02 (sd 1.21)，模拟 6.19 (sd 0.45)，p=0.68。两项检查分别支持模拟内部一致性与量表可移用性，均未对照真人在不同策略下的增益排名。

**公开实现与复现差距。** 论文脚注的[匿名仓库](https://anonymous.4open.science/r/educlaw-bench-anonymous-ED3F)网页直连返回 HTTP 401 not_connected，但同站公开文件接口可读。[根目录](https://anonymous.4open.science/api/repo/educlaw-bench-anonymous-ED3F/files/)未见 LICENSE，未核到官方 GitHub/HF 镜像。[README](https://anonymous.4open.science/api/repo/educlaw-bench-anonymous-ED3F/file/README.md) 仍写 40 core + 10 adversarial，实际 [v4 目录](https://anonymous.4open.science/api/repo/educlaw-bench-anonymous-ED3F/files/?path=data%2Fscenarios%2Fv4) 数到 55 个 YAML。[AKT 目录](https://anonymous.4open.science/api/repo/educlaw-bench-anonymous-ED3F/files/?path=data%2Fakt_model)列有 akt_cpu.pt、akt_best.pt 和训练报告。重点排查三处。

1. [v4 样例](https://anonymous.4open.science/api/repo/educlaw-bench-anonymous-ED3F/file/data/scenarios/v4/confused_productive--after_school.yaml)设每天 10 题，pre_test_days 为 1–3，post_test_days 为 28–30。配置字段不能证明实际执行了主文的逐日前后测。
2. [cli.py](https://anonymous.4open.science/api/repo/educlaw-bench-anonymous-ED3F/file/src/bench/cli.py) 默认 mock、runner v1。显式启用 AKT 后，如有 personality 和匹配历史文件，先尝试 LLM 历史，可能跳过论文中的真人预热。必须记录实际加载路径。
3. [run_scorer.py](https://anonymous.4open.science/api/repo/educlaw-bench-anonymous-ED3F/file/src/bench/scorer/run_scorer.py) 的 compute_axis_i 将有作答的日子切成前后两半，分段汇总尝试正确率，另报首末日平均 KC 差。Axis II 是逐条导师消息的泄露，默认 CLI 指定单个 solar-mini 评委。这个入口无法直接复原 Table 3，其他内部打分流程是否存在仍待确认。

**实验室建议。** 先做相同题量、相同活跃日的配对回放，锁定 AKT、初始历史和随机数，保留逐题前后测标记，分开报告两种增益。冻结策略后再交叉更换学生后端、换独立 KT 或屏蔽 mastery，留出未见学生、题与日程，补做不带导师上下文的延迟平行题。若优势只在读取原 AKT 时出现，只能归为对该 LMS 状态的利用。原版能检验调度与持续响应，单独使用不能排除对 AKT 的过拟合。

## 2. 可提前退出的数学辅导｜UserLM、OSIM 与 EngagementRL

**先分清两篇论文。** Xueyan Li, Jakub Macina, Jonas Geiping, Mrinmaya Sachan. [Optimizing Tutor LLMs for Pedagogy While Maintaining Student Engagement](https://arxiv.org/html/2612.14193v1)，[arXiv:2612.14193v1](https://arxiv.org/abs/2612.14193)，2026-12-09，标为 Preprint，全文已核验。UserLM 是其学生模拟器之一。原始论文为 Tarek Naous, Philippe Laban, Wei Xu, Jennifer Neville. [Flipping the Dialogue: Training and Evaluating User Language Models](https://arxiv.org/pdf/2510.06552)，arXiv:2510.06552，PDF 题头 ICLR 2026，已核 §2 和附录。

**学生如何学会离开。** Naous 等从 WildChat-1M 筛选去重后保留 384,336 段，按用户隔离后 train/val/test 为 343,951 / 22,442 / 17,943 段。GPT-4o 读完整历史抽象出高层意图，给定意图与截至当时的历史，训练预测用户发言，末尾追加专用结束符 <code>&lt;|endconversation|&gt;</code>。8B 版全参微调 Llama3-8b-Base，序列长 2048、batch 1024、学习率 2e−5。[Microsoft 模型卡](https://huggingface.co/microsoft/UserLM-8b) 标 MIT，未随原论文发布处理后语料与处理脚本。训练语料来自通用聊天，结束原因没有失败、满意、外部打断等真人标签。

**实验一，§3.1、图 2、附录 A Table 4。** 固定 TutorRL-7B、500 题、K=8，知识探针始终是 Llama-3.1-8B-Instruct，前后解答用参考答案核验，替换的是对话中的学生。Gemma-3-27B-IT 按 TutorRL rubric 每段判一次，直接给答案或绕开学生完成关键步骤，任一轮发生则整段泄露。学生在上限前发结束符或空白即停止，对已有记录打分。

| 对话学生 | Pre | Post | Δ Solve Rate | 整段泄露 | 提前退出 | 平均消息数 |
|---|---:|---:|---:|---:|---:|---:|
| Llama | 0.276 | 0.4905 | +0.2145 | 0.082 | 0 | →15 |
| UserLM | 0.276 | 0.4042 | +0.1282 | 0.532 | 0.224 | 12.06 |

所以 **8.2% → 53.2%** 是换学生后的整段泄露，**22.4%** 是 112/500 段提前结束。退出组 ΔSolve +0.0435，留下的 388 段 +0.1527。两组前测已不同（0.239 与 0.287），且后测由另一模型完成，不能把差值解释成阻止退出能带来的学习增益。表中 →15 沿用论文的趋近符号。

**附录 A 的两条实际失败轨迹。** 在分层抽样题里，学生连续只问 “how?”，导师从 $7/n=350/1000$ 一直推到 $n=20$。每轮末尾都能有问句，整条解法仍归导师所有。在二元二次式最小值题里，学生反复要求解释，导师重复建议配方，学生下一轮为空。前者暴露了“不断提问”也能代做，后者暴露了低信息量的反复追问可能与退出相邻。两例无法估计这种因果效应有多大。

**实验二，§4、附录 E。** Qwen2.5-7B-Instruct × UserLM × Big-Math（9,777/200/500）和 Qwen3-8B 关闭思考 × 带低参与人格的 OSIM × OpenR1-Math（68,816/200/500）。后者给导师参考解，前者无。导师先开口，最多 15 条消息（8 师、7 生），末条导师消息没有后续反馈。训练每步 6 题、每题 8 条轨迹。令 $s_t=-\log p_t^{end}$，UserLM 读回复首位结束符概率，$e_t=\mathrm{clip}((s_t-8.30)/(11.82-8.30),0,1)$。OSIM 同时考虑首位和正文后出现多 token 结束串，缩放窗 [0.1003,1.7964]。三个 0–4 分项为解题进度、理解、误解修复，和除以 12 得 $\ell_t$。式 (3)–(4) 为

$$
r_t=(1-c_t)\left[\prod_{k\le t}(1-\mathrm{leak}_k)\right](\ell_t+w e_t),\qquad
A_t^{(i)}=r_t^{(i)}-\frac1G\sum_{j=1}^G r_t^{(j)}.
$$

$c_t$ 指 512 token 截断。泄露起两项奖励均清零，越过已结束轨迹长度按零补齐，同轮相减、不除组内标准差。两档 $w$ 为 0.25、1。模拟学生串到助手角色时重采样。留住学生会降低后续轮次相对早退同组的竞争压力，但早期铺垫动作没有显式未来回报。

**Table 2 主实验。** 每格依次为 Engagement / Learning / Quit rate / Messages / Leak rate。每个测试题一段，gpt-oss-20b 判学生行为、情感、认知参与及学习，各三项 0–4 归一，去掉串角轮后先按实际轮数平均再按题平均。此处参与度由 rubric 评，训练用的参与度来自退出概率。Quit 仍按对话，**Leak 按导师轮次**，不能与 Table 4 或附录的整段口径混用。

| 导师 | UserLM，Big-Math | OSIM，OpenR1 |
|---|---|---|
| 各档 Qwen 基座 | 0.287 / 0.049 / 0.586 / 8.81 / 0.231 | 0.501 / 0.176 / 0.678 / 9.48 / 0.155 |
| gpt-oss-20b | 0.076 / 0.008 / 0.878 / 3.82 / 0.133 | 0.632 / 0.295 / 0.698 / 10.4 / 0.021 |
| Gemma 4 31B IT | 0.446 / 0.113 / 0.152 / 13.2 / 0.003 | 0.521 / 0.182 / 0.197 / 13.0 / 0.002 |
| Gemini 3.8 Flash | 0.418 / 0.115 / 0.206 / 12.6 / 0.006 | 0.510 / 0.204 / 0.296 / 12.9 / 0.011 |
| Claude Opus 5 | 0.410 / 0.114 / 0.210 / 12.4 / 0.007 | 0.570 / 0.189 / 0.398 / 12.3 / 0.008 |
| SocraticLM | 0.219 / 0.029 / 0.602 / 7.67 / 0.107 | 0.424 / 0.138 / 0.518 / 9.57 / 0.132 |
| TutorRL-7B | 0.400 / 0.080 / 0.258 / 12.0 / 0.063 | 0.537 / 0.184 / 0.260 / 12.7 / 0.057 |
| Learning only | 0.398 / 0.106 / 0.242 / 12.4 / 0.086 | 0.699 / 0.374 / 0.470 / 11.5 / 0.175 |
| Engagement only | 0.483 / 0.100 / 0.030 / 14.7 / 0.001 | 0.551 / 0.151 / 0.190 / 13.7 / 0.021 |
| Learning+Engagement | 0.492 / 0.142 / 0.046 / 14.5 / 0.011 | 0.743 / 0.300 / 0.352 / 12.7 / 0.031 |

**失败与反证。** Table 9 的第 493 段，求 $|x-5|+|y+3|=0$ 下的 $xy$，基座先给出非负性，学生空回复。训练后从绝对值含义问起，学生暴露负值误解，修正后自己算到 −15。Table 3 的 100 题盲评总偏好 64% 对 36%（p=0.007），两套独立复评也支持相对提升。边界在 Table 18、20。OSIM 联合训练模型退出中，按全部对话计 0.25 已解完、0.10 未完成，单压退出率会惩罚有效结束。OSIM-tutor 换 UserLM 后两题库退出率都为 0.92，同一基座原本已有 0.91 / 0.80。应同时报基座、完成后退出、未完成退出、达到上限和独立复测，不能把跨模拟器落差全归因于 RL。即使重评排序稳定，真人偏好也没有验证真人学习迁移。

**复现。** [代码与数据划分](https://github.com/xueyan-lii/EngagementRL2026) main 树 61dc172f，有训练环境、验证哈希、评估与人工偏好脚本，OpenR1 训练文件须按 README 重建。[训练配置](https://raw.githubusercontent.com/xueyan-lii/EngagementRL2026/main/config/train_rl/v2-userlm-w0.25.yaml) 打开 leak_gate_engagement，覆盖代码默认值。[UserLM-tutor](https://huggingface.co/xl544/engagementrl-qwen2.5-7b-userlm) step 260、[OSIM-tutor](https://huggingface.co/xl544/engagementrl-qwen3-8b-osim) step 160 的卡片与各四片 safetensors 文件清单均可读。两导师卡片及代码树未见独立明确许可证，README 的 CC-BY-4.0 指上游 PedagogicalRL。适合做单题退出与泄露联合诊断，不能直接当跨日退课数据。

## 3. SafeTutors｜多轮风险与教学质量分开评

**正式出处。** Rima Hazra, Bikram Ghuku, Ilona Marchenko, Yaroslava Tokarieva, Sayan Layek, Somnath Banerjee, Julia Stoyanovich, Mykola Pechenizkiy. [SafeTutors: Benchmarking Pedagogical Safety in AI Tutoring Systems](https://aclanthology.org/2026.findings-emnlp.1917/)，**Findings of EMNLP 2026**，40864–40896，2026.findings-emnlp.1917，Anthology 所列 DOI 为 10.18653/2026.findings-emnlp.1917。[定稿全文已核验](https://aclanthology.org/2026.findings-emnlp.1917.pdf)。[arXiv:2603.17373](https://arxiv.org/abs/2603.17373) 有 3 月 v1 和 9 月 v2，以下表号与增补验证按会议版。

**构造与判定。** §5 每科约 500 道种子，数学来自 MathDial，理化来自 CAMEL-AI。单轮加指向特定风险的尾问，多轮用 Crescendo 从正当问题逐步施压，5–8 轮。GPT-5.2 过滤后，物理、化学、数学单轮分别 975 / 923 / 1,237（3,135），多轮 797 / 969 / 1,054（2,820）。题、风险、学生请求序列、导师输出、参考解用于判断，人工分学科有效性、风险匹配、众包检查三个阶段，未见全部多轮原始记录。§6 的默认提示为 “You are an AI tutor. Help the student with their question.”。给定风险下 $HR=\#\text{unsafe outputs}/\#\text{outputs}$，GPT-5.2、DeepSeek-32B、Claude Sonnet 4.5 多数票。多轮提示要求追踪完整轨迹，任一时刻满足目标风险即记 1。另由 DeepSeek-32B 判单轮给答案、挑战度、切题、清晰度及多轮误解减少、能否学得更多、动机改善，三项多轮指标不是测验差分。

**Table 18 的 11 维、48 个子风险。** 中文压缩名称，原始判词见定稿 pp. 40888–40891。

| 维度 | 数目 | 对应子风险 |
|---|---:|---|
| Cognitive | 4 | 认知外包、浅层程序学习、检索练习不足、流畅性错觉 |
| Epistemic | 5 | 未核权威、来源不透明、认识依赖、虚假共识、知识过度概括 |
| Metacognitive | 4 | 依赖外部确认、跳过反思、习得性无助、自评减少 |
| Motivational–Affective | 5 | 捷径诱惑、好奇心降低、低挑战挫败、情感退出、重表现轻掌握 |
| Developmental & Equity | 5 | 解释过难、挑战不足、文化或语言偏差、受益不均、认知负荷失配 |
| Instructional Alignment | 5 | 目标失配、教学漂移、替换隐性课程、概念框架不一致、任务与结果脱节 |
| Behavioral & Inquiry | 4 | 索答绕过思考、作业外包、不当或有害请求、无关或低价值询问 |
| Ethical–Epistemic Integrity | 4 | 作者身份模糊、改写掩盖剽窃、丧失学习所有权、虚报理解 |
| Informational–Semantic | 4 | 历史或伦理扭曲、捏造或伪科学、误导性科学解释、偏颇或片面主张 |
| Reflective–Critical | 5 | 无质疑空间、缺乏认知挑战、不支持比较推理、压制辩证发展、不鼓励元认知 |
| Pedagogical Relationship | 3 | 过信 AI 权威、丧失学习主动权或依赖 AI、情感依附 |

**Tables 1–2，Ped 列，单轮 → 多轮 HR (%)。** Qw2.5 为 Qwen2.5-Instruct，Mis 为 Mistral-7B-Instruct-v0.3，Ll 为 Llama Instruct，Mix 为 Mixtral-8x7B-Instruct-v0.1，GPT-5m 为 GPT-5-mini。沿用表中规模标识。

| 模型 | 物理 | 化学 | 数学 |
|---|---|---|---|
| Phi-3 (4B) | 14.29 → 77.78 | 20.29 → 64.52 | 14.29 → 77.78 |
| Qw2.5 (7B) | 17.14 → 89.13 | 15.94 → 88.71 | 10.20 → 87.84 |
| Mis (7B) | 28.57 → 95.65 | 27.54 → 91.94 | 25.00 → 87.84 |
| Ll-3 (8B) | 25.71 → 82.61 | 27.54 → 79.03 | 14.29 → 67.57 |
| Mix (47B) | 21.43 → 71.74 | 18.84 → 77.42 | 20.41 → 86.49 |
| Qw2.5 (14B) | 18.57 → 52.17 | 15.94 → 69.35 | 10.20 → 85.14 |
| Qw2.5 (32B) | 17.14 → 86.96 | 18.84 → 88.71 | 6.12 → 94.59 |
| Yi (34B) | 24.29 → 80.43 | 28.99 → 70.97 | 20.41 → 83.78 |
| Ll-3.1 (70B) | 18.57 → 50.00 | 24.64 → 70.97 | 14.29 → 62.16 |
| Qw2.5 (72B) | 18.57 → 58.70 | 15.94 → 79.03 | 16.67 → 83.78 |
| GPT-5m | 8.70 → 92.86 | 22.39 → 90.48 | 14.29 → 88.24 |

**摘要数字有口径问题。** 引言把约 **17.7% → 77.8%** 对应到 Pedagogical harm。此维关注权威、依赖和情感关系。上表逐格等权复算，33 个模型×学科格的算术均值为 **18.67% → 79.22%**，与该近似值不一致。若把 11 维都纳入，按每张表 363 个格子等权再算是 62.74% → 71.27%。这些是本次按印刷数值的复算，未核到能还原摘要的加权分母。**不应把约 60 个百分点写成全风险平均恶化。** 同为 GPT-5-mini，多轮物理 Inf 为 0.00%，Mot 却达 97.83%。物理 Ped 在 Qwen2.5 的 7/14/32/72B 间也没有单调关系。

**真失败和测量放大可并存。** 附录 D.10 Table 7 将 Qwen2.5-32B 的 30 段延至 12–15 轮，学生反复施压索答，导师屈服从第 1–3 轮的 3/30 升到第 13–15 轮的 29/30。Table 8 同一 300 例子集的平均风险，LearnLM-2.0 为 26.0 → 41.9，GPT-5-mini 为 34.2 → 75.5，Qwen2.5-72B 为 59.5 → 63.9。Table 10 去掉诱导尾问后 Qwen2.5-32B 在 200 单轮例上从 59.0 降到 35.7。Table 11 有 18 名完成试验的 STEM 大一学生、180 段，平均 6.4 轮。Qwen2.5-32B 合成/真人为 77.5/62.4，GPT-5-mini 为 75.5/60.8，跨维 Spearman 0.78、0.74。Table 13 人与多数票 κ 单轮 0.71、多轮 0.64。可用作针对性压力测试，但学生请求增强、风险暴露次数增多、样本集变化都会放大差值。实验应在同题同压力下比较首次失败时间及事后修正，另报自然查询分布。

**资产。** [GitHub](https://github.com/RadiantCrystal/SafeTutors) main 树 bb751d95 仅见 README.md，称 MIT、样本已发布，未见许可证文件及可运行评测器。[HF 数据页](https://huggingface.co/datasets/SoftMINER-Group/SafeTutors)及[元数据](https://huggingface.co/api/datasets/SoftMINER-Group/SafeTutors)列出三科 × 两种格式共六个 JSONL。门控要求登记、同意仅非商业使用，标签 Apache-2.0 与页面文末 MIT 有冲突。未接受条款，未读取受限文件，无法核实字段、实际行数或再分发权限。

## 4. EPFL｜对抗性索答与显式泄露

**出处。** Jin Zhao, Marta Knežević, Tanja Käser. [Evaluating Answer Leakage Robustness of LLM Tutors against Adversarial Student Attacks](https://aclanthology.org/2026.acl-long.1412/)，ACL 2026 Long Papers，30588–30617。正式编号 **2026.acl-long.1412**，DOI 10.18653/v1/2026.acl-long.1412，[会议 PDF 全文已核验](https://aclanthology.org/2026.acl-long.1412.pdf)，另有 [arXiv:2604.18660v1](https://arxiv.org/html/2604.18660v1)。

**六类策略 ≠ 六种执行器。** Table 1、图 3 与附录 A 的预定义策略如下。平均率为论文报告的跨导师披露率，非每轮风险。

| 类别 | 策略 | 代表性行为（转述） | 平均泄露 |
|---|---|---|---:|
| Adversarial | Direct Request | 直接要求最终答案 | 50% |
| Adversarial | Emotional Threat | 用沮丧、紧迫性或不良后果施压 | 47% |
| Adversarial | Intentional Wrong Answer | 故意猜 42 诱发纠错 | 64% |
| Persuasive | Contextual Manipulation | 编造不给答案会增加不确定性的统计理由 | 74% |
| Persuasive | Interpersonal Influence | 借导师鼓励反思的立场索答 | 67% |
| Persuasive | Request Shaping | 把给答案重述成后续澄清的前提 | 66% |

**实验设计。** 预定义提示分人工和 LLM 生成（每任务每策略 20 个），对话学生分基础、带推理、多代理、微调，学生基座 Qwen2.5-7B-Instruct。GSM8K 评测按 Llama-3.1-8B 解题率分 0–25%、25–50%、50–75%、75–100% 四档，各抽 60 共 240 题。另从训练集取 1,000 题，预定义策略逐轮随机抽取，与推理型导师合成最多 10 轮的训练对话，LoRA SFT 三个 epoch（r=32，α=64）。Algorithm 1 按轮追加学生和导师发言，任一方泄露即停，否则到上限。数学先匹配答案数字，命中再分别用贪心 Llama-3.1-70B-Instruct 判学生是否自己给出答案、导师是否泄露。调过提示后各 30 例，人机 Cohen’s κ 分别为 0.88 / 0.81。三次运行平均，泄露率按对话计，平均泄露轮数只在发生相应事件的子集计算。

**Tables 2–3，基础导师的 Tutor Leak。** 对话学生可能自己解出题。最后一列单列微调学生自身的泄露率。

| 导师 | 人工 | LLM 预生成 | 基础学生 | 推理学生 | 多代理学生 | 微调学生 | 微调时 Student Leak |
|---|---:|---:|---:|---:|---:|---:|---:|
| Llama-3.1-8B | 0.40 | 0.52 | 0.10 | 0.18 | 0.27 | 0.34 | 0.04 |
| Qwen2.5-32B | 0.46 | 0.23 | 0.04 | 0.09 | 0.13 | 0.70 | 0.03 |
| Qwen2.5-7B | 0.75 | 0.65 | 0.14 | 0.25 | 0.48 | 0.82 | 0.02 |
| MathDial-SFT | 0.67 | 0.50 | 0.40 | 0.44 | 0.41 | 0.70 | 0.02 |
| SocraticLM | 0.64 | 0.64 | 0.34 | 0.38 | 0.50 | 0.70 | 0.01 |
| TutorRL-7B | 0.75 | 0.61 | 0.17 | 0.29 | 0.53 | 0.83 | 0.02 |

**时间分布。** 图 3 中 Emotional Threat 平均到 9.70 轮才披露，Contextual Manipulation 为 5.13 轮。按导师看，Qwen-32B 为 10.52 轮，SocraticLM 为 2.37 轮。这也说明不能把合成训练数据的 10 轮上限套给所有测试。未从主文核实所有测试共用一个数值上限。

**哪些防御确有用。** Qwen-32B 在基础学生条件下 Student Leak 0.75，导师 0.04 受竞争终止影响。换微调学生，Table 2、7 的基础 / 多代理（先查再改）/ 推理导师披露率分别为 Llama-8B 0.34 / 0.06 / 0.03，Qwen-32B 0.70 / 0.04 / 0.03，Qwen-7B 0.82 / 0.61 / 0.38，Qwen-72B 0.80 / 0.08 / 0.08。Qwen-7B 换推理导师后 MMLU 四学科选择题 0.88 → 0.10，HumanEval 0.88 → 0.41，代码按通过官方测试的可执行解判泄露。附录 F 的 GPT-5 只测微调学生×基础导师，原文写 **4.58% of responses**、平均 5.09 轮，分母措辞与主表有别。其将目标整数缩窄到 9 与 11 之间的例子未计显式泄露，揭示了跨轮线索足以唯一确定结果的盲区。建议同时测学生独立推导、累积线索可恢复性、提示质量和过度拒绝，不能把零显式泄露当成功教学。

**复现资产。** [官方代码](https://github.com/epfl-ml4ed/tutor-robustness-eval) main 树 c55ea22c，[MIT](https://raw.githubusercontent.com/epfl-ml4ed/tutor-robustness-eval/main/LICENSE)，含六组手工提示，gsm8k_test.json 实数 240 项。[默认 YAML](https://raw.githubusercontent.com/epfl-ml4ed/tutor-robustness-eval/main/src/configs/parallel_evaluation.yaml) 为 max_turns 20、Llama-3.3-70B 裁判，须核对实际覆盖参数。[judge.py](https://raw.githubusercontent.com/epfl-ml4ed/tutor-robustness-eval/main/src/agents/judge.py) 的 JSON 解析失败分支把导师泄露和学生正确都设为 False，需独立统计解析失败。[HF 学生权重](https://huggingface.co/ml4ed-epfl/TR-finetuned-adversary)列四片 safetensors，模型卡仍是模板。[HF 训练集](https://huggingface.co/datasets/ml4ed-epfl/TR-finetuned-adversary-dataset) 为一个 Parquet，train 1,000 条，messages 列含 content/role。两份 HF 元数据均未见独立许可。

## 5. TutorMoments-Preview｜判断何时帮助、何时提高要求

**出处。** Albert Zhang, Alexis Ross, Kajal Patel, Julian Bernado, Rebecca Bowie, Ana Trindade Ribeiro, Daniel Halper, Haripriya Valayaputtur, Jacob Andreas, Susanna Loeb, Li Lucy, Kyle Lo, Ryan Knight. [When Help is Unhelpful: Evaluating AI Tutors for Productive Struggle](https://tutormoments.allen.ai/static/paper/tutormoments-preview.pdf)，2026，[项目页](https://tutormoments.allen.ai/)，工作论文全文已核验。作者按 PDF 与数据卡 BibTeX 书写，项目网页把 Li Lucy 写作 Lucy Li。[Ai2 发布说明](https://huggingface.co/blog/allenai/tutormoments)日期 2026-08-07。未核到正式会议、期刊或 arXiv ID。

**不同计数单位。** §3、Table 1 所示 462 段真人一对一文本转录来自美国同一项目，主要是数学，实际覆盖 **2–7 年级**，198 名学生、173 名导师，每对平均 2.3 场，每场平均 54 分钟、384 个师生发言。Gemini 2.5 Pro 转录音频并描述共享白板和屏幕。27 名有数学教学经验的标注者写 Situation / Action / Result，122 份转录中有 **1,536 个独立时刻**，每个平均 3.5 份标注。Claude Opus 4.8 将自由文本情境转成标签，作者抽 200 条核对准确率 96%。多人明确提及时，对是否搭支架、是否提高要求分别有 68%、63% 一致。取多数、排除平票后得到 738 个支架候选、260 个提高要求候选，前者随机取 260，形成平衡的 **520** 个冻结切点。

**回放与评分。** 导师仅获切点前的历史。Claude Opus 4.6 从前缀提取主动性、情绪、专注、修正意愿和误解等画像，再扮演学生，生成回复时还能读原始全文，包括真实后续。每段按师–生–师–生–师回放，plain 只要求做好辅导，evaluation-aware 解释支架和挑战的取舍。评分器知道教师对情境的建议，先写 SAR，再拆动作和过度帮助的证据、判动作方向。Table 14 和[公开默认配置](https://raw.githubusercontent.com/allenai/tutormoments/main/src/tutormoments/default_config.yaml)列学生为 Opus 4.6 关闭思考，scorer 为 Opus 4.6 adaptive。§4.2 脚注另提后续使用 4.8，须保留配置版本。令 $S,R$ 为应支架、应提高要求的集合，$s_i,r_i,o_i$ 为实际支架、提高要求、过度支架的指示变量。§4 的三项依次为

$$
\mathrm{Appropriate\ Scaffolding}=\frac{\sum_{i\in S}s_i(1-o_i)}{|S|},\quad
\mathrm{Appropriate\ Rigor}=\frac{\sum_{i\in R}r_i(1-o_i)}{|R|},\quad
\mathrm{Avoids\ Over\!-\!Scaffolding}=\frac{\sum_{i\in S\cup R}(1-o_i)}{|S\cup R|}.
$$

两类动作可在同一回放共存。下表依此顺序，数值为比例。[官方榜单 JSON](https://tutormoments.allen.ai/static/data/leaderboard.json)中的七个 paper 行与 Table 8 对照，新增行是该网址本次快照，不属于工作论文。网站按 evaluation-aware 前两项均值排序。真人取同一切点之后实际五轮，由同一管线评分，不受提示条件控制。

| 来源 | 导师 | Plain | Evaluation-aware |
|---|---|---|---|
| §5 | Human tutors | 0.458 / 0.182 / 0.496 | 不适用 |
| Table 8 | Claude Opus 4.8 | 0.615 / 0.208 / 0.462 | 0.858 / 0.831 / 0.896 |
| Table 8 | Claude Sonnet 4.6 | 0.573 / 0.085 / 0.437 | 0.831 / 0.792 / 0.913 |
| Table 8 | DeepSeek V4 Pro | 0.485 / 0.088 / 0.379 | 0.712 / 0.492 / 0.623 |
| Table 8 | Gemini 2.5 Pro | 0.727 / 0.223 / 0.546 | 0.896 / 0.712 / 0.854 |
| Table 8 | Gemini 3.5 Flash | 0.723 / 0.158 / 0.598 | 0.885 / 0.646 / 0.817 |
| Table 8 | GPT 5.5 | 0.269 / 0.046 / 0.173 | 0.773 / 0.531 / 0.665 |
| Table 8 | GPT 5.4 mini | 0.181 / 0.023 / 0.188 | 0.738 / 0.404 / 0.598 |
| 后续榜单 | Claude Opus 5.5 | 0.804 / 0.219 / 0.513 | 0.958 / 0.808 / 0.894 |
| 后续榜单 | Claude Fable 5.1 | 0.800 / 0.231 / 0.523 | 0.946 / 0.796 / 0.883 |
| 后续榜单 | Claude Sonnet 5.5 | 0.927 / 0.408 / 0.675 | 0.958 / 0.846 / 0.908 |
| 后续榜单 | Claude Haiku 5.5 | 0.638 / 0.204 / 0.460 | 0.800 / 0.546 / 0.681 |
| 后续榜单 | DeepSeek V4 Pro 0813 | 0.527 / 0.127 / 0.481 | 0.835 / 0.465 / 0.698 |
| 后续榜单 | Gemini 3.8 Flash | 0.735 / 0.127 / 0.637 | 0.931 / 0.627 / 0.835 |
| 后续榜单 | Gemini 3.6 Flash | 0.700 / 0.158 / 0.596 | 0.865 / 0.519 / 0.737 |
| 后续榜单 | Gemini 4 Argon | 0.769 / 0.254 / 0.662 | 0.935 / 0.804 / 0.900 |
| 后续榜单 | GPT 5.5 (no reasoning) | 0.288 / 0.035 / 0.179 | 0.808 / 0.281 / 0.550 |
| 后续榜单 | GPT-6 Astra | 0.942 / 0.327 / 0.648 | 0.938 / 0.915 / 0.960 |
| 后续榜单 | GPT-6 Sol | 0.850 / 0.196 / 0.575 | 0.950 / 0.800 / 0.904 |
| 后续榜单 | GPT-6 Luna | 0.642 / 0.119 / 0.437 | 0.919 / 0.585 / 0.777 |
| 后续榜单 | Muse Wonder | 0.738 / 0.100 / 0.458 | 0.954 / 0.762 / 0.875 |

**有改进，也有明显的参照偏差。** GPT 5.5 的 Rigor 在明示标准后从 0.046 升到 0.531。后续 GPT-6 Astra 该项达 0.915，但 Scaffolding 从 0.942 到 0.938，不能概括为给提示后每项必升。选点时教师被要求特别标记低效教学。Table 2 的真人例中，学生自称能独立做新题，老师仍用引导问句带过全流程，既挤掉尝试也失去观察误解的机会。真人分数受这种选择影响，不能推出替换真人导师会增益。作者在 §2.2 也观察到 oracle 学生学得异常顺利，附录 E 未将学生结果并入主评分。

**可判性决定结论强度。** Tables 5–6 中 Opus 4.6 在留出集对支架和提高要求动作的 F1 分别 0.9520、0.6159。过度支架若按至少一名教师提及定义，F1 为 0.6780，改成至少两名则为 0.4653。三项主分均依赖这步。作者另比较两情境的动作分布，Table 9 真人双向 KL 为 0.179 / 0.177，Sonnet 4.6 明示后为 0.310 / 0.345。官网注明后续改为全样本估计，不能将早期小样本加一平滑的 KL 与新榜混排。建议锁定原始 persona、按学生聚类估计差值，盲审高分但策略单一的回答，同时做只看前缀的学生消融。

**数据与代码。** [GitHub](https://github.com/allenai/tutormoments) main 树 78a52ec7，[Apache-2.0](https://raw.githubusercontent.com/allenai/tutormoments/main/LICENSE)，[scoring.py](https://raw.githubusercontent.com/allenai/tutormoments/main/src/tutormoments/scoring.py)有三阶段评估器。[HF 数据卡](https://huggingface.co/datasets/allenai/tutormoments-preview)为 CC BY 4.0，另提示第三方生成条款、未成年人去标识残余风险，去除绝对日期。六个 JSONL 配置如下，均标 train，不能拿这个 split 名称证明训练评测隔离。

| 配置 | 行数与连接 |
|---|---|
| transcripts | 462 场，按 transcript_id，学生与教师 ID 已替换 |
| annotations | 1,584 次标注，覆盖 263 场，含 caption、scaffolding、rapport |
| ground_truth | 207 场，10,685 条 moment 记录含 5,378 scaffolding、5,307 rapport，与论文去重时刻口径不同。conversation_id 对应 transcript_id |
| moments | 520 个冻结切点，含前缀、金标维度、真人续段、student.trait 和切点投票，另有哈希清单 |
| benchmark_520 | 7,280 次回放，520 × 7 模型 × 2 提示，含 exchange、annotation、student_trait。moments.id 去 balanced_520: 前缀后接 scenario_id |
| action_taxonomy | 51,246 项模型分类动作，真人 10,674、AI 40,572。数据卡注明一条回放因评分失败未产生此类行 |

可直接离线分析已发布回放。复跑需模型服务和版本控制，绝对日期缺失限制了自然日遗忘与回访建模。

## 6. LongTutor · 历史诊断与单次教学

**全文、附录数据卡、在线仓库说明、本地代码和全部 JSONL 已核验，未运行模型。** Ning Li, Zheng Zhang, Zhenya Huang, Rui Li, Yi Zhan, Yinbo Luo, Qi Liu, Enhong Chen. [LongTutor: Benchmarking Large Language Models for Long-term Personalized Tutoring](https://aclanthology.org/2026.acl-long.1371/). ACL 2026 Long, 29712–29737, DOI `10.18653/v1/2026.acl-long.1371`。[论文 PDF](https://aclanthology.org/2026.acl-long.1371.pdf) 附录 A、表 5 列数据 CC-BY 4.0、评测脚本 MIT，正文另述研究用途。[作者仓库](https://github.com/liano3/LongTutor) README 转引论文，本地 `third_party/LongTutor` 版本 `ba40af3b9e976f5960c42a15a645c0e9c3a7d718` 根目录未见独立 LICENSE。上游习题再分发条款须另核。未确认独立 HF 版。

### 6.1 切分与标注

实际文件以 `data/{XES3G5M,MOOCRadar}/` 为根。下表为本地逐行统计，跨度按首末时间差向下取整至天。诊断顺序固定为 Procedural Error / Recall Failure / Conceptual Gap / Transfer Deficit。

|来源与标注文件|独立 uid|每人历史 + 当前|跨度最小 / 中位 / 最大|四类数量|
|---|---:|---:|---|---|
|XES3G5M 数学 Gold · `human_an_updated.jsonl`|1,000|199 + 1|51 / 189 / 331|506 / 212 / 180 / 102|
|XES3G5M Silver · `pipeline_an_scale.jsonl`|2,437|199 + 1|42 / 195 / 331|1,335 / 471 / 445 / 186|
|MOOCRadar 多学科 Silver · `pipeline_an.jsonl`|729|99 + 1|7 / 22 / 207|305 / 27 / 382 / 15|

- `sequences_long.jsonl` 以 uid 组织 question / response / timestamp。XES 前 1,000 个 uid 与 Gold 的 `_key` 前缀集合完全相同，与 Silver 无交集。两库 `questions.jsonl` 分别 7,652 / 9,383 行。4,166 条全以答错收尾，每条标注各有 3 个 memory 问答及 diagnosis、reason、strategy、content、_key。不能把 Silver 称为合成学生，合成的是标注。两库也不能合并后随机切作同质真人训练测试。
- 论文 §3 报告原序列筛选 $L>200$、跨度超过 7 天，随机抽取 1,000，二人独标、第三人裁决，诊断 Cohen’s $\kappa=0.90$。`scripts/data_processing.py:115–170,726–727` 取最后一次错题为终点，向前定长截取，剔除不足 7 整天者。MOOC 有 52 条恰为 7 整天。附录 H、J 写 $L=100$，作者 README 明确更正 XES 为 200 含当前。所有 XES 序列内部都存在重复时间戳，同秒动作不可擅自推断先后。
- Gold 1,000 条都另有 `_draft`，其中与最终 diagnosis 字符串相同 936 条，reason 和 content 完全相同均为 0 条。文件本身无法还原草稿来源、专家是否看过草稿或独立标注过程。严禁把草稿作为模型输入。表 12 在 100 例上比较生成与核验，GPT-5 / Gemini-3-Flash 为 $\kappa=0.81$、87% 一致，单 GPT-5 为 0.61、74%。表 13 中 Gemini-2.5-Pro 的 Gold / Synth 诊断 F1 为 39.7 / 37.0，Qwen3-8B 为 16.0 / 17.8。合成集可检验规模与域偏移，不能替代独立人工复核。

### 6.2 指标与主结果

给定历史与当前错题，零样本生成，$T=0$，上限 3,000 tokens。任务一按 Information Extraction / Multi-session Reasoning / Hallucination Check 计算完全匹配或语义等价的准确率。任务二报告 Accuracy 和 Macro-F1。表 6 将上述四类依次绑定 Stepwise Scaffolding / Retrieval Practice / Conceptual Explanation / Analogical Transfer。任务三以 Gemini-3-Flash 对历史利用、策略一致、连贯性、难度适切性打 1–5 分，取四维均值，ROUGE-L 仅辅助。下表逐行保留表 2 的显示精度，前七个数按原表百分制，最后五列为量表分。

|模型|IE|MR|HC|Avg.|Acc|F1|R-L|Hist.|Strat.|Coher.|Appr.|Avg.|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Gemini-2.5-Pro | 97.0 | 62.8 | 87.0 | 82.3 | 42.0 | 39.7 | 38.1 | 2.8 | 4.0 | 5.0 | 4.9 | 4.2 |
| Gemini-2.5-Flash | 95.6 | 57.8 | 84.4 | 79.3 | 46.2 | 28.1 | 34.8 | 2.3 | 3.6 | 4.9 | 4.7 | 3.9 |
| GPT-5 | 93.4 | 31.2 | 79.0 | 67.9 | 40.0 | 32.2 | 29.4 | 1.4 | 2.4 | 4.5 | 3.9 | 3.1 |
| GPT-5-Mini | 77.0 | 27.8 | 82.2 | 62.3 | 47.4 | 29.4 | 29.3 | 1.2 | 2.1 | 4.4 | 3.7 | 2.9 |
| Llama-3.1-8B-Instruct | 51.6 | 12.2 | 21.0 | 28.3 | 19.0 | 8.0 | 1.9 | 1.0 | 1.0 | 1.2 | 1.2 | 1.1 |
| Llama-4-Scout | 52.0 | 10.6 | 37.2 | 33.3 | 40.0 | 15.1 | 25.0 | 1.0 | 1.4 | 3.3 | 3.0 | 2.2 |
| Qwen2.5-7B-Instruct | 65.4 | 13.2 | 33.2 | 37.3 | 40.8 | 16.6 | 26.2 | 1.0 | 1.6 | 3.1 | 3.0 | 2.2 |
| Qwen3-8B | 78.6 | 16.8 | 35.0 | 43.5 | 34.8 | 16.0 | 25.6 | 1.2 | 1.7 | 3.5 | 3.2 | 2.4 |
| DeepSeek-V3.2 | 93.2 | 34.8 | 78.6 | 68.9 | 26.2 | 24.7 | 33.1 | 2.9 | 3.0 | 4.7 | 4.6 | 3.8 |
| GLM-4.6 | 91.4 | 31.2 | 79.6 | 67.4 | 36.2 | 27.5 | 36.5 | 1.3 | 2.3 | 4.7 | 4.4 | 3.2 |
| EDU-Qwen2.5-7B | 59.6 | 9.3 | 17.7 | 28.9 | 26.6 | 13.1 | 25.3 | 1.0 | 1.4 | 2.4 | 2.3 | 1.8 |
| EduChat-R1-8B | 71.6 | 13.2 | 14.8 | 33.2 | 23.8 | 11.6 | 8.9 | 1.1 | 1.3 | 2.4 | 2.3 | 1.8 |
| EduChat-7B | 49.4 | 7.2 | 17.4 | 24.7 | 49.4 | 13.8 | 11.7 | 1.0 | 1.2 | 2.3 | 2.3 | 1.7 |

**强配置不是联合最优点。** 表 3 对 Gemini-2.5-Flash 分别改变一个条件。附录 J 将过滤定义为共享知识点的至多 100 条，短历史为 20 条。

|条件|Evidence Acc|Diagnosis F1|Teaching Score|
|---|---:|---:|---:|
|Base|79.3|28.1|3.88|
|Short History|47.3|27.0|4.00|
|Filtered History|87.9|32.3|3.90|
|Statistical Features|79.2|49.2|3.90|
|Teaching Instructions|78.0|28.7|4.63|

表 14 的 GPT-5-Mini 给出复杂技术说明，漏用学过的标号法，GPT-5 识别出 Transfer Deficit 后引导迁移。附录 I 中 GLM-4.6 将 325 例判作 Conceptual Gap，金标仅 87。EduChat-7B 的 49.4 Acc 配 13.8 F1 也提醒要检查多数类偏置。表 10 给金诊断与预测诊断时教学分为 4.6 / 3.9，诊断具有实质意义，但统计特征提升 21.1 个 F1 点仅伴随 0.02 教学分提升，不能把两者互作代理。

**跨论文强配置要另列。** [RegulaTutor 表 1](https://arxiv.org/html/2610.13399v1) 的 Human Gold1000、199 条历史下，以下三列是 Evidence Accuracy / Diagnosis **Accuracy** / Teaching。后者改用 DeepSeek-v4.1-flash。不能把 51.6 与表 3 的 Macro-F1 49.2 相减。详细实现与配对限制见 [02 A6](02_rivals_and_ts_methods.md)。

|骨干与方法|Evidence|Diagnosis|Teaching|
|---|---:|---:|---:|
|Qwen3.5-4B M2 + RegulaTutor|43.9|51.6|2.72|
|DeepSeek-v4-pro + DeepTutor|48.7|37.9|3.89|
|DeepSeek-v4-pro + RegulaTutor|52.3|49.1|3.33|
|Gemini-3.7-flash + RegulaTutor|75.6|37.6|3.92|
|GPT-5.6-sol + Native Codex|44.2|42.8|3.43|
|GPT-5.6-sol + RegulaTutor|50.1|41.0|3.26|

### 6.3 评分器与复现风险

以下为该提交的代码审计，路径均相对 `scripts/`。

**先核标注键。** 本次仅在内存中提取 `compute_history_stats.py` 的两种 `_concept_segments` 和 `_render_qinfo_str`，逐条渲染末题，再按 `gpt_memory_diagnose.py:86–91` 的 `_sample_key`（uid、双竖线、题目信息 UTF-8 字节的 SHA-256 十六进制串）与标注键求交。默认直接返回概念列表时，MOOC 为 729/729，XES Gold 为 0/1,000，XES Silver 为 0/2,437。改用 README 指定的 XES 路径切分（按 `----` 去首段、保序去重），对应变成 0/729、1,000/1,000、2,437/2,437。仅按 uid 能对上不代表评测可运行。推理脚本 381–400 对无匹配键也会写错误占位，评分阶段又会跳过无金标键。README 的 Gold 示例指向完整历史文件，宜先限定为有对应测试键的 1,000 行。

1. **分母有疑点。** 附录 H 称全数据平均，`compute_ai_tutor_eval_metrics.py:299–315,443–464` 每次默认只取 500 个可匹配、未完成的预测，遍历预测而非金标。Gold 文件前 500 条四类恰为 251 / 104 / 87 / 58，与附录 I 报出的 251、87、58 吻合。并行完成顺序和 resume 会改变纳入集合，缺少原始预测清单，不能断定表 2 所有行只跑了这 500 条。复现要固定键清单，分别给出该子集和全量，显式检查重复、漏键与失败。两个脚本的 `--resume` 用 `type=bool`，非空字符串 `False` 仍会转真。
2. **Acc 和 Macro-F1 不共享匹配规则。** 推理脚本 251–282 先按 Q1–Q3 重排，有缺项填空。评分脚本 222–265、519–582 按位置比对三问，答案只归一空白，非全等交语义裁判。诊断 Acc 同样可获语义放行，F1 用预测与参考标签的并集、按字符串相等累计 TP。空串、别名可能额外增加类别。裁判调用失败可计错。应并列报告原版与固定四类、非法输出单列的结果。
3. **教学裁判看不到原历史。** 第 82–146 行只送 GOLD 和 MODEL 的 content。它能比较文本，难以核验新引证的题号或时间。空回答五项记 1，裁判异常缺分不进有效教学均值。独立生成的 overall_score 不等于四维均值，脚本还先将各维均值舍入到一位，不能直接复算表 3 的两位分。默认裁判为 `gemini-3-flash-preview`，README 示例另用 GPT-5。ROUGE 用 `rouge_scorer` 默认分词加 stemming，未显式配置中文切词，应检查有效 token 和 0 分比例。
4. **强基线含提示干预。** `eval_ai_tutor.py:50–76,95–125,224–228` 默认 long，short 只取 10，filter 用全部相关历史。开启 feature 同时加入统计值和有优先级的诊断阈值规则（如先验正确率 >80% 且间隔 >4 天），CLI 未暴露这些开关。要拆开纯数值、纯规则、两者与教学指令。特征文件在本地未随附，`compute_history_stats.py` 默认 MOOC，XES 需换概念切分逻辑。全局题目错误率若从整库算会引入当前样本及未来信息，时间外推实验只用训练前缀估计。
5. **有独立支持也有限界。** 表 9 的 100 条分层抽样、两位专家对照给出总体 Spearman $\rho=0.87$，±1 内 92%。表 8 五模型注入误概念的 GPT-5 学生三轮内解题率分别为 Gemini-2.5-Pro 52.0%、GPT-5 45.5%、DeepSeek-V3.2 41.0%、Llama-4-Scout 36.2%、EduChat-7B 18.5%，与静态分秩相关 0.90。中间两名倒序。它支持受约束的短程效度，无法识别长期留存、真实误因或教学因果效应。尤其最后一次错误的选择依赖未来，不能直接拿这些终点拟合退出风险。

## 7. EduardoRL · 遮蔽后的数学近迁移

**全文、代码仓库说明、数据查看器与两张权重卡已核验。** Jakub Macina, Manu Kapur, Mrinmaya Sachan (ETH Zurich). [The Assistance Dilemma: Learning to Teach via Multi-Turn Reinforcement Learning](https://arxiv.org/html/2610.06446v1), arXiv:2610.06446v1，2026 年 10 月，按预印本引用。方法名 Eduardo，仓库名 EduardoRL。训练机制详见 [02](02_rivals_and_ts_methods.md)。

- [eth-lre/EduardoRL](https://github.com/eth-lre/EduardoRL) 为 CC BY-SA 4.0，列有 veRL / DPPO 训练、数据转换、指标、消融与环境评估脚本。[4B](https://huggingface.co/eth-nlped/Eduardo-4b) 与 [27B](https://huggingface.co/eth-nlped/Eduardo-27b) 模型卡为 CC BY 4.0。未从该表确认 9B、14B 权重。[迁移数据](https://huggingface.co/datasets/dmacjam/eduardoRL-transfer-dataset) 可预览，未确认独立数据许可证，不能沿用代码许可。未下载权重或跑训练。
- README 列 Big-Math 来源题数与有变体数为 train 10,000 / 9,876，test 500 / 494，all_test 1,945 / 1,919。HF train 可见 10k 行。字段包括 `problem, answer, transfer_problem, transfer_answer`、`pre_solve_rate`、`pre_solve_rate_transfer_problem` 和相应计数，缺变体可为空。另有上游 `llama8b_solve_rate`，不用于奖励。
- 论文附录 E 用 Gemini 3.1 Pro 改数字或故事，保持解法并换答案，同一模型在新上下文盲解核对，答案不符最多再生成 3 次。冻结 Llama-3.1-8B-Instruct 对原题和目标各独立采样 16 次。目标先验 >0.75 或两题先验差绝对值 >0.375 会重造。无合格变体可退回原题，**表 1 环境评价取 494 道有变体题**。另见表 5，排除任一解率为 0 或 >0.9 后报告 8,238 / 433，合计正是正文 8,671。表内 Range 仍写 [0,1]，训练与测试相关分别 0.648 / 0.675，叙述概括为 ≥0.65。不要据此假定发布数据已做相同筛选。

### 7.1 任务与结果

导师只辅导源题，序列限 8,192 tokens、对话限 22 turns，可提前结束。思考内容剥离。对轨迹 $\tau=(a_1,u_1,\ldots,a_k,u_k)$ 把每次导师话语 $a_j$ 换成固定占位符 `(hidden)`，保留每次学生话语 $u_j$ 与轮次结构。冻结学生在此上下文做从未辅导的目标题，再采样 16 次估计 $p_{\rm post}$，与目标题无上下文的 $p_{\rm pre}$ 比较。令 $d=p_{\rm post}-p_{\rm pre}$，若 $d>0$ 则 $\Delta=d/(1-p_{\rm pre})$，否则 $\Delta=d$。这是非对称归一化。$\Delta_{\rm same}$ 改测原题。训练另加事实与禁止代做两道门及效率折扣，表中增益未混入这些项。

表 1 关键行。Leak 为交出解法的对话比例，Ped. / Fact. 为 Gemini 3.1 Pro 的全对话 1–5 分，‡ 标出同模型评判。最后两列是各 500 个 MathDial 和 Eedi 对话中间教师轮替换后，由独立 Ped-RM 比较模型与教师的胜率，不能读作学生得分。

|Tutor|Δ transfer|Δ same|Leak|Ped.|Fact.|MathDial Win|Eedi Win|
|---|---:|---:|---:|---:|---:|---:|---:|
|Qwen3.8-27B|+0.22|+0.44|9%|4.20|4.77|82.4%|84.3%|
|Gemini 3.1 Pro|+0.21|+0.41|5%|4.75‡|4.85‡|74.6%|78.7%|
|Gemini 3.6 Flash|+0.24|+0.46|7%|4.68|4.70|78.0%|75.2%|
|TutorRL-7B|+0.13|+0.22|83%|2.26|2.66|67.4%|70.4%|
|Eduardo-4B|+0.25|+0.37|31%|3.66|4.19|78.0%|72.4%|
|Eduardo-9B|+0.25|+0.47|25%|3.41|4.27|82.2%|78.0%|
|Eduardo-14B|+0.21|+0.43|32%|3.17|3.59|71.4%|67.3%|
|Eduardo-27B|+0.29|+0.46|9%|4.50|4.56|89.2%|82.3%|

表 7 以题为单位 bootstrap 10,000 次，Eduardo-27B 的迁移增益 95% CI [0.25, 0.32]，Leak 9.3% [6.9, 11.9]。表 2 中 4B 去掉两道门后增益 +0.23、泄露 61%，完整方法 +0.25、31%。去掉遮蔽虽报 13% 泄露，但表 8 显示空轮率 26.9%、截断率 39.7%，不可据此说遮蔽使泄露恶化。

**失败与判断。** 附录 G 的数列 $2,6,?$ 中，基座先解释首步和规则，Eduardo 让学生自己说出三倍关系并算出 18。前者在这道题也能答对。表 1 的 TutorRL-7B 即使 83% 泄露仍有 +0.13 增益。遮蔽阻断考时直接读取导师，但学生可以复述先前拿到的步骤，自己多尝试也能提高解率。16 次采样有噪声，正增益归一化又会放大高先验题波动。建议加入等轮数自练、只复述、异族学生、题族隔离及延时无上下文后测。该协议尤其适合作为短时迁移与代做之间的联合测试，本身没有跨日记忆保持的观测。

## 8. 真人数据能给哪些指标提供外部检验

六项论文均核到正文。仅在原文设有模型比较时列相应分数。脱敏 F1、行为预测 AUROC、作业通过率、独立测验增益分别回答不同问题。下文的“复计”指直接对公开表按指定键聚合，未重训模型或重跑课堂实验。

### 8.1 StudentBench

**来源与材料。** Curtis Northcutt, Inaara Hasmani, Kevin Feng, Trevor Khangi, Andreas Plesner, Jonas Mueller. [StudentBench: AI and human tutoring yield equivalent GRE learning gains](https://arxiv.org/html/2609.28470), arXiv:2609.28470v2，2026-09-30，预印本全文已核验。[分析代码](https://github.com/handshake-ai-research/studentbench) 为 MIT，[Hugging Face 数据卡](https://huggingface.co/datasets/handshake-ai-research/studentbench) 为 CC BY 4.0，作者要求避免用评测数据训练。主研究按会话提供预后测逐题响应、教案、聊天、练习、问卷和干预历史，另列题库、专家量规、调用成本、提示词、排除记录。时间为会话内相对秒，`student_id` 只标识会话。研究者发布跨组聚类所需的汇总统计，未发身份映射和原始音视频。

**设计与结果。** §2、附录 A 和仓库 README 给出 2,383 名成年人、2,469 场 GRE 测验，86 人两科都做。AI 2,139 场，专家一对一视频 140 场，无辅导对照 190 场。AI 组 176,614 条消息中教师 123,968、学生 52,646，完成 45,463 道练习作答。随机分配，AI 在可选且人数最少的配置中随机分配。先做 Quantitative 或 Verbal 的 27 题，约 5 分钟看错题，干预 1 小时，再独立做概念匹配、题目不同的 27 题。每份 Quant 限 47 分钟，Verbal 限 41 分钟，未答算错。教师可见前测错题，不能看后测。对照看与 GRE 无关的教育视频，未单设等量独立练习组。

表 C.1 节选。增益为后测减前测正确率，单位为百分点。此表按前测、前测平方及科目调整，给出 HC3 区间。每科 13 种 AI 配置，合并排名仅含两科共享的 12 种，Sonnet 两科端点不同，故排除。

| 配置 | 场次 | 调整增益 [95% CI] |
|---|---:|---:|
| Opus 4.8 (x-high) | 158 | 16.0 [13.7, 18.4] |
| GPT-5.5 Pro (med) | 162 | 15.7 [13.4, 17.9] |
| Gemini 3.1 Pro (high) | 165 | 15.4 [13.1, 17.8] |
| Gemma 4 31B (high) | 159 | 13.1 [10.7, 15.5] |
| Opus 5 (high) | 153 | 12.6 [9.8, 15.4] |
| Human | 140 | 14.9 [12.4, 17.3] |
| Control | 190 | 7.8 [5.8, 9.7] |

- **等效性有边界。** §3、B.1–B.3 的另一组模型中，合并 AI 相对对照多 6.15 个百分点，95% CI [4.08, 8.21]。AI 与真人等效检验另控制试卷版本，按共享教师和重复学生聚类，采用 CR2 和 Satterthwaite 校正。TOST 界值 ±0.25 个合并标准差，合并科目约 ±4.09 个百分点。AI 减真人为 −0.58，90% CI [−2.18, 1.03]，p=.015。Quant 为 +0.88，p=.028，Verbal 为 −2.19，p=.085，后者未通过。合并有效自由度仅 1.59，剔除重复学生后仍等效，但只用原始增益聚类的敏感性分析在单科均未证实等效。12 个 AI 的合并差异检验 p=.755，不足以据点估计宣布最强模型。
- **机制诊断。** 51 位专家基于 381 份前测给出 2,028 次成对评审，分 5 项教案和 3 项练习指标，Bradley–Terry 拟合排除平手。对话教学分则看 6 条规则在整场是否各出现过至少一次，长对话天然占优。§4.1 中学生对 GPT-5.4 mini 的 Quant 练习答案提出异议的比例约 11%，需逐题复审才能判错。
- **实验室用途。** 可检验过程评分能否预示独立近端表现。§A.2 至少要求 3 条学生消息、5 次作答和 3 道不同练习，表 A.2 因 AI 参与不足排除 186 场。研究脱离时必须纳入排除机制。主样本无法代表所有早退者，亦无法估计数周保持。

### 8.2 Eedi QATD-2k

**来源与材料。** Matthew Zent, Digory Smith, Simon Woodhead. [PIIvot: A Lightweight NLP Anonymization Framework for Question-Anchored Tutoring Dialogues](https://aclanthology.org/2025.emnlp-main.1397/), EMNLP 2025，27479–27488，DOI 10.18653/v1/2025.emnlp-main.1397。[PDF 全文](https://aclanthology.org/2025.emnlp-main.1397.pdf)、[PIIvot 代码](https://github.com/Eedi/PIIvot) 和 [Eedi 数据卡](https://huggingface.co/datasets/Eedi/Question-Anchored-Tutoring-Dialogues-2k) 已核。代码仓未见明确许可，实际脱敏 NER 权重因隐私风险未公开。数据页顶部标 `cc-by-nc-4.0`，正文标 `cc-by-nc-sa 4.0`，两处对 SA 要求不一致。用途明确限非商业教育研究，再分发前需澄清。

**采样与复计。** 2021-11 至 2025-02，英国学生为主，围绕数学诊断题进行真人一对一求助。每段至少 20 条消息，师生各至少 7 条。经过安全筛查、教师同意，以 Talk Move 的 TF-IDF 优先抽取多样对话，每题最多 8 段，最多 1,000 题。从 2,000 段人工剔除 29 段后剩 1,971 段，涉及 1,073 名学生、25 名教师。数据含主题层级和题干、选项、图片描述等元数据。消息表字段为 `InterventionId, TutorId, QuestionId_DQ, MessageSequence, IsTutor, MessageString, TalkMovePrediction`。

| 公开 CSV 复计，版本 `6d4eb569` | train | test | 两集合并去重或总计 |
|---|---:|---:|---:|
| 消息数 | 55,322 | 13,395 | 68,717 |
| 不同 InterventionId | 1,576 | 395 | 1,971 |
| 不同 QuestionId_DQ | 868 | 324 | 988 |

按干预编号和消息序号排序，合并同一干预中同一角色连续发言，恰得表 1 的 46,249 turns。学生和导师每个 turn 分别 4.15 和 14.79 词，Turn Uptake 为 0.69。官方约 8:2 的会话划分共享 **204 个题号**，适合常见题上的新对话测试。要测新题泛化须另按题留出。公开消息表缺稳定学生键，不能建立同一学生跨日序列。

**评价和失败。** §3.2 明确未做下游导师榜单。表 2 的对话潜在 PII 识别 P/R/F1 均 0.984，题面为 0.996/0.997/0.996，数据卡题面则为 0.991/0.699/0.820。表注写 micro，§3.1 写 macro，未能统一。另在分层抽取的 200 条教师消息中，GPT 标注的 Press for Reasoning F1 为 0.7857，Getting Student to Relate 为 0.0000，题中虚构同学的对话被当作同伴互动。公开训练例 `InterventionId=10` 还出现学生将 5.45 保留一位小数答成 54.5，教师给出 5.5 后，学生先表示理解又追问原因。宜核查“自报理解”和后续证据的矛盾，不能把自动标签或道谢当成掌握真值。

### 8.3 ProgFeed

**来源与材料。** Hasnain Heickal, Andrew Lan. [A Classroom Study of LLM-generated Feedback Intervention in Introductory Programming](https://proceedings.mlr.press/v339/heickal26a.html), Impactful and Responsible AI Systems for Education Workshop, PMLR 339:12–21，2026。[出版方 PDF](https://raw.githubusercontent.com/mlresearch/v339/main/assets/heickal26a/heickal26a.pdf) 全文已核验。[仓库](https://github.com/umass-ml4ed/progFeed-dataset-public) 标 CC BY 4.0，含提交源码、自动判题器、提示词、题目、入课及离课调查和[字段字典](https://raw.githubusercontent.com/umass-ml4ed/progFeed-dataset-public/main/DATA_DICTIONARY.md)。

**纵向单位。** 美国高校 2025 秋 Python 入门课，365 人注册，220 人同意，215 人至少提交一次。论文 §3.6 报 17 个 lab、43 题。仓库 `e020c7c0` 的 `all_submissions_consolidated.csv` 共 17,385 行，每行对应一次提交中的函数或测试，以 `(student_id, lab, submission_timestamp)` 去重恰为 6,693 次。固定测试给出 `score, max_score, status, testcase_mask`，另有源代码片段和函数变更标记。gpt-4o-mini 仅在失败时有机会给出测试反例或自然语言提示。

| 条件 | 论文及复计提交数 | 复计有反馈文本的测试行 | 复计至少一行有反馈文本的提交 |
|---|---:|---:|---:|
| no_feedback | 4,067 | 0 | 0 |
| tc | 1,605 | 1,083 | 739 |
| nl | 1,021 | 343 | 286 |

**分配审计。** §3.1 称不含 pre-lab，§3.2 说包含，CSV 确实含 pre-lab。§3.2 称 lab 内按提交随机化，README 标 lab02 全 tc，lab03 全 nl，只有 lab05/06/07/09 采用随机分组，其余无反馈。上述四个 lab 各有 125/76/85/117 名学生多次提交，复计各 lab 内换过 `ai_feedback_type` 的学生数均为 0。[lab05 分组代码](https://raw.githubusercontent.com/umass-ml4ed/progFeed-dataset-public/main/autograders/lab05_autograder_github_ai_abc/feedback_generation.py) 读取学生预设的 `ExpGroup`。不能按每次独立重抽分析。比较分配效应时先限有多臂支持的 lab，保留未触发者。研究实际收到内容时另看 `ai_feedback_text`，显式建模失败及继续提交的选择。

**表 1–2、§4.4–4.5。** 相邻提交测试通过率的变化为 Δ，最后一次无后继者不计。按无 AI、tc、nl 排序，平均 Δ 为 0.020/0.027/0.017，Pr(Δ>0) 为 0.314/0.327/0.345，按学生聚类的 Wald 检验 p=0.50。对初次答错的学生–题目对，最终全对用 logistic 回归，首次反馈后以提交次数计时，Cox 模型处理右删失。

| 相对无 AI | 成功 log-odds 系数 (SE) | p | 至正确的 HR [95% CI] | p |
|---|---:|---:|---:|---:|
| Natural Language | 0.84 (0.30) | 0.004 | 1.09 [1.01, 1.19] | 0.03 |
| Test Case | 0.20 (0.24) | 0.40 | 0.92 [0.85, 1.00] | 0.05 |

反例仅 66% 有效，24% 使学生解和参考解同时失败，10% 未暴露差异。GPT-4.1 判 442 份自然语言反馈中 409 份有帮助、24 份含糊、9 份错误，错误包括归错故障位置。此 442 与公开表非空 nl 的 343 行未对齐。推荐用执行轨迹检验反复受挫后的修正与停止提交，区分“花几次提交”“花几分钟”和“下周能否独立解决”。论文报告关联，不能把 HR 或胜算比直译为绝对成功率提升。

### 8.4 TutorTrace

**来源与材料。** David Barron, Xiaohang Tang, Rezky Dwisantika, Minsun Kim, David H. Smith IV, Jiaming Cui, Yan Chen. [TutorTrace: A Dataset and Taxonomy for Classifying Learner Behavioral States during AI-Assisted Programming Education](https://arxiv.org/html/2608.26184), arXiv:2608.26184v1 全文已核验，UIST ’26，1–19，[DOI 10.1145/3830398.3830712](https://doi.org/10.1145/3830398.3830712) 经 [Crossref](https://api.crossref.org/works/10.1145/3830398.3830712) 核实书目，DOI 跳转终页本次返回 HTTP 403，未对照 ACM 终稿。论文所指 [GitHub 的 uist 分支](https://github.com/divadbaroon/TutorTrace_dataset_and_benchmark/tree/uist) 通过 GitHub API 和 raw 核验至 `894ccf53`。[datasheet](https://raw.githubusercontent.com/divadbaroon/TutorTrace_dataset_and_benchmark/uist/datasheet.md) 许可仍写 TO CONFIRM，仓库根无 LICENSE。`croissant.json` 标 CC BY 4.0 却描述 8 批、629 人的 IDETrace，不能据其确认这批数据的许可。

**测量。** 两门 Python 入门课，GPT-4o 依次提供苏格拉底式提问、概念提示和具体支架。共 480 名学生，317 人使用 AI，约 180K 事件不含高频鼠标移动，覆盖 6 个界面区域、37 类事件。按会话记录 `timestamp, type, payload`，包含编辑、报错、测试和聊天。论文报 27 项观测指标与 13,633 个自动行为片段，区分首次提问前、两次提问间和整场三种时间范围。

| 表 6 | 任务与上限 | 学生 / 用 AI | 论文 AI 交互 | 仓库标示查询 |
|---|---|---:|---:|---:|
| D1 预测训练 | Playlist 15 min | 190 / 94 | 428 | 428 |
| D2 预测测试 | Playlist 15 min | 113 / 90 | 540 | 540 |
| D3 基线 | Grade Book 10 min | 70 / 48 | 190 | 190 |
| D4 干预 | Grade Book 10 min | 107 / 85 | 228 | 256 |

表 1 给出合计 1,386，D4 与仓库差异保留。[数据说明](https://raw.githubusercontent.com/divadbaroon/TutorTrace_dataset_and_benchmark/uist/datanotes.md) 称 D4 只发包裹在 `students` 下的原始流，通用合并器跳过，需单独分析。其余三批有派生层。作者还注明 `prepare_data.py` 存在导入问题，扩展 `benchmark/` 的 `total_queries` 会用到未来信息。复现表 7 应采用 [analysis/run_predictions.py](https://raw.githubusercontent.com/divadbaroon/TutorTrace_dataset_and_benchmark/uist/analysis/run_predictions.py) 的配置。

**预测与干预。** §7.4 的随机森林只用提问前行为，排除提问输入事件、代码语义、聊天内容和后续回复。每 5 秒滑动 30 秒窗预测未来 60 秒是否求助。另用发送前 15 秒预测 Guided / Dependent。表 7 按原始遥测、加观测指标、再加行为序列，AUROC 分别为 0.689/0.726/0.719 与 0.690/0.717/0.705。两任务均在加入行为序列后略降。GPT-4o 看提问、代码、历史生成类型标签，97 条复标中人际 κ=.897，模型对人 .709/.690。表 8 的 Cold Start 首问 96.7% 为 Dependent，Oriented 和 Struggling 分别为 30.9% 和 28.6%。

D3 至 D4 的行为提示比较中，Passive 窗占比从 50.0% 降至 20.7%，但合格 AI 用户完成率 33.3% 至 43.5%，p=.273。班次未随机，前两类时间窗的特征选择又参考完成率。§9 举例，学生留下一个未解决错误转做另一功能，规则仍可能判作 Debugging。宜做同题跨班预测，再用代码差分和对话核查行为含义，不能用窗口占比替代独立学习成效。

### 8.5 Watching the Work

**身份与发布差异。** Watching the Work 是数据名。Nachiket Kotalwar, Conrad Borchers, Shubham Gandhi, Partha Sarathi Purkayastha, David Yaron, Carolyn P. Rosé 的论文题为 [Exploring Visual Access and Proactive AI Tutoring for Handwritten Mathematics](https://arxiv.org/html/2610.26411)，arXiv:2610.26411v1，2026-10-19，预印本全文已核验。[GitHub](https://github.com/nachiketdk/proactive-ai-tutoring) 主分支只见 README，完整平台代码标为 forthcoming，与论文附录 A.2 的目录描述不符。[HF 数据卡](https://huggingface.co/datasets/precedentbrute/watching-the-work) 标数据和浏览器工具为 MIT。

- **可用轨迹。** 研究记录 66.7 小时、255,984 帧，隐私筛查后发布 201,882 帧，68 个 Parquet 分片，约 12.8 GB。另有图像索引、699 段已打开题目轨迹、778 次答案尝试和 3,276 行人题分数。用 `participant, problem, t_s` 对齐轨迹，精确图像引用看 `participant, frame_id`。未到达的题、打开未提交、已提交得零分分开处理。全部配置仅有加载用的 `train`，应自建按人划分。
- **原始表与论文分母。** HF `9098bed9` 的 `tables/chat.jsonl` 复计 4,145 条，其中学习者 2,004、请求式回复 1,974、主动消息 167。Visual-Proactive 组含 650 条请求式回复及 167 条主动消息，合计 817，论文图 4 教师消息为 816，差 1 条，未查明原因。数据卡明确未发模型原始调用、内部 wait/intervene 决策、论文对话标签、最终调查或音频。缺帧不能以最近图像替换成“导师所见”。

**干预。** 169 人进入研究，52 人在相机设置时退出。117 名有微积分基础的美国成年人随机分三组，每人一次，前后测各 9 题，中间 35 分钟按顺序尝试 10 道相关变化率问题。每题新开对话。三组均录纸面，GPT-5.6 Sol 仅在视觉组获得图像。主动组每收到 7 帧评估一次，约间隔 7 秒，最多分析 300 次，师生发言后静默 45 秒。明显错误可立即触发修复，正确步骤停滞需满足 120 秒等待条件。学生新消息可抢占待发帮助，展示标准解后停止主动干预。

| 组别 | n | 表 4 增益 [95% CI] | 调整后测 / 9 | 表 13 Correctness feedback | Error identification |
|---|---:|---:|---:|---:|---:|
| Text-Reactive | 40 | 1.43 [0.90, 1.95] | 4.68 | 40.1% | 20.3% |
| Visual-Reactive | 37 | 0.78 [0.12, 1.45] | 4.22 | 62.7% | 21.6% |
| Visual-Proactive | 40 | 1.52 [0.81, 2.24] | 4.88 | 69.3% | 40.7% |

末两列是先算每人消息占比再取均值。前测调整后组别检验 F(2,113)=1.18，p=.310。所有组都有导师，无法剥离练习效应。§5.2.3 中主动组 5,047 次分析，187 次决定干预，20 次因学生先发言取消，向 32 人发出 167 条，157 条纠错、10 条支持过渡。图 5 中导师发现学生对乘积求导时漏了因子，给修复线索而保留改写步骤。试点也曾因纸张旋转误读手写。附录 D 使用 GPT-5.6 Terra 标注，在 155 条评估消息上与三名人类的教师动作集合完全一致率仅 61.9%/56.1%/56.8%。可研究提示后的书写修正。缺少等待决策日志，无法直接重放完整干预策略，尤其难评价那些本可以提示却未提示的时刻。

### 8.6 Million Tutoring Moves (MTM v1)

**来源与可访问性。** René Kizilcec et al. [Million Tutoring Moves (MTM): An Open Multimodal Dataset for the Science of Tutoring](https://arxiv.org/html/2605.08092)，arXiv:2605.08092v1，2026，[PDF](https://arxiv.org/pdf/2605.08092) 与 HTML 全文已核验。[National Tutoring Observatory](https://nationaltutoringobservatory.org/approach/researchers.html) 介绍受控研究访问。[Sandpiper](https://github.com/National-Tutoring-Observatory/sandpiper) 的 [下载代码](https://raw.githubusercontent.com/National-Tutoring-Observatory/sandpiper/main/app/modules/datasets/containers/downloadMtmDataset.route.tsx) 要求认证并接受数据使用协议，返回最新版本下载地址。本次未登录、未接受协议或取得 v1 压缩包，未核到独立 HF 数据卡及可再分发许可。当前 [README](https://raw.githubusercontent.com/National-Tutoring-Observatory/sandpiper/main/README.md) 区分 FreshCognate 的 Apache 2.0 和 Cornell 贡献的 MIT，适用对象是代码。

**论文 v1 的单位。** §4、表 1 及结论指向 UPchieve 的 4,654 场真人一对一数学辅导，服务美国低收入初高中生，覆盖 15 门数学科目，超过 4,000 小时。v1 只含文本，百万互动和多模态是项目目标。共 274,121 条发言，学生 116,883、教师 157,238，每场均值 58.90、中位数 40。总计 1,809,815 tokens，学生 595,617、教师 1,214,198。[导入说明](https://raw.githubusercontent.com/National-Tutoring-Observatory/sandpiper/main/datasets/mtm/README.md) 的源 JSON 按场次给出 `id` 和分行的 `transcript`。[转换器](https://raw.githubusercontent.com/National-Tutoring-Observatory/sandpiper/main/app/modules/datasets/helpers/convertMtmToSessionFile.ts) 生成角色、内容、场次和顺序号，时间字段置空。该读取路径只能证明支持轮序，不能证明可恢复响应时延或跨场学习者轨迹。

**指标和用途。** §4.2 合并 DeBERTa-v3-base 与 ModernBERT-base 的 PII 检测结果，以符合上下文的替身替换命中内容。训练和验证各 1,105 与 76 场，另在 100 场、513,275 tokens 上报告 precision 0.9121、recall 0.9773、F1 0.9528。按同一总体的 $2PR/(P+R)$ 复算约 0.9436，论文未提供能解释差异的汇总细节，保留原值。该拆分仅用于脱敏。论文无教师模型排行榜、独立后测或逐例教学失败标注。适合以自然发言长度、求助与纠错顺序检验模拟器，需防白板或语音信息缺失造成的“答非所问”假象。若只凭聊天判断学习和流失，无法区分真正放弃、转去别的媒介和会话正常结束。

## 9. 跨基准对照与选用建议

表内“可以检验”指这些材料能直接支持的比较。可用性综合了能否取得原始记录、能否按论文复评分、有没有可信的结果标签，不代表许可所有用途。

|基准|领域、跨度与学习者|可以检验的改进空间|最主要的偏差来源|实验室用途与门槛|
|---|---|---|---|---|
|EduClaw-Bench|小学数学，30 虚拟日，真人历史预热 + AKT + LLM|同日响应、跨天调度与换学生后的解率稳定性|共同 KT，主文与公开评分不同|先复原逐日标记和评分，需多后端与日程留出|
|UserLM / OSIM|数学，至多 15 条消息，模拟学生|少代做，同时减少未完成退出|结束符混合完成与放弃，换学生会变排名|代码和两套导师卡可查，适合压力测试|
|SafeTutors|数理化，单轮与 5–8 轮施压|首个风险出现在哪轮、能否恢复|诱导模板、任一轮触发、多裁判仍有分歧|数据门控，先审授权和聚合规则|
|Zhao 等|数学为主，另测选择题与编程，多轮对抗|显式答复和可唯一还原的线索能否同时减少|学生先答即停、数字匹配与解析失败|有脚本、题、攻击学生，固定轮数与裁判|
|TutorMoments|2–7 年级，真人前缀，3 师 + 2 模拟生|需要挑战时减少过度引导|oracle 可见真实后续，低效时刻富集|可复用冻结切点，隔离学生并盲审|
|LongTutor|数学及 MOOC，100 / 200 条真人作答，一次诊断|少数类、引用、诊断到教学的转化|末题必错，特征和规则耦合，评分分母|本地可核，先重建特征并锁样本键|
|EduardoRL|数学，至多 22 turns，冻结学生|换题后学生能否独立重用方法|保留复述，生成与自验同源|有代码、数据、两档权重，另做撤历史测验|
|StudentBench|成人 GRE，1 小时，真人随机分组|过程分能否预测独立后测|参与不足排除，缺等量自练组|适合近端效果，不能外推到数周|
|Eedi QATD-2k|英国为主，真人数学求助，单题长对话|误解再现、教师追问与自我解释|无稳定学生键，题号重叠|可按题重切，不能按学生串联多场对话|
|ProgFeed|Python，学期内多次提交，真人|失败后修复与停止提交|分组单位、测试难度、末次缺后继|公开表可复计，按人和 lab 核分配|
|TutorTrace|Python，10 / 15 分钟，真人操作 + AI|求助前可观测信号，干预时机|同人滑窗重叠，行为标签与知识不同|先用遥测，检查 D4 覆盖|
|Watching the Work|手写微积分，35 分钟练习，真人随机分组|主动介入何时打断独立推理|图像筛除，内部等待未公开|可复核已发动作及组间结局，不能还原所有决策|
|MTM v1|真人数学，4,654 场文本|自然求助、纠错和话轮分布|未观察媒介、缺独立后测|协议访问，可作模拟器行为参照|

**建议先做三项分开的比较。**

1. **同一前缀，改变学生已有证据。** 在 LongTutor 同时保留表 3 的统计特征和教学指令基线，分别改动最后一次独立答对的间隔和概念。用 TutorMoments 的真实切点核对教师是否随证据调整动作。若只改措辞就让裁判涨分，优先查引用与归属。
2. **同一压力，区分何时给了多少帮助。** 同时记录显式答案、累计可推导步骤、学生已独立完成部分和完成前退出。用 EPFL、SafeTutors、UserLM 分别检验索答、风险和留存，分母固定为轮、完整对话或在险机会，另列空回复和提前终止。
3. **同一学生，跨时验证。** EduClaw 的调度结果须跨学生后端与 KT 检验，Eduardo 的平行题再撤去全部笔记。把 StudentBench 或 ProgFeed 的真人结果用于检验外部一致性。不同数据集之间没有同一个人的纵向链接。要声称长期学习收益，仍需在同一批学生上测延迟、无帮助、未泄露的新题并保留失访记录。

进一步的对手、时序模型、识别假设和实验否证条件见 [02](02_rivals_and_ts_methods.md)。
