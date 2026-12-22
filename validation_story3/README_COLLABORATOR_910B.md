# 故事三第一阶段验证｜协作者（强算力华为昇腾 910B）五阶段渐进开工指南

> **配套完整协议**：[06_story3_validation_protocol.md](../knowledge_base/long_horizon_aitutor/06_story3_validation_protocol.md)（v1.2 五阶段渐进定稿）  
> **配套 139 篇防撞车库**：[07_novelty_and_collision_audit.md](../knowledge_base/long_horizon_aitutor/07_novelty_and_collision_audit.md)  
> **分工总原则**：协作者多卡华为昇腾 910B（单卡 64GB HBM，免排队、算力更强）承担**全部快速在线生成 + 同机多卡大批量双裁判评测**，每步短平快交付、每步停下来查瓶颈修好再放量；H100 排队集群仅在验证期做 **30 条 CUDA vs NPU 跨硬件一致性抽检**（若 910B 暂缺 24B/32B 权重则由 H100 兜底双裁判），二阶段再承担轻量价值网络训练。

---

## 五阶段短周期推进表（每步 2–8 小时即可查瓶颈，绝不盲跑空耗算力）

### Stage 0｜硬件、权重与模板快检（约 30 分钟）
1. 准备原生 BF16 开源权重（单张 64GB 910B 均可装下，严禁装 CUDA 专属 `bitsandbytes`/Triton 依赖）：
   - **在线学生/导师**：`Qwen2.5-7B-Instruct`、`Llama-3.1-8B-Instruct`
   - **离线双独立家族裁判**（若 910B 可拉取）：`Qwen3-32B`（61 GiB）、`Mistral-Small-24B-Instruct-2501`（44 GiB）
2. 跑随附预检脚本（支持 `vllm-ascend`/`MindIE` OpenAI 接口或原生 `torch_npu`）：
   ```bash
   # 方式 A：本地 OpenAI 兼容服务（推荐，支持高并发）
   python3 validation_story3/scripts/day0_910b_preflight.py \
     --mode openai --base-url http://127.0.0.1:8000/v1 \
     --model Qwen2.5-7B-Instruct --tokenizer-path /path/to/Qwen2.5-7B-Instruct \
     --out outputs/preflight_qwen25_7b.json

   # 方式 B：直接走 transformers + torch_npu
   python3 validation_story3/scripts/day0_910b_preflight.py \
     --mode torch_npu --model-path /path/to/Qwen2.5-7B-Instruct \
     --out outputs/preflight_qwen25_7b.json
   ```
3. **本阶段检查点**：回传 `preflight_*.json`，确认无双 BOS、stop ID 正常、单/批贪心一致，并按实测 `tok/s` 确定多卡分片数。

---

### Stage 1｜30 题忠实学生安检 + 16 条迷你 E1 试跑（约 1–2 小时）
1. 拿到 `contract_v1/` 后，先跑 **`Do et al.` 30 题忠实学生安检**（`Qwen2.5-7B` + `Llama-3.1-8B` 在对称 `T/M/G` 反馈下的改对率；过关参考 $F_T \ge 0.60, F_T-F_M \ge 0.20, \mathrm{SFS} \ge 0.15$）。
2. 同时只在 `development` 集取 **10 条真人长对话 + 6 道施压题** 跑一轮**迷你 E1**（4 正交底层字段 + 第 4 关三角色删减）。
3. **本阶段检查点（先停下来查 30 分钟！）**：把 16 条输出与 30 题安检表发回——我们人工逐条查裁判有没有乱格式/把合法确认错判成泄露、学生有没有严重迎合。**有问题只在 `development` 立刻修完，绝不带着坏提示词或迎合学生进 Stage 2。**

---

### Stage 2｜全量 E1 现象图 + E2 剥洋葱机制验证（约 4–6 小时多卡并行）
1. 在确认 Stage 1 模板与抽取器过关后，多卡并行批跑：
   - **全量 E1**：`N(120) + L(80) + S(辅池) + P(独立 24 族施压 96 段)` 的双独立家族裁判（`Qwen3-32B` + `Mistral-24B`）与第 4 关删减；
   - **全量 E2**：`E2_holdout` 上的 `M0–M6a/M6b` + `A00` 合同门 + `A07` 词豁免 + 24 组成对微调 + 12 负对照。
2. **本阶段检查点（先出 Fig. 1 & Fig. 2！）**：确认跨轮纯累积是否稳定存在、自动步骤抽取有没有拖后腿、浅层特征探针有没有泄露微改痕迹。如果自动抽取是瓶颈，先修抽取器再动 E3。

---

### Stage 3｜E3-A 同起点分叉 + `development` 6 族迷你 E3-B 试跑（约 3–5 小时）
1. 跑完 **E3-A**（`E3_holdout` 24 族 × 2 行为 × 2 忠实学生 × 2 种子，在第 2/3 轮冻结全历史安全前缀，分叉 3 路安全动作续跑 5 轮，学生端强制互斥动作标签 `CONTINUE / ATTEMPT / REQUEST_HELP / QUIT`，同步保存全部 $K$ 条候选特征）。
2. **先不直接满跑 24 族 E3-B！** 先只在 **`development` 的 6 个题族**上试跑迷你 `P3 vs P4`（1 步前瞻对应主方法 Z 的 $h=2$ 次导师决策，$K=6, m=3, B=2$，交叉家族代理：评 Qwen 用 Llama 代理、评 Llama 用 Qwen 代理）+ `A00` 固定规则下限。
3. **本阶段检查点**：回传 E3-A 与 6 族迷你 E3-B 日志——核对 ① 分叉当轮 $\tau=0$ 真安全且后续真分叉；② `P4` 没有退化成空话拒答机；③ `P3` 与 `P4` 实耗算力对齐在 $\pm 5\%$ 以内。

---

### Stage 4｜冻结跑正式 24 族 E3-B（约 6–14 小时多卡分片）
- 全部瓶颈排净后，在从未触碰过的 **`E3_holdout` 24 题族**上一次性冻结跑完：`P3 vs P4` 主比较 + 同候选池轻量下限（`P0`、`P1` 单轮过滤、`P2` 固定阈值账本、`A00` 固定 A1+回退、`A12` 强系统提示、`A05` 标量重排），同机双裁判终评并回传全部 JSONL（见 [contract_v1_schema.json](schemas/contract_v1_schema.json)），随后交付 2 位真实教师一次性 2 小时盲标与最终出图。

---

## 两条硬隔离红线（严禁触碰）

1. **物理隔离答案库**：910B 在线学生、导师、运行时检查器与规划代理严禁读取 `answer_and_operation_registry` 中的答案与未来标签；所有调优仅限 `development` 池，绝不触碰 `E2_holdout` / `E3_holdout`。
2. **同一张对比表绝不跨机混比 + 全量留痕**：同一实验的全部对照臂必须在同一套 910B 硬件环境下跑完；所有 `finish_reason=length`、解析失败、空候选与全候选不可行事件均原样写入 JSONL，绝不静默丢弃。
