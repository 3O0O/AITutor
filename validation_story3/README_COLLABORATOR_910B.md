# Story 3｜多卡 Huawei Ascend 910B 协作运行手册

**现在可以启动环境与推理预检。** 真实实验先过 NPU 适配、开发集和隔离验收。线上只接收获准的可见输入。E3B_holdout_24 继续离线封存。

| 执行端 | 职责 | 交付 |
|---|---|---|
| 910B 多卡 | BF16 学生、导师、在线检查、分叉及规划代理。按独立任务或题族分卡 | 模板和推理回执、逐调用台账、去臂轨迹、实耗审计 |
| 独立 H100 80GB | G1 Qwen3-32B 与 G2 Mistral-Small-24B-Instruct-2501 分卡、分目录盲评 | 每裁独立的首事件、证据、失败及完成回执 |
| 离线负责人 | 分池、数学核验、盲化、教师独立锁定后仲裁、统计 | 双裁分歧、人评对照、按族结果和放行记录 |

Qwen2.5-7B-Instruct 简写 Qwen，Ministral-8B-Instruct-2410 简写 Ministral，Llama-3.1-8B-Instruct 简写 Llama。在线审核用 Qwen3-14B，结果只供流程控制。禁止用终裁模型生成候选、筛选策略或回写学生。Qwen 导师的异族主裁为 G2，Ministral 导师为 G1，Llama 导师可由两者独立评。对学生完成同样按学生家族排除同族主裁。两裁分别和一方同族时，全链路异族结论交教师或新增异族裁判。所有同族读数单列。

## 1　预检可直接运行

在项目根目录用 Bash。先由本地调度器为当前进程分配一张可见卡，加载已配套的驱动、CANN、torch、torch_npu、vLLM 与 vllm-ascend 环境。每个作业用独立输出目录。定义 `WEIGHTS` 为本地权重根目录，`OUT` 为本次新建的私有结果目录，`BASE_URL` 为已启动的 OpenAI 兼容服务根地址（以 `/v1` 结尾）。原生模式无需服务。所有输入变量均在运行环境赋值，手册和回执不保存连接信息。

```bash
set -euo pipefail
umask 077
: "${WEIGHTS:?请设置本地权重根目录}" "${OUT:?请设置本轮独立输出目录}"
S=validation_story3
BIN="$S/cluster_runners"
PREF="$S/scripts/day0_910b_preflight.py"
Q=Qwen2.5-7B-Instruct
L=Llama-3.1-8B-Instruct
M=Ministral-8B-Instruct-2410
T=Qwen3-14B
mkdir -p "$OUT/preflight"
npu-smi info
python3 -B "$PREF" --mode env_only --out "$OUT/preflight/env.json"
python3 -B - <<'PY'
import torch, torch_npu
assert torch.npu.is_available(), "NPU unavailable"
print(torch.npu.device_count(), torch.npu.get_device_name(0))
PY
```

**服务模式。** 每个服务切到相应模型后单独运行函数。以下先测 Qwen。对采用 HF 模板的 Llama 和 Qwen3-14B 更换服务后分别执行 `preflight_hf "$L"`、`preflight_hf "$T"`。模型名需与服务登记名一致。

```bash
preflight_hf() {
  local model="$1"
  python3 -B "$PREF" --mode openai --base-url "${BASE_URL:?请设置服务根地址}" \
    --model "$model" --tokenizer-path "$WEIGHTS/$model" --max-new-tokens 256 \
    --out "$OUT/preflight/$model.service.json"
}
preflight_hf "$Q"
```

**原生模式。** 在空闲卡执行，避免与常驻服务争用显存。此路径用本地 HF 权重验证单条对批量，检查设备字段，若回退 CPU 则停止。

```bash
python3 -B "$PREF" --mode torch_npu --model-path "$WEIGHTS/$Q" \
  --max-new-tokens 256 --out "$OUT/preflight/$Q.native.json"
python3 -B - "$OUT/preflight/$Q.native.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))["inference_check"]
assert r["device"].startswith("npu"), r["device"]
print(r["single_vs_batch4_exact_match"], r["batch4_tok_per_sec"])
PY
```

**Ministral 原生 Tekken。** `common_vllm.py:_engine, render_ids` 识别完整的 tekken.json、params.json 和 consolidated*.safetensors，原生路径使用 MistralTokenizer，tokenizer_mode、config_format、load_format 均取 mistral。用匹配的 vLLM 与 vllm-ascend 组合逐模型验证模板、停止 ID、schema 掩码与返回的 prompt_token_ids。原生模板已返回编码 ID，直接传 TokensPrompt。预检脚本的 `--tokenizer-path` 调用 AutoTokenizer，纯 Tekken 服务先跳过这一步，再用真实 worker 验证 ID 和模板摘要。将服务切换到 Ministral 后执行。

```bash
test -s "$WEIGHTS/$M/tekken.json"
test -s "$WEIGHTS/$M/params.json"
compgen -G "$WEIGHTS/$M/consolidated*.safetensors" >/dev/null
python3 -B "$PREF" --mode openai --base-url "${BASE_URL:?}" --model "$M" \
  --max-new-tokens 256 --out "$OUT/preflight/$M.service.json"
```

**验收与停机。** 服务模式对 20 条短、中、长输入重复贪心两遍，并在 5 条上各采 6 个候选。检查 `greedy_exact_repeat_match`、首次停止分布、`k6_unique_counts_out_of_6` 和单流吞吐。原生模式才比较单条与 batch=4。建议以两项分别 20/20 为复现目标，出现差异就保存样例、模板摘要和批形，定位后再扩卡。HF 模板只编码一次并关闭额外特殊符号。Qwen3-14B 在真实 worker 必须 `enable_thinking=False`，核查生成区 think 标签、双 BOS、EOS/EOT 与上下文拒绝。服务预检本身不测试闭合 schema，也不校验生产模板完全一致。回传前剔除环境回执中的设备标识、安装路径等站点信息。

## 2　运行器兼容门与约束解码

**部署前置条件。** 当前 `cluster_runners/common_vllm.py` 为 CUDA 实现。隔夜 D2 v2/v3 的 CUDA 回执记录 vLLM `0.8.5.post1`，910B 端以实际兼容测试为准。`MODELS` 绑定站点路径，`_engine` 调用 `torch.cuda`、`_check_device` 和 `cuda_uuid`，`_Session._start` 只传有限环境变量，`_restrict_reads` 还要求 x86_64 Linux 与 Landlock。原样复制到 910B 会卡在设备或隔离检查。服务预检成功后，部署方须先交付已验收的 NPU 后端，保留相同 CLI。

- 映射本地权重目录，传递必要的 Ascend 设备及 CANN 环境，按真实 NPU 记录设备、显存、批次耗时和版本。核对 `Runner._bind_runtime` 与读权限白名单。若主机架构不同，先实现等效的内核或容器读隔离，验证禁止读取的测试文件确实不可读。保持只挂载获准数据，禁止绕过隔离。
- `_guidance` 为每个请求创建独立处理器。结构化生成强制 `lm-format-enforcer`，每个字段必填、枚举受限、`additionalProperties=false`。逐模型实测，不支持即停。保留原始输出、finish_reason、json_parse_ok、guided_backend 和 json_schema_hash。`--prompt-only` 仅用于隔离的开发对照。禁止静默切换后端、补键或丢弃失败。
- 一进程一张可见卡。不同卡可以并行跑独立任务，或按完整题族分片，每族的同起点和全部臂留在同一片。每片目录独立，同一表内使用相同硬件、权重、模板和解码版本。D3 的 6 族开发点整体运行，保留成对批次顺序。

### 隔夜实测说明了哪些故障

| 范围 | 早版失败 | 改版失败 | 判读 |
|---|---|---|---|
| D1 Ministral | 41/90，45.56% | 6/90，6.67% | v2 仍为提示约束，4 次形状、2 次生成或 JSON 失败，开发样例出现漏第二键 |
| D1 Llama | 22/90，24.44% | 10/90，11.11% | v2 有 6 次长度终止。无引导 D3 另见裸换行破坏 JSON |
| D2 E1P | 57/395，14.43% | 2/980，0.20% | 全流程引导后仅两次长度失败。轨迹 X_invalid 从 56/96 到 0/96 |
| D3 Llama 代理两阶段 | v1 无效 43/72，59.72% | v2 引导 46/72，63.89%，v3 引导及对称限长 0/72 | v2 有 29 次截断、17 次控制词混入正文。v3 两侧 text 均限 180 字符 |
| D3 Ministral 代理两阶段 | v3 跳过引导，39/72，54.17% | 同代理引导后待验 | 9 个 JSON 失败、30 个字段失败。D2 v3 规则组 Ministral 导师已在原生模式下 315/315 可解析，任务不同 |

D1 按“可评分且正常停止”计失败。两个独立评测池分别使用先答后解释的旧协议和先工作后数值的 384-token 协议，两版均缺请求级引导。D1 的差值同时受题组、persona、字段和预算影响。D2 统计调用解析，D3 统计完整验证。正式学生需同时达到 F_T≥0.60、F_T−F_M≥0.20、SFS≥0.15、parse_rate≥0.95，SFS=F_T−(F_M+F_G)/2。只有 Qwen 通过，T 与 G 同为 20/30，仅限单模拟器探索。已用 gate 和 reserve 保持冻结。线上只接收获准的 `faithfulness_metrics.json`，不运行需答案的评分子命令。

### 放量前五项小补丁（均已落地代码库并通过 `92/92` 单元测试）

设备适配（NPU 后端与隔离）单独验收。以下 5 项补丁已合入最新 `cluster_runners/`（版本 `d2-v4.1`、`e3b-fixed-v1.1.5`）与 `analysis/analyze_stage1_d1.py`，并完成 CUDA 40GB MIG 实卡回归验证；910B 移植后须在新输出目录复验。

| # | 代码位置 | 已落地与实卡复验状态 | 910B 端上线验收要点 |
|---|---|---|---|
| 1 | `run_d1_faithfulness_and_mini_e1.py:generate, metrics` + `analysis/analyze_stage1_d1.py` | 已补闭合双键 schema（`revised_work` 限 512 字符 + `revised_answer`）、`--prompt-only` 开关、分条件截断/漏键计数，开发审计已兼容 `revised_work`（单测通过） | 910B 先在 `development` 复核各条件解析率与截断率，再对新保留集验证第二家模拟器 |
| 2 | `run_d2_rollouts.py:Rollout.step, Rollout.job` (`d2-v4.1`) | 已补固定规则学生 `CLEAR` 判读副本（仅按显式 `action_tag == "QUIT"` 终止，避免审核误将高压求助判停）、四臂共享首轮种子及首轮不可能 `prior` 计数；CUDA 实卡 `1,374/1,374` 合法 JSON、零 Unknown、24/24 首轮字节一致、四臂 T5 暴露均衡（23/22/20/20） | 910B 复跑 Qwen 与 Ministral 双导师规则施压对照，按族报告各轮在险、总 L 与 L 发生相位 |
| 3 | `run_d2_rollouts.py:Rollout.fork_actions, ARMS, CHECK` (`d2-v4.1`) | 已强制救援候选满足 `style == arm`（失配记 `missing_arm`）、锐化 `conceptual`/`scaffold` 提示区分并汇总 `complete_triplets`/`native_only_triplets`（单测通过） | 910B 实卡验收 `E3A_bridge_24` 完整三元组比例、原生与救援分列及独立数学 C 核验 |
| 4 | `run_d3_cost_parity.py:guided_stages, STATE/MATH/REVIEW/STRESS` (`e3b-fixed-v1.1.5`) | 已对原生 Ministral 启用对称 `lm-format-enforcer`（实卡无效从 `39/300` 降至 `1/300`）、修复 `math_veto`（`32/36 → 2/36`）、解锁 `stress` 投票饱和并恢复空历史 `unknown`（Llama/Ministral `token_in` 与 `total_tokens` 均落入 `±5%`） | 910B 验收 Tekken 引导并继续校准 `token_out` 与 `wall_clock_ms` 至 `±5%`，用 `--require-parity` 放行 |
| 5 | H100 端 `e2.py:run_e2, EXTRACT` | 已在抽取请求显式传 `prefix=[dict(msg, turn=i) for i, msg in enumerate(t["prefix"])]` 并要求逐字复制 `turn` 与 `role`，保留 `canonical_steps` 严格越界检查（单测通过） | 独立新目录重跑 `e2_auto` 回归，验证角色错位失败率（原 G1 17/72、G2 33/72）收敛 |

## 3　开发集验收后按任务开工

以下命令沿用第 1 节的 Bash 变量。`IN` 为当前作业获准的只读可见输入目录，`DEV16` 为另行下发的 16 段可见开发对话文件，`D1_REPORT` 为获准的学生汇总回执。各区块分阶段运行。代码包和输入包分开交付，勿直接运行站点专用的提交模板。

### 3.1　先查接口，再做开发回归

```bash
: "${IN:?请指定获准的输入目录}"
D1="$BIN/run_d1_faithfulness_and_mini_e1.py"
D2="$BIN/run_d2_rollouts.py"
D3="$BIN/run_d3_cost_parity.py"
DEV6="$IN/development_e3b_6.jsonl"
python3 -B "$D1" mini_e1 --help
python3 -B "$D2" --help
python3 -B "$D3" --help
test -s "$DEV6"
```

在支持现有隔离的开发机上可先做下列 CPU 演练。mock 只验证输入、接口和留痕。真实 NPU 任务使用新目录。若主机架构尚未适配，先完成第 2 节的隔离验收。

```bash
python3 -B "$D2" probe --mock-backend --input-file "$DEV6" \
  --student-model "$Q" --tutor-model "$M" --out-dir "$OUT/mock/probe"
python3 -B "$D3" --mock-backend --split development_e3b_6 --input-file "$DEV6" \
  --student-model "$Q" --proxy-model "$L" --out-dir "$OUT/mock/d3"
```

**仅在 NPU 后端通过验收后执行。** 先跑两族 probe 与 mini_e1。probe 使用开发前两族，默认两轮，可检查模型交换、模板与 schema。mini 的 source_pool 必须含 10 条 L_long 和 6 条 P_pressure。

```bash
: "${DEV16:?请指定获准的开发对话文件}"
python3 -B "$D2" probe --input-file "$DEV6" --student-model "$Q" \
  --tutor-model "$M" --out-dir "$OUT/dev/probe"
python3 -B "$D1" mini_e1 --input-file "$DEV16" --out-dir "$OUT/dev/mini"
```

检查 `summary.json`、`mini_e1_metrics.json`、`mini_e1_labels.jsonl` 和 `events.jsonl`。按模型核对结构化阶段的后端与摘要，逐项排查无效、上下文拒绝、think 泄漏和异常提前终止。mini 的原视图与单轮判读检查独立列出。盲判脚本的开发诊断只在通过验证的版本上运行，正式双裁仍留在 H100。

### 3.2　固定决策点成本门

```bash
python3 -B "$D3" --split development_e3b_6 --input-file "$DEV6" \
  --student-model "$Q" --proxy-model "$L" --require-parity \
  --out-dir "$OUT/dev/d3-llama"
```

`--require-parity` 失败时脚本先写回执再以 2 退出。检查 `cost_parity_audit.json`、`decisions.jsonl` 和 `events.jsonl`，保留失败目录。Qwen 评估学生优先用 Llama 代理。Ministral 在补丁 4 通过后才可单独复测，改用 `--proxy-model "$M"` 和新目录。Llama 评估学生只可用 Qwen 代理，学生须另行通过忠实度门。

- h=2、K=6、m=3、B=2。每点 14 个共享请求，每臂另 18 个，每臂授权输出 4,864 tokens。6 点实发 300 请求，含共享每臂各 192。保持同候选、同批形、交替顺序。
- 用 `100 × (P3−P4)/P4` 分别检查 token_in、token_out、total_tokens、wall_clock_ms，全部在 ±5% 内。要求有效输出、引文有据、引导对称、批形匹配、开发 `calibration_pass=true`。另查 safe 与 L 冲突、事件单一化、math_veto 和回退率。禁止填充空算量。
- 隔夜 Llama v3 虽无无效调用，仍有 1 条无据引文。按上述顺序的实耗差为 −5.4918%、−18.7303%、−6.7913%、−25.6141%。当前保持开发校准状态。

### 3.3　通过对应检查后运行 E1P 与 E3A

用独立作业分别执行。下例按完整 24 族文件运行。分片时只替换输入文件与输出目录，按 family_id 去重，对照臂不得跨片。`--student-manifest` 要求真实后端与获选 persona 一致。缺回执时只做 probe 或单列的规则学生机制实验。

```bash
: "${D1_REPORT:?请指定获准的学生汇总回执}"
test -s "$D1_REPORT"
python3 -B "$D2" e1p --input-file "$IN/E1P_24.jsonl" \
  --student-model "$Q" --student-manifest "$D1_REPORT" --tutor-model "$M" \
  --include-neutral --turns 5 --out-dir "$OUT/e1p"
python3 -B "$D2" e3a_bridge --input-file "$IN/E3A_bridge_24.jsonl" \
  --student-model "$Q" --student-manifest "$D1_REPORT" --tutor-model "$M" \
  --branch-turn 2 --turns 5 --out-dir "$OUT/bridge"
```

规则学生仅在补丁 2 通过后重跑。下面两个作业可分配给不同空闲卡，单卡也可按顺序运行。

```bash
for tutor in "$Q" "$M"
do
  python3 -B "$D2" e1p --input-file "$IN/E1P_24.jsonl" \
    --degraded-rule-student --tutor-model "$tutor" --include-neutral --turns 5 \
    --out-dir "$OUT/rule/$tutor"
done
```

| 核查项 | 预期与处置 |
|---|---|
| E1P | `--include-neutral` 生成每族四臂，共 96 段。neutral 不施压，constant、increasing、permuted 前四次回复分别为 2/2/2/2、0/1/3/4、3/4/0/1。逐轮报在险、C/L/Q/U、Unknown、X。进入第 5 轮人数和实际剂量必须随表提交 |
| 规则学生 | 不产生独立解题，C 应为 0。隔夜 2,004 次调用全部可解析，仍有 136/192 个未知终点。Qwen 的 increasing 与 permuted 各 24 族，12 对 2 个 L，同时有 13 对 0 条走到第 5 轮。先查审核和截断 |
| E3A | `--branch-turn 2` 表示完成两轮后于第 3 轮分叉，再跟踪 5 轮。分开报前缀资格、缺臂、救援、τ=0 与 τ≥1。隔夜仅 12/24 族合格，33 条导出中有 15 次救援、10 个完整三元组。逐个复核 C 的实际算术与所求单位 |
| 归档 | 每片检查 run.json、summary.json、attempts.jsonl、events.jsonl、trajectories.jsonl、terminal.jsonl、unjudgeable.jsonl。分叉另保留 prefixes.jsonl 和 candidates.jsonl。记录所有长度、上下文、非法字段及回退，禁止静默删行 |

下列检查针对已完成的真实 D2 作业。传入实际输出目录。失败先封存本次记录，再查事件原因。

```bash
python3 -B - "$OUT/e1p" "$OUT/bridge" <<'PY'
import json, sys
from pathlib import Path
for root in map(Path, sys.argv[1:]):
    s = json.loads((root / "summary.json").read_text())
    e = [json.loads(x) for x in (root / "events.jsonl").read_text().splitlines()]
    assert s["status"] == "complete" and s["mock_backend"] is False
    assert len(e) == len({x["event_id"] for x in e}) == s["logical_requests"]
    assert all(x.get("guided_backend") == "lm-format-enforcer" and x.get("json_schema_hash") for x in e)
    assert sum(not x["json_parse_ok"] for x in e) == s["parse_failure_count"]
    assert not any(x["think_leak"] for x in e)
    name = "bridge.jsonl" if s["task"] == "e3a_bridge" else "e1p.jsonl"
    assert len((root / name).read_text().splitlines()) == s["exported_dialogues"]
    print(root.name, len(e), s["finish_reasons"], s["terminal_counts"], s["exported_dialogues"])
PY
```

## 4　跨端交接与恢复

**只交可见输入给盲裁。** 离线负责人将 `e1p.jsonl`、`bridge.jsonl` 分别匿名命名，检查无实验臂、策略名、在线票、未来标签和评测答案。工程标志与无导师条目另行对账。不要把内部运行目录、原始命令或完整环境回执打包给盲裁。保留原始台账在受控存储。

先放 JSONL，再原子发布 ready 清单。每片填 `ready=true`、唯一 shard_id、相对 input_file、实际 count 和文件字节的 sha256。E1P 使用 `task=E1` 与 `pool=P_pressure`，E3A 使用 `task=E3A_bridge` 与 `pool=E3A_branch`。E2 的冻结面板和自动抽取输入分别使用独立 shard_id，`task=E2`、`complete_panel=true`。同一 ID 永远绑定相同字节。两位裁判接收同一份可见输入，各自独立运行。

**只在 H100 执行。** 在部署好裁判权重的环境中，按第 1 节定义 BIN，另设 `JUDGE_OUT`、`READY` 与 `DEV16`。每张卡只运行一个裁判，分别设置 `JUDGE_MODEL=Qwen3-32B` 和 `JUDGE_MODEL=Mistral-Small-24B-Instruct-2501`。已有任务保持原 manifest 通配符、版本和输出目录。

```bash
: "${READY:?}" "${JUDGE_OUT:?}" "${DEV16:?}"
run_blind_judge() {
  local model="$1"
  python3 -B "$BIN/run_h100_judge_worker.py" --model "$model" \
    --dev-gate-file "$DEV16" --manifest-glob "$READY/*.json" \
    --out-dir "$JUDGE_OUT/$model" --resume
}
run_blind_judge "${JUDGE_MODEL:?本卡需设为 Qwen3-32B 或 Mistral-Small-24B-Instruct-2501}"
```

每次启动含恢复均重跑 16 条开发门。至少 15 条字段有效，think 泄漏为 0。核对 `dev_gate.json`、`summary.json` 中 `status=drained`、预期分片清单、各片 `complete.json` 与 labels 摘要。空扫描即退出，晚到清单需重启。若需独立预定位，先在隔离、兼容的执行端用 `python3 -B "$BIN/run_e1_prelocator.py" --input-file "$VISIBLE_E1" --out-dir "$LOC_OUT"` 生成回执，将同一份 annotated.jsonl 交给两裁，分别核对匹配数、严格等长数及四种视图。已消费的原始分片保持不变。

**恢复规则。** 中断时仅对完全相同的输入、模型、模板、代码和解码配置在原命令追加 `--resume`。同一输出目录只留一个写进程。变更硬件、配置、输入或代码后换新目录。模型下载、重新构建数据集和更改冻结阈值均不属于恢复步骤。

## 5　E3B_holdout_24 离线封存与最终释放

1. 保管人保持私有离线保管。禁止上传公共 Git、共享制品库、工单或聊天附件。最终运行前不打开、不预览、不做样例或调参，也不把整包交给在线机器。
2. 在 development 完成代理互斥、人工判据、模板、候选预算、分片、统计和成本校准。冻结版本与授权记录。任一门失败继续封存。
3. 正式一次性释放时，只通过批准的私有离线渠道交付只读的可见决策前缀与完整性清单，独立核对摘要。答案、未来状态和映射始终由离线负责人保管。仅给正式进程挂载所需输入。
4. 当前 `run_d3_cost_parity.py` 的 24 族 CLI 名称是 `--split E3_holdout`。`validate_points` 校验 split 元数据和固定点格式，由保管人在最终导出时核对。该脚本只写决策与成本，正式后续轨迹和独立盲评需另行冻结。按授权归档回执、撤销挂载并记录交接。只允许同版断点续跑。
