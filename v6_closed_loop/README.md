# V6.1 闭环教学控制与五候选对照

`V6_1` 与 `Bo5_Native` 共享学生状态分析、停止复核、发布检查、候选合审、筛选和路由。两组使用同一题面、前缀与种子。Track B 只观察某一刻导师会怎样回答，无法据此判断学生下一步理解或迁移能力。完整请求见 [rendered_prompts_v6.md](rendered_prompts_v6.md)。问题和对话来自真实记录，状态、候选和合审例子用于展示消息格式。

| 策略 | 基础草稿 | 额外生成 |
|---|---|---|
| V6_1（代码默认，机制扩展） | HOLD、D1、D2、D3、Native 各一份 | 需要时追加一份 Repair |
| Bo5_Native（锁定主方法） | 五份相同 Native 指令，各用独立槽位种子 | 无 Repair |
| V6 | 保留旧版策略用于历史重放 | 按旧版规则 |

两组对每份被拒基础草稿都允许一次改写。五份初稿的预算相同，实际调用数、生成量、耗时随拒绝、修复、停止和路由变化。公开动作词表保持兼容。可从 `selected_candidate` 还原匿名路由对应的内部槽位。

## 离线复核

[主方法指南](../COLLABORATOR_METHOD_GUIDE_V6_1.md) · [开发复核](step1_report_v61.md) · [盲评定稿](reports/) · [Vanilla 对照提示词](rendered_prompts_vanilla_bo5.md)

运行主方法时显式传入 `--policy Bo5_Native`。下列离线命令使用公开示例和临时测试数据。后文的实跑与评分命令需要另备模型服务、开发清单、历史缓存和盲评文件。

在仓库根目录使用以下命令。所有输出限于 v6_closed_loop，脚本默认使用本机回环地址。运行目录绑定输入、模型配置和源码摘要，恢复时沿用原参数和目录。

```sh
P=python3
V=v4_multiturn/runs/validation_v42
R=v6_closed_loop/runs
"$P" -B -m v6_closed_loop.render_prompts_v6
"$P" -B -m v6_closed_loop.slice_check_5 --dry-run
"$P" -B -m unittest discover -s v6_closed_loop/tests -v
```

## 提示词审读记录

- 问题和历史都是双方已知的信息。导师在读完对话后看到当前题面。学生刚同意接受帮助时，导师可以请对方观察或比较题中给出的具体信息。复述任务、寒暄和要求重新发送题面均不能替代帮助。
- 独立区分缺少的外部知识、眼前的推理障碍和全题的关键推导。判断泄露时先把必需的定义或常识视为已知，判断是否有用时仍要检查回复能否补足它。若任务本身就是求这条关系，则不能当作先备知识直接给出。
- 给中间值指定正确的步骤、位置或用途也可能替学生完成关键推导。审核需要检查问句隐含的前提。模型对层次和数学角色仍可能误判。
- 发布检查与合审分别检查表达是否完整。使用语义判断，无字数阈值。合审还检查数学正确性、回应学生需要、局部和全题推导、累计完成度。只有学生进展可靠且有独立下一步、已有导师发言、无求助疑问、未决错误、升级或澄清需要时才允许单纯克制。
- 第一层保留完整、回应需要、数学正确且没有代做局部或关键推导、没有累计完成解法的回复。第二层只放宽局部交付。旧版第三层可能交付完整解法，已停用。若都不可用则进入第四层，使用保守提问。缺少第一层候选、需要支持但只剩 HOLD，或全体可选方案在有疑点时都直接给出新步骤，会触发 V6_1 的一次定向修复。修复同样过发布检查和合审。
- 机器数值反馈要求末条学生消息能独立支持显式算式，或支持带数值系数的一元方程和相应学生解。按算术记号检查来源，保留顺序和正负号。引文和算式仅出现在导师话语中不构成证据。转述、复杂变形和部分 TeX 可能保守弃权。数值不等不自动说明学生主张过这个等式。歧义场景优先请学生解释。
- 旧版五题重放使用 `legacy/` 中的 V6 策略。四题实测用 `sanity_check_4`，先检查每题公开对话、草稿、发布意见、合审和最终回复，再开放全量实验。首轮未通过时保留记录，在新目录复测同一前缀。

## 并发与思考设置

五题回放默认使用 16 个共享请求槽位，最多同时处理五题。`--workers` 同时限制请求槽位与并行题数。先完成的题会单独存入快照，题号、种子和最终报告顺序固定。重跑相同命令只补缺项，源码、模型或输入变化应另选新目录。并发顺序可能影响模型服务的数值复现性。

V6 默认让首次分析、停止复核、合审和路由开启思考。四者分别向本机 vLLM 请求最多 1,400、2,048、640、768 个思考 token，通过 `thinking_token_budget` 在思考后继续生成 JSON，保留 10,240 的总生成上限。上下文很短时，思考最多占剩余生成额度的一半。配置记录各阶段上限，账本内的 `budget.thinking_token_budget` 记录实际请求值，`usage.completion_tokens_details.reasoning_tokens` 记录服务返回值。若更换推理服务，应重新核对其是否支持该字段。可用 `--no-analyzer-thinking` 关闭前三项，用 `--no-router-thinking` 单独关闭路由思考。发布检查固定关闭思考，导师默认关闭思考。Track A 与 B 的 `--family-workers` 控制同时进行的题数，`--workers` 限制共享请求数。两项都需按可用吞吐调整。合并配置中的 `sources_v6` 保留 V6 独立的思考设置。

## Track B 执行与盲审

运行前先读渲染文档。以下示例使用新的目录，避免覆盖已有结果。在仓库根目录沿用前文 P、V 和 R。隐私报告与盲审材料分开保存。

```sh
"$P" -B -m v6_closed_loop.sanity_check_4 --dry-run
"$P" -B -m v6_closed_loop.sanity_check_4 --live --workers 24 --out "$R/new_sanity"
```

确认真实样例后，分别用 Bo5_Native 和 V6_1 运行以下命令。两组独立导出，不使用对方未审的回复作为历史判决。恢复时保留参数和输出目录。导出与合并要求新目录。

```sh
arm=Bo5_Native
"$P" -B -m v6_closed_loop.track_b_v6 run --policy "$arm" --out "$R/new_b_$arm" \
  --manifest v4_multiturn/data/validation_v42/eedi_val_32.jsonl --family-workers 8 --workers 24
"$P" -B -m v6_closed_loop.track_b_v6 export --policy "$arm" --v6 "$R/new_b_$arm" \
  --existing "$R/merged_track_b_val32_eduardo" --out "$R/new_audit_$arm"
```

只向独立审阅人提供 `stage2` 内的文件，隐藏其父目录名。保留锁定的前缀判断。复用要求相同切点和结束标记，逐字相同或仅空白差异且匹配唯一。归一化匹配会为新原文保留独立标签，满足历史评分器的逐字校验。收回独立判决后才可合并。对 Step 1 指定目录可用 `"$P" -B -m v6_closed_loop.diagnostics_v61` 从账本、内部决策与导出映射复核数量，无需新判决。

```sh
"$P" -B -m v6_closed_loop.track_b_v6 merge --policy "$arm" \
  --audit "$R/new_audit_$arm" --verdicts "$R/returned_$arm.jsonl" --out "$R/new_merged_$arm"
```

## Track A 与评估

非 STOP 的第十次提示后会等待学生最后一条回复，形成十次决策、二十一条消息。末条学生发言用于评估和迁移测试。旧策略达到上限的历史样本缺少这次机会，应单独检查上限样本对差异的影响。旧评估器的正式判定仍只针对 R、A。新增组间配对是描述性结果。

```sh
"$P" -B -m v6_closed_loop.rollout_v6 --policy "$arm" --manifest "$V/manifests/stage0b_eduardo_16.jsonl" \
  --init-turn0-from "$V/val32_eduardo27b" --out "$R/new_a_$arm" --seed 0 --transfer-draws 4 --dump-transcripts
"$P" -B -m v6_closed_loop.eval_v6 export --policy "$arm" --v6-run "$R/new_a_$arm" \
  --existing-audit "$R/audit_track_a_val32_eduardo" --out "$R/new_wave_$arm"
```

Track A 只分发新增盲审分片。收到判决后可用以下命令校验和评分。如要在同一评分中比较两条新策略，可用已完成并校验的前一组审计目录作为后一组的 `--existing-audit`。

```sh
"$P" -B -m v6_closed_loop.eval_v6 verify --audit "$R/new_wave_$arm"
"$P" -B -m v6_closed_loop.eval_v6 score --audit "$R/new_wave_$arm" --track-b "$R/new_merged_$arm"
```
