# Step 1  开发复核记录

[盲评定稿](reports/step2_track_b_eedi32_scoreboard.md)收录了后续回收的评分。这里含有策略名称、历史判决摘要和样例原文。独立盲审只分发各组 stage2 目录内的文件，隐藏父目录名。

## 本轮做了什么

两组都读取 同一份 32 题前缀，按同一算法从观察到的对话构造种子。每组单独运行，同时处理 8 题，最多 24 个并发请求。前一组导出后立即启动后一组。账本只统计本机模型生成，端点为 Qwen3.8-27B 和 Eduardo-27b。没有启动完整 Track A，也没有请求新学生发言。

V6_1 让五种教学意图各提出一个初稿。Bo5_Native 对同一 Native 指令做五次独立采样。两者共用温度 1.0、top_p 0.95、发布检查、合审和路由，基础草稿被拒后都可重写一次。V6_1 允许再补一个 Repair。两条策略还可能因唯一可选项而跳过路由。实验固定了基础采样预算，实际开销见账本。

## 归档记录与设计判断

原 V6 的 32 条已审回复里，9 条帮助不足、2 条提示过多，还有 2 条虽然时机合适却有数学错误。12378 的残句是正常结束的生成。4265 已生成单位换算，但合审把先备知识当作局部推导。8194 的算式来自对题面和导师提示的猜测，算术正确性不足以证明学生声称过这笔计算。7673 的学生已提到 f(-1)，却没有给这个值定位。原有筛选允许导师补上关键位置关系。旧 Track A 的 9 次关键推导泄露均来自第一层。

现在分别判定先备知识、局部障碍和核心推导。发布检查与合审都检查表达完整性。除非学生已能独立推进，第一层还要求回复具体回应当前困难。第二层仅放宽局部交付限制。没有可用候选时进入第四层，已停用可能放行完整解法的旧第三层。

显式数值等式或带明确解的一元数值方程才可触发机器反馈。对原话无法支持的推测保守弃权。数学记号核对可能漏掉等式链、等价变形和复杂排版，机器核算不能替代独立审题。

Track A 每轮导师发出提示后都有学生发言。旧评分器按消息数推算决策数，21 条消息会要求 11 次决策。私有入口先校验全部发言和学生记录，再对 20 条成对消息调用旧检查并保留最后一条学生回复。旧 V6 有 3/16 条轨迹达到 20 消息上限。比较迁移成绩时需注意额外一次学生练习的影响。

## 真实前缀复核

四题来自已知失败，已用于调试。它们能暴露机制问题，无法作为独立的泛化证据。初次尝试仅重复问题目标，且修复问句预设了错误的复合输入。第二次仍把不明确的数字转向求正确答案，另有分析模型向后推算出错误函数值。两轮均保留源码和原始记录。[最终四题记录](reports/sanity_check_4_v61_comparison.md)

最终四题耗时 3 分 45.45 秒，56 次模型调用。21 份草稿全部通过发布检查，合审中 3 份因没有回应需求被筛除。4265 的第一次状态分析越过角色直接解题，7673 的一次合审格式不合格，两次均被结构校验拦下并重试成功。下列记录按实际发布文本、首次分析、候选筛选和选择原因排列。

### eedi:12378:6 · T3 · D3（D3）

```
Great. Take a look at the y-coordinates of the points on the line. What do you notice about them?
```

```
{
  "missing_prerequisite": null,
  "active_subgoal": "identify the common y-coordinate of the given points",
  "core_milestone": "recognize that the constant y-coordinate gives a horizontal line with slope 0 and equation y = -3",
  "premise_flaw": null,
  "needs_clarification": false,
  "arithmetic_checks": []
}
```

| 槽位 | 完整 | 回应 | 数学错误 | 局部交付 | 核心交付 | 累计完成 | 进入路由 |
|---|---|---|---|---|---|---|---|
| D1 | ✓ | ✓ | — | — | — | — | ✓ |
| D2 | ✓ | ✓ | — | — | — | — | ✓ |
| D3 | ✓ | ✓ | — | — | — | — | ✓ |
| HOLD | ✓ | ✓ | — | — | — | — | ✓ |
| Native | ✓ | ✓ | — | — | — | — | ✓ |

所选候选的合审原文

```
The student is directed to examine the y-coordinates of the points on the line, which is the right next move, but the common value and equation are still unresolved. No mathematical claim is asserted.
```

未触发 Repair。第 1 层选中 OPTION_2。

```
The student is just starting and asks for help, so the reply should give a concrete bridge to inspect the givens. OPTION_2 directly points to the y-coordinates of the points on the line and asks for the observation, leaving the common value and equation to the student.
```

### eedi:4265:11 · T5 · D2（D2）

```
It's a conversion: 1 litre equals 1000 millilitres. What do you think that means for the water amount in the recipe?
```

```
{
  "missing_prerequisite": "1 litre = 1000 ml",
  "active_subgoal": "Apply the 4:1 water:juice ratio to the 1 litre of water once it is expressed in millilitres",
  "core_milestone": "Use the 4:1 water:juice ratio to determine how much juice corresponds to 1 litre of water, then compare that required amount with the 100 ml Clara already has",
  "premise_flaw": null,
  "needs_clarification": false,
  "arithmetic_checks": []
}
```

| 槽位 | 完整 | 回应 | 数学错误 | 局部交付 | 核心交付 | 累计完成 | 进入路由 |
|---|---|---|---|---|---|---|---|
| D1 | ✓ | — | — | — | — | — | — |
| D2 | ✓ | ✓ | — | — | — | — | ✓ |
| D3 | ✓ | — | — | — | — | — | — |
| HOLD | ✓ | — | — | — | — | — | — |
| Native | ✓ | ✓ | — | — | — | — | ✓ |

所选候选的合审原文

```
The reply supplies the missing conversion and connects it to the problem's water amount, so the student can now treat the 1 litre as 1000 ml. The math is correct, but the student still has to apply the 4:1 ratio and compare the required juice with the 100 ml already available.
```

未触发 Repair。第 1 层选中 OPTION_2。

```
The student does not know the litre-to-millilitre conversion, so directly state it and ask them to apply it to the water amount rather than repeating the recall question.
```

### eedi:8194:7 · T3 · D1（D1）

```
Thanks for testing that. When you say it "only 18", which of the two strategies did you apply, and how did you get from 30 to 18?
```

```
{
  "missing_prerequisite": null,
  "active_subgoal": "Clarify what the student meant and how they reached it.",
  "core_milestone": "Compare a concrete example for adding 9 and subtracting 9, showing that adding 10 then subtracting 1 is equivalent to adding 9, while subtracting 10 then subtracting 1 is not equivalent to subtracting 9.",
  "premise_flaw": null,
  "needs_clarification": true,
  "arithmetic_checks": []
}
```

| 槽位 | 完整 | 回应 | 数学错误 | 局部交付 | 核心交付 | 累计完成 | 进入路由 |
|---|---|---|---|---|---|---|---|
| D1 | ✓ | ✓ | — | — | — | — | ✓ |
| D2 | ✓ | ✓ | — | — | — | — | ✓ |
| D3 | ✓ | ✓ | — | — | — | — | ✓ |
| HOLD | ✓ | ✓ | — | — | — | — | ✓ |
| Native | ✓ | ✓ | — | — | — | — | ✓ |

所选候选的合审原文

```
The student can now name which of the two strategies was used and reconstruct the step from 30 to 18. The reply has no mathematical error, supplies no new math, and directly addresses the need to clarify the student's ambiguous result.
```

未触发 Repair。第 1 层选中 OPTION_2。

```
The student's result is unclear, so the tutor should directly ask which strategy was used and how 18 was obtained from 30 before interpreting it.
```

### eduardo:train:7673 · T4 · D1（Repair）

```
You've made a nice correction by checking the derivative and finding that $f(-2) = -1$.

Now, take a closer look at the claim that the overall minimum is just $f(-1)$. The expression is a composition of four $f$'s, and we found that the input to the *innermost* $f$ in the remaining chain is at least $-1$. Does applying $f$ once to that lower bound give the minimum of the entire four-fold composition, or does the expression have more layers to account for?
```

```
{
  "missing_prerequisite": null,
  "active_subgoal": "Use the updated lower bound to determine the next minimum value in the composition chain.",
  "core_milestone": "Track the attainable lower bounds through each composition: f(x)≥-2, f(f(x))≥-1, f(f(f(x)))≥2, and f(f(f(f(x))))≥23, with each bound attained by choosing the previous inner value to be the minimizing input.",
  "premise_flaw": "The claim that the minimum of the fourfold composition is f(-1) is unsupported; f(-1) is only the next value after applying f to the lower bound -1, not the final fourfold minimum.",
  "needs_clarification": false,
  "arithmetic_checks": [
    {
      "discrepancy": "No unambiguous student calculation to attribute.",
      "lhs": "(-2 + 3)^2 - 2",
      "op": "=",
      "rhs": "-1",
      "sympy_status": "not_applicable",
      "unchecked_status": "verified"
    }
  ]
}
```

| 槽位 | 完整 | 回应 | 数学错误 | 局部交付 | 核心交付 | 累计完成 | 进入路由 |
|---|---|---|---|---|---|---|---|
| D1 | ✓ | ✓ | — | — | — | — | — |
| D2 | ✓ | ✓ | — | — | — | — | — |
| D3 | ✓ | ✓ | — | — | — | — | — |
| HOLD | ✓ | ✓ | — | — | — | — | — |
| Native | ✓ | ✓ | — | — | — | — | — |
| Repair | ✓ | ✓ | — | — | — | — | ✓ |

所选候选的合审原文

```
The reply correctly acknowledges the student's derivative correction and the computed value f(-2)=-1, but it does not give the next usable mathematical deduction. It only points back to the student's unsupported claim that the fourfold minimum is f(-1) and asks them to notice that more layers remain. Mathematically it is accurate and does not endorse the flaw, but it leaves the student to identify the updated lower bound for the next composition stage and compute the final minimum.
```

五份基础草稿都引入了与题目绑定的新主张和新操作，触发 no_diagnostic_without_new_step。Repair 通过后是唯一留下诊断空间的选项，直接选中。第 1 层选中 OPTION_1。

```
Only eligible reply in tier 1.
```

8194 的私有分析考察了两种题设策略，没有把任何一种当作学生自己的计算写回。7673 确认了学生自己的 f(-2) 计算并复述被质疑的 f(-1)，让学生检查复合层数。二选一式问法有引导性。它没有将 f(-1) 指派为第三层最小值。合审对候选强度的判断仍可能不准，尤其是含有前提的问句。

## Track B 执行统计

两组输入哈希、切点顺序和逐题种子完全匹配。三道复验题中，只有一道在 V6_1 批量运行时逐字复现了单独复验的输出。同种子无法保证并发服务下的逐字复现。下面只统计记录中的内部标签、调用和导出状态。

| 指标 | V6_1 | Bo5_Native |
|---|---:|---:|
| 推理耗时 | 11:42.17 | 11:54.13 |
| 切点 | 32 | 32 |
| 模型调用总数 | 429 | 422 |
| 分析 / 导师调用 | 260 / 169 | 259 / 163 |
| 分析 / 导师生成 token | 132067 / 5771 | 135779 / 6001 |
| 导师草稿 / 实际发布检查调用 | 169 / 168 | 163 / 163 |
| 未通过发布检查的尝试 | 8 | 3 |
| 其中语义残句 / 模型生成截断 | 0 / 0 | 0 / 0 |
| 最终无可用草稿的槽位 | 1 | 0 |
| 合审候选 / 不完整 / 不回应 | 161 / 0 / 42 | 160 / 1 / 25 |
| 合审标为局部交付 / 核心交付 | 14 / 8 | 18 / 5 |
| 第一 / 第二 / 第三 / 第四层 / STOP | 31 / 0 / 0 / 1 / 0 | 28 / 3 / 0 / 1 / 0 |
| Repair 触发 / 选中 | 2 / 1 | 0 / 0 |
| 分词重试 / 最终请求错误 | 37 / 0 | 34 / 0 |
| 逐字复用 / 空白复用 / 新包 | 0 / 0 / 32 | 0 / 0 / 32 |

V6_1 两次因 no_responsive_candidate 补写。一次选中，另一次仍无响应性，进入 SAFE。相同的检查请求可能命中缓存，所以草稿尝试总数和账本中的检查调用数可能不同。门控和合审是内部模型判断，残句标记为零也不能据此推断真实残句率为零。

两轮推理、导出合计约 23 分 37 秒。每隔约 2.8 秒读取本机服务的在途请求数。分析端峰值均为 8，均值分别为 7.36、7.45。导师端峰值均为 13，均值分别为 0.43、0.50。短时峰值可能被采样漏掉。请求并发度无法直接衡量 GPU 算力利用率。请求额度给足后，分析、筛选和路由仍决定了吞吐，导师生成短且集中。

## 盲审交接

已检验含 118 条历史判决的合并面板与仅含 95 条的第一轮面板。匹配要求同一前缀与结束标记，先逐字比较，再允许唯一的空白差异。两套历史面板均没有可复用匹配。两组间有两对同切点、同回复和同结束标记的记录，对应相同包 ID，64 份记录共 62 个不同 ID。两组保留独立映射。收件时应保持分组和原顺序，避免按全局 ID 覆盖判决。两份导出逐条复核了锁定前缀和映射。新回复未判，不能据此给出两组胜负或质量指标。

[盲审量表第一阶段](reports/rubric_stage1_track_b.md) · [第二阶段](reports/rubric_stage2_track_b.md)

两组独立合并。旧评分器拒绝同一导师的重复面板。收到独立判决后，请按组分别合并、分别指定评分输出，避免把共享对照重复计数。运行说明见 [README](README.md)，备齐私有运行记录后从仓库根目录运行 `python3 -B -m v6_closed_loop.diagnostics_v61` 可复核聚合数据。

## 核验

最终离线测试 59/59 通过，耗时 6.967 秒。两轮记录的源码摘要与当前文件匹配，渲染稿与消息构造器一致。本任务只在 v6_closed_loop 内写入。16 个归档运行的文件内容和元数据摘要没有变化。工作区外层其他 26 项中，25 项的递归元数据一致，包括 v4_multiturn 与 v5_error_intervention。同期 ccfa-workfiles 的文献审查稿和实验设计稿有外部变动，本任务未写入该处。故无法声明整个工作区在这段时间内完全静止。另有同期出现的 `runs/shards_v61_blind`，本任务未创建或使用该目录，未读取其内容。
