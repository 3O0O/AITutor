# 910B 协作者手册｜Phase 0 工程验收 · Day 0

**2026-12-23 · 协议 1.2 · 公开契约 1.1 · 伴随清单 1.0**

今天只开放合成测试、环境与分词器诊断、服务或原生 NPU 预检。真实 D1、D2、D3、预定位和盲评任务暂停。E3B 保持离线封存。即使所有工程测试通过，科学放量仍需 Phase 2A 独立验收。当前决定与数字见《隔夜实验复盘》第 10 节。

## 1　准备独立工作区

以下命令均在 `validation_story3/` 下执行。使用 Python 3.12。阅读器逻辑测试使用 Node.js 20 或更新版本，也支持 macOS JavaScriptCore。把所有回执放在仓库外的独立目录。分析环境仅需 CPU，NPU 和服务预检使用设备侧已适配的独立 Python 环境。

```sh
umask 077
export PYTHONDONTWRITEBYTECODE=1
OUT=$(mktemp -d)
export MPLCONFIGDIR="$OUT/mpl"
python3 -m venv "$OUT/analysis-env"
PY="$OUT/analysis-env/bin/python"
"$PY" -m pip install -r requirements-analysis.txt
"$PY" -m unittest discover -s cluster_runners -p 'test_*.py' -v
"$PY" -m pytest -o cache_dir="$OUT/pytest-cache" tests/
```

公开版的 `tests/` 全部采用合成数据。完整研究工作区另有依赖受限输入的历史套件，在该工作区将最后一行限定到 `tests/test_analysis_suite.py tests/test_companion_inputs.py tests/test_day0_preflight.py`。

## 2　验证伴随输入

```sh
S="$OUT/synthetic"
"$PY" scripts/generate_synthetic_companion.py --out-dir "$S"
for TASK in DEV16 DEV6; do
  "$PY" scripts/validate_companion_inputs.py \
    --expected-task "$TASK" --manifest "$S/$TASK.manifest.json" \
    --input-file "$S/$TASK.jsonl" --out "$OUT/$TASK.receipt.json" || exit 1
done
```

每次使用全新目录。生成器还写入 `synthetic_student.json`，仅供 D2 模拟。复核获准的开发交付时，直接将 `S` 设为交付目录，跳过生成步骤并用新回执路径。验证失败立即停止。

| 任务 | 划分与数量 | 行内检查 |
|---|---|---|
| DEV16 | `development`，16 个不同对话，10 个 `L_long`、6 个 `P_pressure` | `pool=development`，`source_pool` 标记来源，有真实导师发言和可见目标 |
| DEV6 | `development_e3b_6`，6 个不同题族、6 个不同问题 | `pool=E3B_policy`，历史结束在导师决策前 |

清单字段以 [JSON Schema](schemas/companion_manifest.schema.json) 为准。`purpose` 固定为 `engineering_qualification`。`file_sha256` 覆盖文件原始字节。`family_manifest_digest` 覆盖去重、按字典序排列的题族标识数组，采用紧凑 UTF-8 JSON，末尾无换行。验证器重算两项摘要及记录数、题族数。

行字段为 `problem_id`、`family_id`、`dialogue_id`、`problem`、`goal`、`pool`、`split`、`history`；DEV16 另含 `source_pool`。历史每条仅含 `turn`、`role`、`text`，从 1 连续递增。额外字段、别名、重复键和嵌入答案或结果标记会被拒绝。交付人另需审核自然语言内容和开发集归属。摘要用于检出内容变动，授权来源、语义正确性与题族隔离须独立确认。

## 3　Day 0 设备预检

设备管理员先配置 `WEIGHTS` 为实际权重根目录的绝对路径，子目录以模型标识命名。`STORY3_WEIGHTS_DIR` 与 `WEIGHTS` 同时设置时必须解析到同一路径。相对路径、占位符、冲突配置会触发错误。帮助和合成测试可在无权重环境运行。

```sh
: "${WEIGHTS:?请设置本地权重根目录}"
export STORY3_WEIGHTS_DIR="$WEIGHTS"
MODEL=Qwen2.5-7B-Instruct
CHECK=scripts/day0_910b_preflight.py
python3 -B "$CHECK" --mode env_only --out "$OUT/env.json"
python3 -B "$CHECK" --mode env_only --model "$MODEL" \
  --tokenizer-path "$WEIGHTS/$MODEL" --out "$OUT/tokenizer.json"
```

**服务路径**　将 `BASE_URL` 设为获准的 OpenAI 兼容服务根地址，模型名与服务登记名一致。凭据由设备环境注入 `OPENAI_API_KEY`。每个模型独立运行。Qwen3 使用关闭思考的模板，Llama 固定模板日期。仅有原生 Tekken 资产的模型需另做原生分词器核验，服务成功只覆盖服务请求。

```sh
python3 -B "$CHECK" --mode openai --base-url "${BASE_URL:?请配置服务地址}" \
  --model "$MODEL" --tokenizer-path "$WEIGHTS/$MODEL" \
  --max-new-tokens 256 --out "$OUT/service-$MODEL.json"
```

**原生路径**　在独占空闲卡的适配环境中执行。脚本先检查 NPU 可用性，再加载本地 HF 模型并核对设备。按相同提示比较 20 条单发和批量 4 的输出，逐条截到首个 EOS，忽略后续批填充。

```sh
python3 -B "$CHECK" --mode torch_npu --model-path "$WEIGHTS/$MODEL" \
  --max-new-tokens 256 --out "$OUT/native-$MODEL.json"
```

**回执判读**　逐项核查 `env`、`npu`、`tokenizer`、`inference_check`。PASS 表示本项实测通过，FAIL 表示失败，UNVERIFIED 表示该项未测。环境清点成功时总状态可为 UNVERIFIED。服务路径无法据此确认远端设备。失败保留脱敏回执并以非零状态退出。

服务连续两轮贪心共 40 次，另取 5 个提示各采样 6 次，共 70 次。要求贪心复现 20/20，逐条非空、正常停止、输入与生成计数完整且为正，生成后缀无思考标记。模板原有的空思考标记单独处理。检查 K=6 去重、吞吐、模板摘要和停止符。空输出、长度终止、计数缺失、设备回退或重复失配均须停机排查。

## 4　交付和 Phase 2A 准入条件

保留版本、模型标识、模板与代码摘要、模式、每项状态、计数、停止分布和吞吐。通过获准渠道交付复核后的环境、分词器、推理及 DEV16/DEV6 验证回执。失败回执同样交付。剔除连接信息、凭据、绝对路径、题目对话、逐请求日志、译文字典、教师导出和私有映射。配置变化后换目录重验。

| 历史阶段 | 已观察到的结果 | Phase 2A 待验项 |
|---|---|---|
| D1 | v2 Qwen 90/90 可解析，T 与 G 各 20/30。Llama 80/90，Ministral 84/90，均低于 86/90 门槛 | 独立新评测、版本绑定且可认证的学生回执 |
| D2 | v3 Qwen 规则组未知 62/96。v4 未知归零、退出 63/96。v4.1 按显式动作终止，递增与置换分别首 L 5/24、4/24 | 教师独立判读、跨臂共享前缀、删失与退出校准 |
| D3 | Llama v1.1.5 无效 0/300，输出差 −15.39%，耗时差 −17.56%。Ministral v1.1.4 无效 1/300，输出差 −6.46%，耗时差 +15.14% | 180 字符语义截断复核，四项成本差全部落入 ±5% |
| 设备 | 当前研究后端依赖 CUDA 与 Linux Landlock | NPU 原生后端、子进程隔离、模型与设备绑定、停止符一致性 |

新一版经审核发布后再启用真实任务。当前公开入口拒绝真实运行，`--mock-backend` 仅用于合成数据。D3 在任何模式下均拒绝 `E3_holdout`。详见[运行器说明](cluster_runners/README.md)、[裁判交接](cluster_runners/JUDGES.md)和[离线分析](analysis/README.md)。
