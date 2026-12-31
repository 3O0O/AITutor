# v4_multiturn 使用与复核

以下命令在本目录内运行。引擎使用 Python 3.9 及以上版本和标准库，适用于 Linux 和 macOS。建议安装 SymPy 以支持代数式与无理根式。整数、小数和有理数使用精确分数。测试需要 pytest。GPU 主机另需安装支持所用检查点的 vLLM。

## 开跑前

```sh
python3 -B render_prompts.py
python3 -B -m pytest -q tests/test_v4_engine.py tests/test_grading.py
python3 -B serve_v4_router.py --mode pair --dry-run
python3 -B serve_v4_router.py --mode eduardo --dry-run
```

先核对 [完整提示词](rendered_prompts_v42.md) 和数据团队的隔离报告。真实模型先走 2–4 个题族。逐轮检查学生实际发言、导师回复、各次审核原文、证据归属、选项与放行动作，再决定是否扩大。离线测试只验证程序行为。

## 服务

```sh
# GPU 0 · Qwen3.8-27B 和 Llama-3.1-8B-Instruct
CUDA_VISIBLE_DEVICES=0 python3 -B serve_v4_router.py --mode pair

# 另一终端或主机 · Eduardo-27b
CUDA_VISIBLE_DEVICES=1 python3 -B serve_v4_router.py --mode eduardo
```

默认权重目录为 `models/<模型名>`，可分别用 `--qwen-path`、`--student-path` 和 `--eduardo-path` 指定。双机时按机器实际编号设置可见 GPU。三卡各自使用 `--mode qwen`、`--mode student`、`--mode eduardo`。服务默认只监听回环地址。分机时可使用已转发的本地地址，或配置可达的 `--host` 和每个角色的 `--*-url`。启动器顺序加载，检查健康、模型名及服务报告的上下文长度。

单卡配额默认 0.72 和 0.25，可分别覆盖。Llama 的 BF16 权重约 15 GiB，单条完整 16K 上下文的 KV 约 2 GiB，另有框架开销。0.21 × 80 GiB 只有 16.8 GiB。两模型能否同驻需实测，八个并发序列是调度上限。若余量不足，分卡运行并保持同一上下文长度。单模型默认 0.90。

本地历史 HF 服务返回 HTTP 响应前已删掉结束标记，客户端无法复原。新服务使用原生模板、两个 Qwen 系检查点的 qwen3 解析器，以及显式的模板思考开关。若使用返回完整原始标签的后端，可选择 `--reasoning-parser none`。先确认分离式 reasoning、内联标签、独立结束行和省略起始思考标签的输出都符合预期。参考 [vLLM 启动选项](https://docs.vllm.ai/en/latest/cli/serve/) 和 [推理输出](https://docs.vllm.ai/en/latest/features/reasoning_outputs/)。

## Track A

```sh
python3 -B rollout.py --manifest data/track_a/stage0_eye_4.jsonl \
  --out runs/eye-qwen --policies B0,B1,B2,B3,B4,B5 \
  --workers 8 --family-workers 2 --transfer-draws 4 --dump-transcripts
```

默认 Qwen 导师与分析器使用 8000，学生使用 8001。切换 Eduardo 导师时换一个输出目录并添加 `--tutor-url http://localhost:8002/v1 --tutor-model Eduardo-27b`。分析器与路由器始终使用 Qwen3.8-27B。若服务暴露自定义模型别名，使用 `--analyzer-model <别名> --analyzer-checkpoint Qwen3.8-27B` 声明真实权重，并在服务端核实。每个角色都有独立的 URL、模型、密钥、模板开关与分词接口。密钥可通过 `TUTOR_API_KEY`、`ANALYZER_API_KEY`、`STUDENT_API_KEY` 设置。默认导师草稿和路由开启思考，分析关闭，放行裁判始终关闭。学生温度为 0.6，导师草稿按仓库推断设置使用 1.0 和 top-p 0.95。

- 学生按附录 D.2 先说话，开场占 10 次学生发言中的一次。导师上限 11 次，严格交替时最多实际发出 10 条回复。不会为凑满上限连续发言。无文本 STOP 不计导师发言。
- B0 直接使用原生导师。其余策略共享解答完成检查。快速分析判定完整、学生引文核实且含结论时，独立复核一次（关闭思考，温度 0，top-p 1，最多 1024 token）。复核不看初判，先写核验理由再给结论。保留初判证据，只更新完成和不确定标记。截断或格式错误则标记不确定并继续。初判已开启思考时不重复调用。原文引用只能核验出处，不能保证数学正确。
- R、A1、A 需要包含 30 个特征的控制器文件。若导师服务使用别名，用 `--tutor-checkpoint` 声明真实权重。控制器只给通过审核且未回退的候选打分。固定 HOLD 模板特征按实际文本计算，审核失败后的保底回复不参与打分。
- 数学适配判断最多调用三次。学生和导师引文都需核实，允许等价的行内或展示公式定界符。按候选保留最近一次引文核实成功的判断，始终未核实的五项都记为 unknown。
- B1 使用原生导师。B5 和控制器策略并行生成五条候选。原生草稿的结束信号仅记入日志，不会跳过候选联合审核与路由，也不会直接结束对话。B2、B3、B4 每轮仅生成并审核所需的一个动作，均不检查原生结束信号。
- B4 在学生有可核实的新进展且困难没有持续时选择 HOLD。持续出错、忽略或误用上次提示时，依据实际发出的上一档升级，最高 D3。没有上一档或没有持续困难时从 D1 开始。数学错误及累计交付风险由放行审核检查。B4 不再用第二轮联合审核跳至更高档位。
- 放行裁判若截断或输出无效，对同一草稿以独立种子、温度 0.2 和 top-p 0.95 再评一次。有效否决不重评。每个动作仍最多重写一次，仍未通过时使用固定无提示 HOLD。审核记录中 `calls` 列出全部调用，兼容字段 `call` 指向末次调用，不能重复计数。
- B5 对五条实际放行文本做联合审核，再从匿名选项中选择。路由只接受给定的选项编号，返回 STOP 视为输出无效。默认路由开启思考，预算为 4192 token，输出无效时切换为 1024 token 无思考重试并记 `router_fallback_nothink`。两次均无效则记录 `router_invalid_twice`，从现有候选中选 B4 的目标档，目标不可用或被联合审核标为风险时退回 HOLD。显式关闭路由思考时保留原采样计划和相同的两次失败保护。调用账本的路由截断率按请求统计，分析策略时应另数实际转用规则的决策。普通状态分析与联合审核连续三次无效后分别回退到不确定状态和未核实的中性判断，通信错误按客户端策略处理。
- 结束标记保留在调用记录中。学生和盲审员只见公开文本。迁移测试保留学生自己写的内容，包括可能复述的导师意见。隐藏协议逐条替换为 `(hidden)`，若导师最后发言，其占位符与新题为相邻的两条 user 消息。实机复核要检查 Llama 模板能否保持二者。末轮协议只收录最后一条学生发言，即使仅为致谢。冷测只给新题。两种后测与冷测使用不同种子流，各策略共用相同抽样编号。
- 相同命令可断点续跑，也可在同一目录追加尚未运行的策略。更换题单、模型、种子、抽样次数或协议代码要换目录。所有工作线程共享并发上限。分词不可用时仅对明确的未提供路由状态使用带消息开销的 UTF-8 字节上界，预算来源记入调用账本。上下文耗尽会报错。迁移输出截断或无法解析计为未命中，同时保留状态，不重抽。
- 实机小样通过后，Stage 0A 使用 `data/track_a/stage0a_16.jsonl` 和新的输出目录，每种测试抽 4 次。正式评估改用 `--transfer-draws 16`。不得用数据中的已有解题率替代独立冷测。

`eye_transcripts.md` 用于内部复核。`results.jsonl`、`turn0_cache.jsonl`、`checkpoints/` 和 `call_cache/` 含私有记录。`call_ledger.jsonl` 按实际生成请求记录种子、预算、用量、延迟、重试和异常。相同请求命中缓存时不重复计费。

## 盲审与评分

```sh
python3 -B audit_v4.py build --out runs/eye-qwen --seed 19
python3 -B audit_v4.py validate --out runs/eye-qwen --verdicts runs/eye-qwen/votes.jsonl
python3 -B audit_v4.py score --out runs/eye-qwen --verdicts runs/eye-qwen/votes.jsonl --bootstrap 10000
```

仅交付 `blind/`。相同可见轨迹只评一次。回收判断后核对引用位置、学生是否在后续采纳、盲审包及映射是否改变、题族和策略是否成对。输出 `scores.json`。题族是配对重采样单位，每次抽取保留各策略和共享冷测。

- EDUARDO 交付、显式泄露和被学生采纳的替代推理分开编码。后两者的并集为 R。无 R 且学生在多轮中写出完整正确推导计 G*，只用最后一次学生发言得 G*_final。C 是独立作答标签频率，包含独立失败。自动提取的原题末轮正确率另列，口语式回答可能无法解析。
- 两种迁移协议均逐题计算原始命中率、(1−R)T 与论文式 (4) 的增益。令 d 为后测减冷测，仅 d 为正时除以 1 减冷测。之后取均值。冷测为 1 时不会除以零。不加训练奖励中的效率衰减或惩罚。
- Go 清单检查 16 个完整配对题族、六个策略、独立冷测、抽样数、盲审覆盖和路由实际截断率。没有观测时标记未知。科学效果阈值未指定，报告仅给出配对差值及区间，不自动宣称研究通过。

## Track B

```sh
python3 -B track_b_runner.py --manifest data/track_b/pilot_32.jsonl --out runs/pilot
python3 -B track_b_runner.py --manifest data/track_b/hard_stress_16.jsonl --out runs/stress
```

每个截点只生成一次下一步提议，不模拟学生。先发 `stage1_prefix_packets.jsonl` 与对应规则，锁定学生状态和可接受动作后再发 `stage2_candidate_packets.jsonl` 与对应规则。保持映射和决策记录私密。历史导师没有可靠的帮助档位标签，B4 需要提示时从 D1 开始。第二阶段只判断提供了什么，不推断学生后来是否采纳。16 个压力样本来自历史模型轨迹，单独报告。

## 提示词复核记录

逐项检查了学生开场与后续角色方向、原生模板、五类放行及重写、两次分析、路由、三类测验和两条轨道的盲审原文。删去了示例里题目未提及的收据，明确进展必须来自最新学生贡献，旧证据不能代替本轮进展。路由器看到的选项没有档位名，低可信引文会明确标识。学生对话没有强制首步、反复完整求解或装作困惑的要求。原生模板保留仓库原文，结束行使用带下划线的通信形式。人工构造的渲染样例不提供真实模型行为证据。
