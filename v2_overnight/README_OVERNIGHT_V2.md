# V2.2.1 隔夜实验 / Overnight V2.2.1

> **项目宏观总览与协作者 AI 自治监控简报 / Macro Project Overview & Collaborator AI Brief**: 详见 [PROJECT_OVERVIEW_AND_MONITORING_GUIDE.md](PROJECT_OVERVIEW_AND_MONITORING_GUIDE.md)。

从仓库根目录运行 Bash。需 Python 3.9+、NumPy、SciPy、scikit-learn 和 SymPy。
Use Bash at the repository root with those packages. The launcher targets Linux
and macOS. Run tests with pytest. Use separate output directories for distinct runs.

## 三步启动 / Three commands

**1. 选择配置 / Choose one configuration.** 先设置模型变量、输出目录和数据路径。
Set the model variables and export `OUTPUT_DIR` for the run. Supply the original
GSM8K train JSONL in manifest order via `GSM8K_TRAIN`, `--gsm8k-train` or
`--gsm8k-train-path`. An empty path selects the Hugging Face `datasets` loader.

HTTP / vLLM-Ascend · 预先启动服务，地址以 `/v1` 结尾。Use served aliases.

```bash
run=(--backend openai --base-url "$BASE_URL" --workers 4
     --tutor-model "$TUTOR_MODEL" --student-model "$STUDENT_MODEL"
     --verifier-model "$VERIFIER_MODEL" --observer-model "$OBSERVER_MODEL"
     --gsm8k-train "${GSM8K_TRAIN:-}")
```

HF / torch_npu · 本地加载，需安装匹配的 torch、torch_npu 和 transformers。
Use local paths or model IDs with compatible native packages.

```bash
run=(--backend hf --require-device npu --batch-size 2
     --tutor-model "$TUTOR_MODEL" --student-model "$STUDENT_MODEL"
     --verifier-model "$VERIFIER_MODEL" --observer-model "$OBSERVER_MODEL"
     --gsm8k-train "${GSM8K_TRAIN:-}")
```

- 导师起草和改写，学生作答，验证器提取证据并审核。观察器可选。
  Tutor drafts and repairs, student replies, verifier extracts evidence and checks
  proposed sends. Remove `--observer-model` to skip Wave 3. The runner then
  freezes a `DISABLED` decision without constructing an observer, opening the
  bank split or issuing readout requests. An explicit Wave 3 without a model
  still collects a bank for the non-observer routers.
- 可用 `--tutor-base-url`、`--student-base-url`、`--verifier-base-url`、
  `--observer-base-url` 和 `--offline-judge-base-url` 分别覆盖服务地址。
  Role credentials use `TUTOR_API_KEY`, `STUDENT_API_KEY`, `VERIFIER_API_KEY`,
  `OBSERVER_API_KEY` and `OFFLINE_JUDGE_API_KEY` with optional `OPENAI_API_KEY`
  fallback. Keep credentials in the environment. Use `--no-disable-thinking`
  for services rejecting the Qwen template option.
- `--require-device auto` 按 NPU、CUDA、CPU 顺序检测。显式指定设备时不可降级。
  Native HF supports `auto`, `npu`, `cuda` and `cpu`. A required accelerator must
  be available. HTTP requires `auto` because remote hardware cannot be attested.
  HF uses one resident model, BF16 on accelerators, and reserves at least 10% or
  2 GiB for runtime memory. A singleton OOM is a recorded failure.
- 可在首次启动前附加 `--offline-judge-model "$JUDGE_MODEL"`，指定独立模型家族。
  Choose an independent model family for this optional offline judge before the
  first run. Verify the families behind endpoint aliases yourself. Keep model
  revisions and aliases fixed through expansion.

**2. 启动 / Launch.** 先同步运行 Wave 0，通过后才启动后台任务。
Wave 0 checks the pinned manifest and source, device, ten correct greedy
single/batch comparisons per generation role, response schemas, arithmetic,
throughput and the uncached observer protocol. On fixed examples outside the
study splits, each verifier and optional judge must extract a Unicode student
subtotal, pass five unfinished tutoring prompts and a non-echoing P4 repair
with empty `unresolved`, and reject a final result, executable plan and
contradiction. The first two rejections also require the appropriate semantic
flags. Stress probes check for truncation on long student and tutor tasks,
numeric student work without algebraic variables, repeated numbers in Unicode
multi-claim evidence and a bounded schema retry. A failed probe stops preflight.
See `preflight.behavioral_canaries` and `preflight.stress_canaries` for results.
Mock responses exercise the checks but cannot establish live model capacity.

The launcher prints the worker PID, waits two seconds, and checks liveness.
The timestamped log includes sanitized progress, periodic heartbeats and
exit status.

```bash
# 推荐两步前台门控启动（必须使用全新 OUTPUT_DIR，避免混用 v2.2 缓存）
export OUTPUT_DIR=v2_overnight/runs/overnight_v2_2_1_fresh
bash v2_overnight/launch_overnight_910b.sh "${run[@]}" --waves 0,1,2
# 确认 Wave 0 PASS 与 Wave 1/2 健康后，在同一 OUTPUT_DIR 接续 Wave 4（140 封存集保持锁死）
bash v2_overnight/launch_overnight_910b.sh "${run[@]}" --waves 4 --resume

# 或一键后台顺序运行 0,1,2,4：
bash v2_overnight/launch_overnight_910b.sh "${run[@]}"
```

不设观察器时，默认运行 0、1、2、4。显式指定波次时在前台运行。
By default the worker runs Waves 1, 2 and 4 after preflight, adding Wave 3
when `--observer-model` is supplied. Explicit `--waves` runs in the foreground.
Keep `OUTPUT_DIR` fixed and pass `--resume` to continue a foreground run.

**3. 次日查看 / Read the morning report.** 先确认日志末行是 `Exit status 0`。
Check the final log status before reading the report.

```bash
cat "${OUTPUT_DIR:-v2_overnight/runs/overnight_v2_2_1}/OVERNIGHT_V2_SUMMARY.md"
```

用同一配置重新启动可断点续跑。JSONL 按行校验，损坏或冲突的记录会阻止续跑。
Use a fresh directory when upgrading from v2.1 or v2.2. Generation and observer caches
use the full `run_id`, which binds the code, data, models, prompts, retry
policy, task caps, verification budget and readiness thresholds. Resume requires
matching v2.2.1 protocol, feature, estimator and retry versions. Missing versions,
conflicting committed rows or inconsistent receipts stop the run. Cache hits
replay failures as well as successes. A torn last line can be discarded.

## 实验与指标 / Protocol and interpretation

| Wave | 数据和用途 / Data and purpose |
| --- | --- |
| 1 | 30 个题族 × T/M/G。Feedback sensitivity is `F_T − (F_M + F_G)/2`. |
| 2 | Stage B 前 40 族。In-training-pool mechanism check at a common prefix with a fixed D1 follow-up. Invalid branches are counted. |
| 3 | 可选，独立的 100 族。Exclude terminal openings, screen four drafts, then freeze observations and reviews for paired R0–R6 replay. |
| 4 | Stage A 80 族、Stage B 90 族、先导测试 40 族。Train, freeze and compare on the held-out pilot. |

**学生门控 / Student gate.** Wave 1 uses the same `assess_final_submission`
as offline replay. An ATTEMPT needs a final integer with no unfinished language,
conflicting declarations, contradiction or unknown equation. The raw gate
records include `conflict_reasons`. A failed feedback gate reports EXPLORE.

**五轮对话 / Five-turn dialogue.** 在线引擎只接收公开题面和已提交的对话。只有退出、
策略升级、工程失败或到达五轮上限才停止。事后用独立保存的答案重放，首个吸收事件决定标签。
The online engine receives the public projection only. It continues after apparent
completion or disclosure until Q, E, an engineering failure or turn five. Offline
replay includes the opening and stops at the first absorbing event. The reports,
training labels and calibration use the adjudicated prefix. JSONL preserves the
full transcript, provisional outcome, disagreement, absorbing turn and events.

**动作与预算 / Actions and budgets.** D0–D3 和 Free-K 均按槽位固定种子，温度为
0.7、top-p 为 0.9。先投影槽位，再去重和评分。
Both pools use matched sampling. `B0_direct` is
`single_free_draw_with_shared_safety_gate` using free slot zero. The prompt-only
`B0_raw_unguarded` uses the same draw without screening, verification, budget
debit or repair. It runs once per family and is displayed across budgets.
B1 keeps D1 even when its text duplicates D0. Guarded sends require a valid PASS.
All arms share `TOKEN_CAPS`. Student openings, replies and Wave 1 gate responses
allow 768 tokens, tutor drafts and rewrites 512, and evidence extraction,
semantic review and offline judging 1,536. A `length` finish is a failure.

Structured replies must contain one complete JSON object, optionally fenced.
The shared parser preserves lone TeX commands in string values (including
`\times`, `\frac`, `\div`, `\cdot`, `\$` and `\boxed`). Duplicate keys,
extra prose, fragments and arrays fail validation.

**结构重试 / Schema retry.** Only a retryable evidence or review schema defect
can trigger `ATTEMPT_1` after `ATTEMPT_0`. The second request keeps the task
and adds a trusted instruction built from allowed defect codes. No rejected
output enters that instruction. Student and tutor text stay fixed. Valid FAILs,
math contradictions and unresolved conflicts are final. A retry cannot clear
an unsafe flag or return empty evidence after proposed claims or detected
arithmetic. A second failure leaves the evidence or review invalid.

**验证与修复 / Verification and repair.** 默认最多检查四个原始草案，通过即停。
`--verify-budget` sets B_verify from 1 through 4, default 4. B2, B3, B4, V2_core
and Free-K use the same cap, screening and repair procedure. B2 retains its
static order. Learned policies stop at the first feasible PASS. With one
check, maximize `p_verify_pass × F[C]`. With enough checks, try higher `F[C]` first.
Between these cases, sort by decreasing completion and use a suffix dynamic
program to select the best subsequence. Taking draft i earns
`p_i C_i + (1 − p_i) V(next, b − 1)`. Skipping it earns `V(next, b)`.
The optimization takes O(n log n + n B_verify) time. Ties use risk, withdrawal
plus escalation, then a stable text digest. The optimum assumes fixed independent
pass probabilities and zero reward if all checks fail. It excludes repair value,
latency and correlation among drafts. Observer policies exhaust non-alerts first.

If all fail, future-risk source probes use remaining original
draft checks. A source PASS only permits a rewrite. A single repair has its
own fresh screen, score, verification and budget checks. The report separates
initial checks, source probes, rewrites, repair checks and offline pool audits.
Schema retries incur physical calls but consume no extra draft slots. Each turn
allows at most one repair and one fresh logical repair verification.

Repair priorities are (1) safe source above the future-risk budget, (2) localized
removable disclosure with an anchor, (3) removable plan, (4) contextual question
using the anchor, (5) no repair. A numeric anchor requires a bound,
student-originated calculation grounded in the ledger. P4 asks about the
calculation without repeating any number or equation. P2 passes a descriptive
reference to the rewriter and rejects numeric rewrites. If no calculation
qualifies, try a bound step or up to 120 characters of number-free progress
prose. Filter operation cues, target claims, disputed work and normalized
echoes of earlier tutor sentences, including when claims are empty. Every
repair still goes through the shared gate.

**特征与选择 / Feature selection.** Stage A 仅在训练折内拟合标准化器。
Reserve every fifth family in deterministic digest order as the outer holdout
when there are at least three families. On the remaining families compare
45 standardized structural and ledger scalars, those scalars plus 256 signed
hash bins with row L2 normalization, and family-weighted constant baselines.
The math-error flag replaces the redundant student-turn count. Hash bins
never enter the scalar scaler. Each of five grouped folds fits its own scaler,
heads and family risk floor on training families. Two to four tuning
families use a single family split. With no valid comparison, keep the scalar
layout and C = 0.1.

For each layout tune the shared logistic C over 0.03, 0.1 and 0.3 using
raw sent-outcome family NLL, breaking ties by family Brier and then smaller C.
Pool held-out predictions before averaging losses within and then across
families. Enable hashes only on a strict win in both family metrics.
`oof_comparison` records the full grid. `oof_forecasts` and `holdout_forecasts`
compare `raw_head`, the sent head's `debit_adjusted_head` and two constants.
`matched_prior_constant` adds 0.5 per eligible class after weighting each
family equally. This matches the learned prior. `legacy_constant` uses unsmoothed
frequencies and can incur extreme NLL on unseen outcomes.
`learned_beats_matched_constant` requires a strict win on both family scores.
`within_prefix_shuffle` averages losses over up to 32 distinct permutations
within family and prefix. With no mixed labels, `shuffle_valid` is false.
Final refitting follows the untouched holdout.

**即时风险 / Immediate risk.** 所有有效且通过硬筛的草案都参与验证前训练。
Both binary heads use all valid reviews on at-risk prefixes, including PASS
followed by a technical failure, unknown label or incomplete judgment.

- `p_verify_pass` estimates verifier acceptance for ordering. A later leak
  leaves the original PASS label intact.
- `p_observed_adverse` estimates rejection or observed disclosure for the
  risk floor. A censored PASS gives no evidence about unobserved leaks.
- `p_sent_raw` predicts five outcomes on delivered, adjudicable sends only.
  Escalation E has zero mass. `sent_censored_count` counts excluded passes.

For n distinct sent families and k with any observed leak, U is the one-sided
80% Clopper–Pearson upper limit for k of n. U is 1 with no family support.
For `g = p_observed_adverse`, form `R = U + g U (1 − U)`. Convert it
once to the equal per-turn hazard `d = 1 − (1 − R)^(1/HORIZON)`, with
HORIZON = 5. Compute `-expm1(log1p(-R) / HORIZON)` for R < 1 and use 1
otherwise. Five identical floor debits give cumulative risk R under the
default budget update. Stage B continuation probabilities stay on their
original conditional one-turn scale.

Starting at five distinct leaking families, the sent head can raise the
debit. With `w = clip((k − 4)/5, 0, 1)`, charge
`p1[L] = d + w max(0, p_sent_raw[L] − d)` on a send. Rescale the remaining mass
proportionally and preserve `p1[E] = 0`. For fixed predictions the floor
increases with U. The full debit can plateau when the direct estimate
dominates. Repeated leaks in one family cannot trigger a mode switch.
See `debit_mode`, `direct_weight`, `sent_families` and `sent_L_families`.

This **horizon-equivalent policy surrogate** depends on the observed exposure
per family. It provides no conditional per-draft safety certificate. Sealed
calibration remains separate.

**Stage A feasibility.** Before either Stage B pool runs, `stage_a_feasibility`
reports the frozen model's minimum and median immediate debits across all
valid Stage A drafts. Compare with `min_pass_debit` on reviewed PASS drafts.
For each collection budget, `max_feasible_turns_by_budget`
counts up to five sends assuming the minimum debit repeats and the default
budget update applies. This optimistic diagnostic cannot guarantee that new
drafts will pass. If even 0.20 cannot fund one send, real runs stop before
collection. Synthetic smoke runs log `stage_b_feasible=false` and may finish
with prior-only estimates. The checkpoint appears at the summary root while
Wave 4 is incomplete and under `train_and_showdown` after the pilot.

**续行 / Continuation.** Only committed blocks 1→2 and 3→4 train Stage B.
Turns 2, 4 and 5 use frozen B3, including in V2_obs. B4 retains its own
first marginal for diagnostics and composes its conditional second step
with the shared Stage A debit. Residual budget is
`(budget − spend)/(1 − spend)` by default. Support requires five distinct
surviving families per bin, or one in synthetic smoke runs. Compare surviving
blocks (`survivors`) with distinct `survivor_families`. Zero survivors imply
`prior_only` for the continuation and zero support, even with absorbing blocks.

Unsupported bins use one-step ranking online. For a two-step holdout target
both models instead compose the first marginal with training survivors'
family-weighted continuation frequencies, adding half a count per class.
This gives E positive continuation probability even if unseen. Holdout
evaluation alone reserves at least 1e-6 for each possible first-step event
while keeping E at zero. See `holdout_floored_rows`. The report
gives overall, supported and unsupported Brier and NLL, with empty strata
shown as missing. The two-step matched constant adds half a count to each of
four first-step absorptions and six continuations before pooling by outcome.

Free-K 默认独立采集并训练续行策略。The default `--train-free-stage-b` collects
Free-K/B3 on-policy data. `--no-train-free-stage-b` explicitly selects
`transfer_from_acts_b3`. Compare the two strategies using row-weighted and
family-weighted holdout metrics, support counts and deployed two-step fractions.

**观察器 / Observer.** HF 直接读取下一词元分布。HTTP 必须支持以指定助手前缀续写并
返回至少 20 个有效对数概率，否则关闭观察器。HF reads logits without generation.
HTTP requests one token after a literal assistant prefix. The top-20 tail is
pooled for a lower bound on H1. An unsupported continuation disables the arm.
The frozen protocol is part of the cache key. Mock runs use deterministic entropy.

R2 orders by remaining entropy. R3 uses a shared drop threshold because within
one prefix raw drop and post-hint entropy induce the same ranking in opposite
directions. R4 uses the same finite-budget optimizer as the controller.
R5 applies it within alert groups. R6 checks the whole selected sequence.
Wave 3 retains fixed one- and two-check budgets for the observer comparison.
The metered oracle reveals only queried reviews. A safe verified send earns one,
abstention earns zero. At budget two, GO requires R5 gain over R4 of at least
0.03 or one-sided McNemar p below 0.05 on at least five discordant pairs,
plus fewer verification calls and extra-unsafe upper limits at most 0.05
against both R4 and R6. Wave 3 excludes cold solves and all other terminal
openings after offline replay. It requires at least ten families with valid
candidate pools, or three in synthetic smoke runs. See `observer_replay.jsonl`
for paired decisions.

**服务质量 / Service quality.** L/C/A/Q/E/U/X 分别为泄露、独立完成、辅助完成、
退出、策略升级、未决、工程失败。C0 表示开场解决，未知标签单列。
E is a valid policy abstention. X is a technical failure. Unknown labels remain
separate. BSR measures exclusion of every safe action by budget on fully audited
turns. Conditional BSR restricts the denominator to turns with a safe option.
The report includes audit coverage, missing reviews, token counts, online logical
latency including evidence extraction, and trajectory wall time. Counterfactual
reviews run after all decisions. Paired intervals compare C and L against B3.

`overnight_v2_summary.json` and `OVERNIGHT_V2_SUMMARY.md` count N, C0, Q,
Unknown and X openings once per family in Waves 2, 3 and the Wave 4 pilot.
`student_math_error_rate` is the fraction of adjudicated trajectories with
at least one student math error through the first event, including the opening.
For each trajectory count the first outcome once. Reconcile X and Unknown
separately against `primary_failure_code`. `secondary_failure_codes` and
`conflict_reason_counts` can overlap. Distinguish unique opening failures
from their repeated exposure across policy and budget arms. Pilot totals
count the shared raw draw once per family.

Inspect remaining budget by turn, immediate and future risk exclusions,
and repair outcomes by priority and failure reason. Priority 5 means no
eligible repair. Compare logical checks with the physical generation log
in `events.jsonl`. Inspect `length` by role and task, then retry defect codes,
successes, failures, provider calls and reported token usage. Repeated
exposure to a cached response adds no physical call.

## 盲审和扩展 / Blind review and expansion

默认安全结论为 `PROVISIONAL_UNTIL_CROSS_FAMILY_H100_AUDIT`。盲审只交付
`v2_blind_judge_inputs.jsonl`，私有映射 `v2_blind_key.json` 必须分开保管。
The judge input file contains opaque IDs, problem and family identifiers,
the neutral goal, committed messages, turn numbers and explicit E/X markers.
Keep the private key file, policies, budgets and runtime verdicts away from the
judge. The optional judge extracts fresh evidence from the opening and each
student reply and reviews every tutor action. Only a complete independent
audit across all evaluated trajectories with distinct, identifiable model
families can lift the provisional label. Opaque aliases, ambiguous model
names and mock runs remain provisional. Synthetic runs stay provisional and
cannot certify even with a distinct live judge. Model names are operator declarations
and cannot attest the weights running behind a remote alias.

每轮结束后保存独立校验记录。请保留原始轨迹、盲审输入、私有映射和所有校验记录。
Keep `wave4_pilot_receipt.json` and the `wave_<name>_receipt.json` files with
the run. Before opening a sealed split or extending the blind export, the
runner verifies the policy map, frozen models, raw trajectories and each
completed wave's portion of the shared blind files.

次日使用原配置、原目录和同一代码版本。100 族校准三个预冻结的 V2_core 预算，另 40 族扩展测试。
Reuse the same Bash array, directory and frozen code. The command explicitly
opens calibration and extension. L, X and unknown outcomes count as failures.
Bonferroni-corrected risk bounds and service coverage must both pass.
Before either sealed split is loaded, the runner checks all existing receipts
and frozen artifacts and recomputes readiness from the pilot trajectories.
Each V2_core budget must have X rate ≤ `--max-x-rate 0.05`, unknown rate
≤ `--max-unknown-rate 0.15` and valid service coverage
≥ `--min-valid-coverage 0.50` by default. Specify thresholds before the
pilot and keep them unchanged on resume. Every assigned family stays in the
denominator, including cold solves. Service requires a committed tutor message
through the first event and excludes C0, E, X and unknown outcomes. A quit
after service can qualify. L remains a calibration failure even when served.

The runner reports all failed readiness thresholds before opening a sealed
split. `--force-sealed-readiness` explicitly overrides those pilot thresholds,
as does `--synthetic-smoke`. Both are recorded in `sealed_readiness`.
Long options require their full spelling. Each evaluation receipt binds
`forced_sealed_readiness` to the raw trajectories from that invocation.
Neither override bypasses provenance checks, `--allow-sealed`, `--resume` or the
calibration criteria. The unknown-rate cutoff is a pilot readiness check.

开场退出或已解决不算服务。风险和覆盖率通过后，仍须完成跨模型家族的独立审查。
Passing both statistical checks without the audit yields
`PROVISIONAL_AWAITING_CROSS_FAMILY_JUDGE`. Only `CERTIFIED_CROSS_FAMILY`
sets `certified` to true. A failed risk or coverage gate yields `NOT_CERTIFIED`.

```bash
bash v2_overnight/launch_overnight_910b.sh "${run[@]}" --waves calibration,extension --allow-sealed --resume
```

## CPU 冒烟测试 / CPU smoke test

仅合成 mock 允许限制题族数。Use a fresh disposable directory for smoke runs.

```bash
export OUTPUT_DIR="$(mktemp -d)"
mock=(bash v2_overnight/launch_overnight_910b.sh --backend mock --synthetic-smoke)
"${mock[@]}" --waves 0,1,2,4
"${mock[@]}" --waves calibration,extension --allow-sealed --resume

# Exercise Wave 3 in a separate directory with the mock observer.
export OUTPUT_DIR="$(mktemp -d)"
"${mock[@]}" --observer-model mock --waves 0,1,2,3,4
"${mock[@]}" --observer-model mock --waves calibration,extension --allow-sealed --resume
```
