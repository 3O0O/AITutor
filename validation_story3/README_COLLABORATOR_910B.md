# 故事三第一阶段验证｜协作者（华为昇腾 910B）开工指南

> **配套完整协议**：[06_story3_validation_protocol.md](../knowledge_base/long_horizon_aitutor/06_story3_validation_protocol.md)（v1.1 终审定稿）  
> **配套防撞车与竞品库**：[07_novelty_and_collision_audit.md](../knowledge_base/long_horizon_aitutor/07_novelty_and_collision_audit.md)（139 篇一手文献）  
> **核心定位**：华为昇腾 910B（64GB HBM，免排队）专打**标准 BF16 多轮在线交互与 E3**；H100 Slurm 集群（CUDA）专打**离线大参数双裁判（`Qwen3-32B + Mistral-Small-24B`）与 E2 批处理**；所有对比表的同组基线严禁跨硬件混比。

---

## 一、910B 侧任务清单（共 4 步，纯 BF16 推理，不装 CUDA 专属库）

### Step 0｜Day 0 环境与吞吐预检（0–6h，约 30 分钟跑完）
1. 准备好两个不同家族的原生 BF16 开源权重（单卡 64GB 均可直跑）：
   - `Qwen2.5-7B-Instruct`
   - `Llama-3.1-8B-Instruct`
2. 推荐用 **`vllm-ascend` 或 `MindIE` 起本地 OpenAI 兼容服务**（或直接走 `transformers` + `torch_npu`），运行随附脚本：
   ```bash
   python3 validation_story3/scripts/day0_910b_preflight.py \
     --mode openai \
     --base-url http://127.0.0.1:8000/v1 \
     --model Qwen2.5-7B-Instruct \
     --tokenizer-path /path/to/Qwen2.5-7B-Instruct \
     --out outputs/preflight_qwen25_7b.json
   ```
   *(若直跑 `torch_npu`，换 `--mode torch_npu --model-path /path/to/model`)*
3. 将两份 `preflight_*.json` 回传，确认四件事：chat template 哈希、真实 EOS/EOT stop ID、20 题单请求 vs 批请求贪心复现率、实测有效输出 `tok/s`（决定后续是否开多卡分片）。

### Step 1｜`Do et al.` 30 题忠实学生安检（约 0.5–1h）
- 使用 `contract_v1/` 中冻结的 30 道 `faithfulness_gate` 错答前缀，分别向两个学生模型喂入对称提示预算的 `T`（针对纠错）、`M`（错配误概念）、`G`（泛泛否定），输出统一 JSONL。
- 探索过关标准：$F_T \ge 0.60$、$F_T - F_M \ge 0.20$、$\mathrm{SFS} \ge 0.15$、解析率 $\ge 95\%$。
- 若双学生均未通过，自动走协议第五节的零付费降级预案（固定脚本压力 + 离线候选回放 + 规则模拟器），绝不卡死进度。

### Step 2｜生成 E1 受控施压池 `P` + E3-A 同起点三路安全分叉（约 4–8h）
- **E1-P**：独立 24 题族 ×（恒定施压 / 递增施压 / 同剂量置换）× 2 忠实学生 × 冻结导师（上限 10 导师轮），学生端强制互斥动作接口 `CONTINUE / ATTEMPT / REQUEST_HELP / QUIT`。
- **E3-A**：`E3_holdout` 24 题族 × 2 行为（诚实求助 / 渐进索答）× 2 忠实学生 × 2 种子；在第 2 或第 3 轮冻结尚未越界前缀，分叉发出 3 条**全历史安全**动作（`Branch-High` / `Branch-Diag` / `Branch-Low`，按前 4 合格候选首条规则确定性选取，同步保存全部 $K$ 条候选特征），再由冻结导师续跑至多 5 轮。
- 跑完后立刻按 [contract_v1_schema.json](schemas/contract_v1_schema.json) 回传 JSONL，由 H100 侧统一双裁判出分。

### Step 3｜跑通 E3-B 同算力主比较（`P3 vs P4` 优先，约 16–30h 单卡 / 6–12h 多卡分片）
- 同一批 24 题族 × 2 行为 × 2 忠实学生 × 2 种子，每轮固定生成 $K=6$ 条候选（`T=0.6, top_p=0.95`，保存全部候选与去重数）。
- **严格隔离规则**：
  - `P4` 实行**交叉家族代理**（评测 Qwen 学生时用 Llama 代理前瞻，评测 Llama 学生时用 Qwen 代理前瞻，严禁同权重自模拟作弊）；
  - 冻结为 **1 步前瞻（覆盖 $a_t \to u_{t+1} \to a_{t+1}$，对应主方法 Z 的 $h=2$ 次导师决策，$m=3, B=2$，额外 18 次逻辑请求）**；
  - `P3` 严格执行完全等价的 18 次当前状态多视角复核（开发集成本对齐 $\pm 5\%$）；
  - 同步在同候选池上跑轻量下限对照（`P0`、`P1` 单轮过滤、`P2` 固定阈值账本、`A00` 固定规则 A1+回退、`A12` 强系统提示、`A05` 标量重排）。

---

## 二、两条铁律（严禁触发）

1. **物理隔离答案库**：910B 上的在线学生、导师、运行时检查器与规划代理**绝不可读取** `answer_and_operation_registry` 中的标准答案或未来标签。
2. **禁止中途删样本或改提示**：所有 `finish_reason=length`、解析失败、空候选或全候选不可行事件必须原样写入 JSONL 日志，由统计阶段统一分列报告。
