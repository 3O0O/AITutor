# 四卡 910B 协作操作手册

先做独立盲审。只有盲审进度允许、在线一致性检查通过、负责人指定了完整配对模块，才做第二阶段。以下是操作说明，尚无实机通过结论。禁止把单元测试、合成探针或仅能加载模型当作通过验收。

## 准备

在解压目录的 `v7_full_eval/` 下操作。保留同级依赖目录，使用已匹配设备驱动、CANN、torch、torch-npu、vLLM 和 vLLM-Ascend 的独立环境。记录驱动、CANN、芯片型号、可见设备顺序和软件构建号。如果四张卡不空闲或编号不同，先由管理员处理。请勿停止他人的服务。设备选择使用 [vLLM-Ascend 的设备配置说明](https://docs.vllm.ai/projects/ascend/en/main/user_guide/configuration/device_selection.html) 中的 `ASCEND_RT_VISIBLE_DEVICES`。

盲审只需脚本、`offline_judge_v7.py`、aiohttp、本机权重和项目方按模型逐批发来的匿名文件与独立校验值。请勿索取分片原题、方法映射、其他评审的判词或汇总分数。第二阶段另需完整的随包代码、SymPy、对应冻结清单和授权。权重只从获准的本地目录读取，各子目录名须与下文模型名一致，使用原始 BF16 权重与原始聊天模板。

以下 Bash 示例中，`MODELS` 指向权重上一级目录。`P0` 至 `P3` 是管理员分配的四个空闲本机端口。`BACKEND` 是负责人登记的固定环境代号，不能带个人或机器标识。每次恢复都使用原来的环境、目录、代码和代号。

```bash
set -euo pipefail
umask 077
: "${MODELS:?}" "${P0:?}" "${P1:?}" "${P2:?}" "${P3:?}" "${BACKEND:?}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:.. HF_HUB_OFFLINE=1
export TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR" private/inbox runs/review
npu-smi info
python3 -B -m pip show vllm vllm-ascend torch torch-npu transformers aiohttp
PAIR="http://localhost:$P0,http://localhost:$P1"
FOUR="$PAIR,http://localhost:$P2,http://localhost:$P3"
RUN=(python3 -B collaborator_910b_v7.py --model-root "$MODELS" --backend-id "$BACKEND" --out runs/review)
G=(--model Gemma-3-27B-IT --urls "$PAIR")
P=(--model Phi-4 --urls "$FOUR")
```

`--print-commands` 只展开实际使用的 `vllm serve` 命令。运行时脚本会检查端口、启动自己管理的本机进程、等待模型就绪、核验接口，结束时只回收自己启动的进程。不要再手工启动相同服务。日志在 `runs/review/service_logs/`。同一工作目录一次只允许一个写入进程。每次运行重新核对权重字节、模板、代码和软件版本，大模型在慢盘上的哈希计算也需要时间。

## 第一优先级 · 两位盲审

Gemma 独占四卡，分为卡 0、1 与卡 2、3 两组，每个副本 TP=2。进程退出后 Phi 独占四卡，每张卡一个 TP=1 副本。两种模型顺序执行。

```bash
"${RUN[@]}" --mode preflight-judge "${G[@]}" --print-commands
"${RUN[@]}" --mode preflight-judge "${P[@]}" --print-commands
"${RUN[@]}" --mode preflight-judge "${G[@]}"
"${RUN[@]}" --mode preflight-judge "${P[@]}"
```

每个副本必须报告正确的模型与上下文长度。合成样例覆盖八种盲审角色，校验模板、输出格式、原文引用、匿名编号和归属约束。每个实际请求再次对比服务分词与生成接口返回的输入 token。Phi 必须报告 **16,384**，预留 3,072 个生成 token 后，输入上限为 **13,312**。Gemma 检查 24,576 总长。超限立即停下，反馈匿名编号和失败原因，禁止截断、删历史或改判据。

完成预检后，先用项目方提供的 **2–4 道开发题** 的真实匿名包走完每一轮。负责人对照原始对话和两位裁判的逐字理由，复核后才可发正式批次。预检的合成样例无法替代这一步。

每个文件仅含一种模型的任务，以 `_blind_packets.jsonl` 结尾，逐行保留 `model`、`role`、`messages`、`expected_schema`。校验值从独立交接记录取得。不要以收到后自行计算的哈希代替交接值。每一批单独执行。以下两个示例分别使用当轮的模型专属文件和校验值。

```bash
"${RUN[@]}" --mode run-judge "${G[@]}" --packets "$G_FILE" --sha256 "$G_SHA"
"${RUN[@]}" --mode run-judge "${P[@]}" --packets "$P_FILE" --sha256 "$P_SHA"
```

1. 项目方使用 `blind_v7.py` 分片导出。A 先锁定 `A_stall`，已有经核准里程碑时同时锁定 `A_prefix`。获得停滞判词才可评 `A_help`，获得前缀归属才可评 `A_offer`。随后依次评 `A_progress`、下一前缀和最终 `A_trajectory`。没有里程碑的分片不能宣称完整归属评审。B 先锁定 `B_state`，再评 `B_reply`。
2. 每轮结束只回传 `runs/review/<模型>/<本轮前缀>_blind_votes.jsonl` 及屏幕显示的行数、SHA-256。每行有 `model`、`role`、`id`、`vote`、`backend_id`、`packets_sha256`。脚本会在后端代号后附加该裁判的环境指纹以防同名环境混用。项目方按原顺序和原匿名编号复验、锁票再导出下一轮。严禁在原包追加判词、重排或替另一位评审填票。
3. 断点后重发同一命令。每票提交到本机 `votes.sqlite`。已接受的同一任务跨分片复用，后续任务依据本机先前锁票重建。原始回答、错误及重试均保留在私有目录。只有整批通过才原子生成回传文件。单票格式错误最多尝试三次，温度为零，种子固定随尝试序号变化。贪心解码可能重复相同错误。三次失败保留原始证据，暂停并交负责人处置。
4. 每位裁判的全部分片固定在同一后端。不得另起目录绕过锁、换权重、在别处补票或混用不同批次的理由。软件升级、权重变化、驱动变更或后端迁移需要重新登记，既有结果由负责人整体隔离。驱动和 CANN 需人工核对，脚本记录的版本指纹不含这两者。

## 第二优先级 · 全配对复现

只有项目方完成清单核验后才接收正式模块。项目方在持有完整私有包的环境，核对 `private/shards/`、`private/stage2/` 和 `registry/v3_shard_registry.json`，运行 `python3 -B prepare_shards_v7.py --verify`。协作端只需要已核准的注册表及所选模块文件。开发题另行提供 2–4 行同格式清单，`methods` 省略或与模块一致。开发题与正式题严格隔离。

| 模块 | 文件 | 学生 | 单一后端的成对比较 | 完整轨迹 |
|---|---|---|---|---:|
| `second_student_mistral12b_80` | Nemo80.jsonl | Mistral-Nemo-Instruct-2407 | 80 题 × 两导师 × 核心三法 | 480 |
| `repair_triad_160_paired` | Repair160.jsonl | Llama-3.1-8B-Instruct | 160 题 × 两导师 × 三修复臂 | 960 |
| `cross_hardware_core3_replication_paired` | Repeat40.jsonl | Llama-3.1-8B-Instruct | 40 题 × 两导师 × 核心三法 | 240 |

核心三法为 Vanilla_Bo5、Budget_Matched_Generic、V6_1_Uniform。修复模块先统一用 HOLD、D1、D2、D3、Native 五个候选和相同的三对象诊断。缺少严格合格候选、只有 HOLD 且仍需支持、存在前提错误而所有候选都直接给出新步骤时触发。NoRepair 保留原池，GenericRepair 多抽一次 Native，Full 多抽一次定向 Repair。两种第六候选沿用相同采样、放行门和单独审查，之后匿名选择。三组比较须保留未触发的轮次。报告触发率、采纳率与完整样本效应，不能只挑成功案例。

从所选模块起步。学生阶段四副本 TP=1，导师阶段两组 TP=2，卡 0、1 运行 Qwen3.8-27B，卡 2、3 运行 Eduardo-27b。分析、放行、复核与路由统一交给前者。打印的两阶段命令使用同一组卡，严禁同时启动。

```bash
MODULE=second_student_mistral12b_80
M=(--module "$MODULE" --urls "$FOUR")
"${RUN[@]}" --mode preflight-stage2 "${M[@]}" --print-commands
"${RUN[@]}" --mode preflight-stage2 "${M[@]}"
"${RUN[@]}" --mode run-stage2 "${M[@]}" --scope dev --manifest "$DEV_FILE" --sha256 "$DEV_SHA"
```

[vLLM-Ascend 问题 #13060](https://github.com/vllm-project/vllm-ascend/issues/13060) 提示需要单独检验推理预算约束。接受参数或成功返回 JSON 都不足以证明约束生效。两位导师分别做以下严格检查。

- 保持 BF16 和 TP=2。固定同一算术题，先给 32 再给 256 的思考预算，要求前者不超过 32 且后者实际超过 32。再并发两次短预算，比较贪心生成的逐 token 结果。同时检查 640、768、1,400、2,048 及关闭思考。所有结果必须算对、字段可解析并正常结束。
- 开启思考时必须有独立的推理字段和有效的推理 token 计数。正文不得夹带 `<think>` 标记。关闭思考时不能含隐式推理。端点必须返回输入和输出 token 编号，模板校验一致。实跑中继续检查每次导师输出和预算。
- 若接口不报告计数、答案出错、短题未显示预算差异、并发输出不同或有解析异常，暂停在线模块。任何一项都不足以单独证明后端存在该缺陷。检查原始回执后交由负责人决定。禁止调高预算、替换解析器后沿用旧锁，或放宽失败标准。盲审另行验收。

负责人检查 `runs/review/stage2/$MODULE/dev/traces/` 的完整对话、决策与后测，以及 `dev/wal.jsonl` 的逐次原始输入输出。只有 `dev/phase.json` 中 `done` 为真、轨迹齐全且人工验收完成，才使用该文件的 SHA-256 作为 `REVIEWED_DEV`。脚本核对收据，人工复核由负责人签认。

```bash
"${RUN[@]}" --mode run-stage2 "${M[@]}" --scope formal \
  --manifest "$FORMAL_FILE" --sha256 "$FORMAL_SHA" --reviewed-dev "$REVIEWED_DEV"
```

程序按学生首答、导师、学生交替，最多 21 波。第十次导师未停止则再取学生答复。冷启动和隐藏导师后测各 16 次，仅末答 4 次，诊断子集附加完整对话 4 次。启动和重复核验会产生额外时间开销。中断后重发完全相同的命令，程序复用已持久化的请求与完成轨迹，保持物理和逻辑成本分列。每次更换模块独立预检和开发题验收。

正式完成需满足 `formal/phase.json` 的 `done`、`complete == expected` 和完整配对数。原始日志、对话、后测、判词库与模型信息只走私有交接。未经授权不上传、不纳入发布包。按学生、硬件和模块分开报告结果。跨硬件复现实验用于评估可重复性，不能把某一臂替换成另一硬件的主试验结果。这里没有测得设备吞吐量，也没有对两种硬件的逐 token 等同性作承诺。
