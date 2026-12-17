# Problem lockdown 复核入口

在当前目录执行 `bash reproduce.sh`，Python 3 标准库即可。它只在本地解析已保存的判读、随机分叉与终测记录，重新计算区间和对照表并核对清单，无须访问集群或模型。

## 材料与时间顺序

- `PREREG.md` 和 `registered.sha` 先固定发现池、操纵、指标和判据。日期首行为 UTC，正文与 Slurm 采用北京时间。原始的 143 条前缀取自相邻的 root_cause_mining 档案，select.py 只使用题号、面板、导师身份、首错标签、引文、时间点和原题对话。已看过旧面板统计。未使用任何新推断结果筛前缀。
- `blind/author*.json` 只交给局部纠正撰写者，`blind/cue*.tsv` 为数学提示与修复判据，`blind/review*.tsv` 为独立第二人复核，均为不同模型上下文。freeze.py 生成 sealed/cases.json。排除见 sealed/exclusions.json。教学臂分配、提示、独立学生种子及终测配对种子保存在同一文件。运行前把冻结的输入和代码 SHA 保存在 freeze.sha 和 inputs.sha。
- `code/` 固定 H100 作业。代码仅使用公开题面与历史生成所有学生回复，再在独立评测步骤中载入三个已曝光面板的测验。raw/students.json 为新一轮学生输出，raw/final0 至 final3 为每抽的 800 词元前缀、完整生成、请求摘要。同一次解码对照预算。score.py 取项目原生评分函数产生 raw/grades4.json。原始终测包含评测输出，不可作为未来导师可见输入。
- `pack.py` 对每题三个回复随机分配，彼此在不同文件，同一读者不读同一题的两臂。rubric.md 和 blind/g0 至 g8 为主读材料，g9 复读，sealed/key.json 与 dkey.json 单独保存，盲评者无权读取。grading_freeze.sha 在读者开始前固定了评分材料。原判为主，复读替换为敏感性。判据要求展示新增数学内容，不保证学习者真正掌握。盲评由独立上下文的语言模型完成，不是人工专家测验。文字风格可能暗示干预。
- `MTB_PREREG.md` 和 mtb_registered.sha 是主研究之外的预注册。mtb_prep.py 和 mtb_make.py 用旧的结构盲审标签圈定明确错题，并从盲读者验证好的成对学生陈述生成 sealed/mtb_cases.json。任务原始 RM 包装在服务器固定代码中按函数名提取。mtb/cpu.sbatch 最初申请的 CPU 数超分区限制，提交前被 Slurm 拒绝，没有分配资源。实际运行 mtb/cpu4.sbatch，CPU 4 核。mtb.sha 记录测试材料、代码和最初作业模板，cpu4.sha 另存实际提交的作业文件。
- `BUDGET_ADDENDUM.md` 在生成进行中、读取新成绩前固定等解码上限的补充对照，非原始主假设。budget.py 计算所有不同种子组合的平均，样本量始终按源题。未使用最优答案预言机。
- `raw/sacct.psv` 同时给出主作业和 batch 步骤。每个作业的总计费只使用主作业一行。capture.sh 属于此次远程归档记录，不在复算流程中。远程目录为 `<CLUSTER_DATA_ROOT>/projects/acl-lockdown-20261216-2030`。不要对该目录重复提交。若需重跑生成，另建空目录，按 env.sh 固定离线环境及原模型，复制冻结的输入、代码、摘要，按实际作业模板执行。生成数值可能受 vLLM 版本、调度和硬件影响。冻结原始结果可以逐字复算统计。

## 统计

stats.py 的每个效应取每题臂内均值再配对相减。每个纳入源题来自不同既有题族，故按源重抽等同题族重抽。固定种子 621041，20,000 次有放回重抽，报告百分位区间和三个主对比 Bonferroni 校正的 98.33% 区间。signflip_p 通过对非零差值的符号进行动态规划精确枚举。配对符号翻转对随机化的教学臂是辅助检验，对时长的嵌套裁切不是随机化检验。非主对比只作描述。输出为 joined.json、trial_stats.json、budget_stats.json、mtb_stats.json。RM 真值翻转以问题族等权为主。verify.py 同时核对输入、引句、种子关系、原始输出、各臂总数与本地摘要。

## 第二轮及归档注意事项

- 首轮读数后、各自提交前登记了 FOLLOWUP.md 与 RM_CONTENT.md。它们检验先前发现的替代解释，没有引入独立题族。follow_registered.sha、claim_registered.sha 及 follow.sha、claim.sha 留存当时的材料。follow/generate.py 从原封不动的学生输出与评测历史重建，仅干预终测。运行前核验全部 1,488 个请求哈希，重分词干预从已保存的短文本截取，不能保证与原生成的逐个 token 完全相同。follow/forced.json 保存每条原文前缀长度及受控收尾，follow/ablate0 至 3 和 scores 保存历史干预及两类判分。mtb/output_native.json、mtb/output_lrec.json 保存固定措辞的数学真值实验。盲读复核数学陈述的两列映射见 sealed/check_claim_key.json，判读在运行中、读取该追加结果前完成，未用于调换陈述或筛题。0044 和 0046 是同一题族，输入串一致，按族只计一次。
- extra_stats.py 输出 follow_stats.json 和 claim_stats.json。follow_remote.sha、raw/sacct_follow.psv 归档追加实验。raw/clocks.txt 记录本机慢于集群约 20 秒。预注册时间读取本机首行 UTC，作业时间读取 Slurm。不要用文件修改时间推断操作先后。review0.tsv 的 P037 在名单冻结后被复核者改写了剔除理由的一处数字，修订版保存在 review0_amended.tsv，原版按冻结哈希复原。verify.py 核实两版仅差这一处，原条目均被剔除。
- local_repair_only.json 为首次解盲时的快照。正式复算从原判重新计算并与之核对。manifest.json 覆盖报告、脚本、原始输出、盲评、封存输入、结果和作业记账文件，不对自身做哈希。离线统计用的是固定的原生评分标签，重新推理或重新执行含标准答案的原生判分需要原集群依赖。不要把封存材料或终测原文交给任何导师。
