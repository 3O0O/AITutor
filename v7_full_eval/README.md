# AITutor V7 · V3 全规模评估

本目录实现分层配对实验、双卡分波调度和独立盲评。[提示词目录](rendered_prompts_v7.md) 来自合成输入和实际请求构造器。[四卡协作手册](COLLABORATOR_910B_RUNBOOK_V7.md) 说明昇腾环境的验收、盲评和第二阶段复现。协作设备不接管第一阶段的在线生成。

## 公开文件与私有材料

公开范围为本目录的源码、测试、本文、协作手册、合成提示词、pytest 配置和注册表中的协议、合成索引与带核验状态的分片坐标。仅发布逐项检查过的文件。禁止递归加入整个工作目录。原题、答案、排除记录、盲评映射及复核材料留在 `private/`。所有生成记录、设备服务日志、投票和盲包留在 `runs/` 或 `private/`。两者和临时目录均不发布。历史开发实验的本地证据保存在 `private/legacy/`，修订后的请求不可沿用原实验的缓存。

保留同级 v4_multiturn、v5_error_intervention、v6_closed_loop 依赖。使用 Python 3.12、SymPy 1.14.0、pytest 和 DuckDB 1.3.2。在本目录运行离线检查。

```bash
set -euo pipefail
umask 077
mkdir -p runs/tmp private/reports
export TMPDIR="$PWD/runs/tmp" PYTHONPATH=.:.. PYTHONDONTWRITEBYTECODE=1
python3 -B -m pytest -q --basetemp="$TMPDIR/unit"
python3 -B render_prompts_v7.py
```

## 分片

授权的完整工作区通过 `prepare_shards_v7.py` 核对历史文件及原始数据指纹。首建需要保管人提供的 `private/gsm_hashes.json`，按十进制行号保存原始 SHA-256 和四个转换视图。不得以缺失的历史指纹代表零重叠。初筛数据只保存在 `private/preliminary/`，公开坐标标记为 `verified=false`，生产程序拒收。该状态下使用 `--preliminary --download` 和 `--preliminary --verify` 复现候选清单。获得已核验的 `registry/v3_shard_registry.json` 后，公开工作区可按固定坐标重建分片。

```bash
python3 -B prepare_shards_v7.py --download
python3 -B prepare_shards_v7.py --verify
```

重建校验固定上游版本、哈希、行号、分组和分片字节。外部复现者无法凭公开坐标重新审计未共享的历史数据。Track A 按上游难度四分位分层，前 40、100、160、320 题分别有 14、11、7、3 个累积方法。两位导师共 4,240 条轨迹。前 80 题另做完整对话后测。冷测与遮蔽后测各 16 次，末答与完整对话后测各 4 次。Track B 以登记表中的合格问题数为准，按来源分开分析。每个 Eedi 问题只保留一个以学生发言结束的前缀。

Native 和三个思考组草稿开启原生思考，共享 10,240 总上限。控制器思考预算仍为 1,400、2,048、640、768，放行检查关闭思考。合并边界组共用初诊、指导、五个候选和放行结果，评审时按前缀打乱无标签的教学描述。原始引文、算术等号校验和分层选择规则保持冻结。角色异常只在完成后标记，保留所有轨迹。两个独立题族若碰巧产生相同文本，缓存仍分开计费。

## 里程碑复核

在保管机执行 `python3 -B review_v7.py worksheet`，生成与注册表摘要绑定的私有工作表。题面与来源答案供线下核对，工作表排除迁移题、未来对话和方法。对每题填写里程碑列表，每项包含 `id`、`criterion`，并填写等价解法说明。核验过的清单保存在该工作表同目录的 `cards.json`。执行 `python3 -B review_v7.py check` 得到卡片摘要。两位审阅者各自独立提供同目录的确认文件，字段为 `reviewer`、`confirmed` 和 `criteria_digest`。有分歧先处理并重新核对。执行 `python3 -B review_v7.py accept --reviews "$R1" "$R2"` 登记两份确认，程序校验文件、身份代号和摘要，人工核验的真实性由负责人确认。预备清单只允许生成空工作表。

## 双卡生产

两台工作机均固定 vLLM 0.36.0、Transformers 5.27.1、Python 3.12 和 SymPy 1.14.0。另需 aiohttp、cryptography、原始 BF16 权重及匹配的 CUDA 环境。设 `V7_CLUSTER_ROOT` 为包含本目录的独立远端工作区，模型与推理环境分别位于该工作区同级的 models 与 vllm-venv。两台均使用相同的只读参考代码、注册表及私有分片。协调机另有独立的 Eduardo 分词文件，位于 `private/tokenizers/Eduardo-27b/`。Llama 只在协调机。

- 协调机独占运行 Llama 或 Qwen。工作机独占运行 Eduardo 或第二个 Qwen。27B 使用 48 路、上下文 24,576，学生使用 256 路、上下文 16,384。两者启用前缀缓存、分块预填充，显存比例 0.90，批量令牌上限 8,192。
- 工作机只提供认证加密的任务接口。两机 `private/link/channel` 使用同一把独立 Fernet 密钥，权限限制为所有者。协调机的 `private/link/endpoint` 存放平台签发的 HTTPS 地址。所有推理端口仅监听本机。分配独立服务入口后，在工作机执行以下命令。

```bash
nohup setsid python3 -Bu peer_v7.py --listen "$LISTEN" </dev/null >>runs/peer.log 2>&1 &
```

协调机先执行 `python3 -Bu smoke_v7.py`。开发集需要另行授权提供。核验两个完整的首轮决策场景、学生回复、未裁剪的判断记录和分组共享。验收回执保存为 `private/smoke_review.json`，包含实测收据、代码摘要和复核标记。正式生成前双人独立核验里程碑并保存 `private/review.json`。只在方案负责人明确批准并提前登记时序变更时，才可先生成并封存，继续禁止 IW 评审及结果分析。未确认的变更不生效。

```bash
python3 -B campaign_v7.py
nohup setsid python3 -Bu campaign_v7.py --run </dev/null >>runs/campaign.log 2>&1 &
```

从 S1 至 S4，再从 TB1 至 TB4，最后从 S5 至 S8。协调机以 SQLite WAL 保存题族状态，以分组提交的请求日志保存原始响应和逻辑计费。每个完整题族通过配对、停止、学生终答及后测数量检查后才提交。工作机缓存已落盘的响应，超时轮询按请求标识重取。服务切换先排空在飞任务并核对已登记进程的身份。分析队列估算超过 78,000 输出 token 时，空闲工作机可分担 Qwen。实际切换还取决于 Eduardo 和学生积压。

监控 `runs/stage1/progress.json`、`ledger.sqlite` 及每片的 `usage.json`。中断后以相同版本和相同命令恢复。已提交的题族重新检查摘要，日志仅允许修复未完成的最后一行。学生对话耗尽尝试时隔离该题族并记录异常，后测耗尽则保留分母和失败标记。断电前尚未写入的 GPU 工作可能重做。批次构成会影响同种子的采样结果。各主机仅在本机独立工作区存在 `AUTO_SHUTDOWN_ON_COMPLETE` 且全程完成后请求关机。

## 盲评

每片完成后，`blind_v7.py` 在 `runs/stage1/judge_export/` 按模型导出当前可判断的匿名任务及摘要。先锁前缀再开放后续判断。未提供经核验的里程碑卡时只能生成卡壳诊断任务。第二裁判按题族与方法保留双导师配对，每个 A 分片选 80 条，每个 B 分片选 120 条。使用 `blind_v7.py advance --help` 查看逐轮锁票接口。不得把映射、私有决策轨迹和后测传给裁判。各模型固定后端，不把判词反馈给在线控制器。
