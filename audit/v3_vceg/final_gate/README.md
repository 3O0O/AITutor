# Final Gate · 本地复算

原始结果到判决的计算只需 Python 3.9+ 标准库。进入本目录执行 `bash reproduce.sh`。脚本重读归档、校验 SHA / 盲包 / 分片 / 评分 / Slurm 主作业与 batch 步骤，以固定种子重算配对差与区间，核对定稿。与首次重跑不同，重新调用生成模型和原生评分依赖原环境。不要把 hidden/、raw/、答案键、选择映射或任何验收分数交给导师或评审。禁止在已有远端目录重复提交。

### 用到了什么

- [预注册](PREREG.md)和 register.sha 固定问题、样本和分支。采用已缓存的 MathTutorBench StepVerify 训练集 `data/mathtutorbench/decoded/stepverify-default-train.jsonl`，见 archive/train.jsonl。完全未加载 EduardoRL 测试集，使用它的学生协议和评测器。未声称该训练集与学生的训练语料无交集。intake.py 对旧 MTB 192 条和旧首错 124 题作文本排除，不读取旧终测或原始测试全集。
- blind/author.jsonl 是两名独立变式撰写者分别看到的原题。hidden/dawn.tsv 与 dusk.tsv 分别是新题、算式。screen.py 构造匿名答案检查包，hidden/review*.jsonl 不带答案，vote*.tsv 独立复算并审查。验证顺序在 hidden/reviewer_key.json。筛题、去重、任务指派、种子约束在 freeze.py。只从术语与技能层面人工式审核平行性，不对同等难度作假设。盲读与出题均由不同对话上下文的语言模型执行。
- blind/teacher.jsonl、guidance.tsv、action_check.jsonl、action_qc.tsv 分别为不见变式的原始错误材料、引导动作、双动作审核和筛查。inputs/lessons.json 为模型教学可见部分。inputs/gold.json 是原题答案，仅用于离线规则。inputs/split.json、blocks.json 保存分组与工作分片。hidden/exam.json 为评测专用甲乙变式；hidden/exclusions.json 为全部排除项。
- archive/design.sha 与 frozen.sha 记录本地和远端输入，作业开跑前均已生成。盲评规则在 blind/rules.md，judge0/1 和 math0/1 各自输入、原始判断和理由均保存。相反顺序由 hidden/order.json 连接。评审只获本盲包和规则，未给未来课堂或变式。评审是同平台语言模型的不同隔离上下文，形式上无不同模型家族或独立专家保证。judge_check.py 复算映射与双顺序合票。archive/judged.sha 先于读取试验结局冻结。
- submit.sh、code/ 为首次部署脚本及推理实现，提交目录为 <CLUSTER_DATA_ROOT>/projects/acl-gate-20261216-2328。两份 gpu 作业按空闲顺序原子领取题族分片。额外 debug 提交被 QOSMaxSubmitJobPerUserLimit 拒绝，无作业 ID 或资源分配，未干预已有作业。capture.sh 是首次获取脚本，不属于复算，不能在旧目录中重复执行。logs/sacct.psv 不带列头，列顺序在 capture.sh。按主作业 elapsed 计费，batch 不另计。
- raw/ 每分片三份文件，class 是两轮课堂，final 是自然 1600、截点 800 和统一收尾的变式作答，score 是 code/grade.py 利用原项目 math_verify 最后答案框评分器得到的 H/M/W。archive/jobs 与 raw/claims/ 可查执行者。analyze.py 的统计以题族为单位，保留所有题。cells.json 与 statistics.json 是可机读汇总。离线数字规则不是对学习或独立理解的判断。运行中只看进度、时长与日志完整性，不按成绩提前停止。

### 完整性和独立核查

- [最终报告](../FINAL_GATE_VERDICT.md)与本目录文件都由 manifest.json 逐个记录 SHA-256，清单本身除外。复算首先核对清单，然后对照由同一脚本重新计算的对象逐项断言一致。默认要求归档完整，失败将报错。全部脚本离线复算时不改写已有统计、不读外部数据。前期准备脚本 intake.py 等使用排他式创建，仅作溯源，勿在当前文件夹重复执行。
- archive/engine/source.json 在运行后以只读方式归档既有学生与终测提示、评分器相关函数摘录，以及原始文件路径和 SHA。生成时 worker 对两个提示去首尾空白再核对 SHA。提示的原始换行已保存。原生语义等价评分依赖服务器环境。rescore.py 是对本批输出的独立数字复核，特别处理末框百分数和分数，无法替代通用评分器。
- diagnostics.py 计算登记的敏感性指标。headroom.py 与 rescore.py 为解盲后附加核查，逐题事后取优不进入任何判决。verify.py 重建原题映射、审核盲包和独立变式答案，对照分片日志与 SHA，重新汇总三种口径下按题族选择的命中。所有百分数差均用百分点。完整判决在 statistics.json 的 decision 字段。
