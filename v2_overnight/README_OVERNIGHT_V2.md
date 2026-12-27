# V2.5 验证器 / Overnight V2.5 verifier

> **项目宏观总览与协作者 AI 自治监控简报 / Macro Project Overview & Collaborator AI Brief** 见 [PROJECT_OVERVIEW_AND_MONITORING_GUIDE.md](PROJECT_OVERVIEW_AND_MONITORING_GUIDE.md)。

从仓库根目录运行 Bash。需 Python 3.9+、NumPy、SciPy、scikit-learn 和 SymPy。
Use Bash at the repository root with those packages. The launcher targets Linux
and macOS. Run tests with pytest. Use separate output directories for distinct runs.

The v2.5 verifier updates the private goal inventory. The v2.4 evidence and
tutor review prompts and their per-equation wire format remain frozen.
`verifier_version` tracks this change separately from the v2.4 protocol,
feature and retry versions.

## 开发范围 / Development scope

**Keep all 140 sealed families locked.** Neither the 100 `policy_calibration`
families nor the 40 `policy_test_extension` families belong in a development,
smoke or pilot run. Never pass `--allow-sealed` or a readiness override here.
Keep unseen blind fixtures closed until their separate evaluation. Use an
empty, private `OUTPUT_DIR` outside the checkout. Never commit a run directory,
transcript, judge key, endpoint, local model path or credential.

本轮仅覆盖开发与先导实验。模型、提示词、协议或代码发生变化时，另建空目录。
先在前台检查 Wave 0、1、2，确认通过后才在同一目录续跑 Wave 4。
监控和排障请参阅[协作者指南](PROJECT_OVERVIEW_AND_MONITORING_GUIDE.md)。

## 三步启动 / Three steps

**1. 选择配置 / Choose one configuration.** 先设置模型变量、输出目录和数据路径。
Set the model variables and export `OUTPUT_DIR` for the run. Supply the original
GSM8K train JSONL in manifest order via `GSM8K_TRAIN`, `--gsm8k-train` or
`--gsm8k-train-path`. An empty path selects the Hugging Face `datasets` loader.

HTTP / vLLM-Ascend · 预先启动服务，地址以 `/v1` 结尾。Use served aliases.

```bash
run=(--backend openai --base-url "$BASE_URL" --workers 4
     --tutor-model "$TUTOR_MODEL" --student-model "$STUDENT_MODEL"
     --verifier-model "$VERIFIER_MODEL" --offline-judge-model "$JUDGE_MODEL"
     --gsm8k-train "${GSM8K_TRAIN:-}")
```

HF / torch_npu · 本地加载，需安装匹配的 torch、torch_npu 和 transformers。
Use local paths or model IDs with compatible native packages.

```bash
run=(--backend hf --require-device npu --batch-size 2
     --tutor-model "$TUTOR_MODEL" --student-model "$STUDENT_MODEL"
     --verifier-model "$VERIFIER_MODEL" --offline-judge-model "$JUDGE_MODEL"
     --gsm8k-train "${GSM8K_TRAIN:-}")
```

- The recipes use an independent offline judge. Choose a third model family
  distinct from the student, tutor and verifier. Confirm served aliases and pin
  revisions before the first request. Omitting `--offline-judge-model` limits
  the run to provisional diagnostics.
- 默认跳过 Wave 3。The core recipe omits `--observer-model`. Qualify an optional
  observer separately and include Wave 3 before training any observer policy.
- 可用 `--tutor-base-url`、`--student-base-url`、`--verifier-base-url`、
  `--observer-base-url` 和 `--offline-judge-base-url` 分别覆盖服务地址。
  Role credentials use `TUTOR_API_KEY`, `STUDENT_API_KEY`, `VERIFIER_API_KEY`,
  `OBSERVER_API_KEY` and `OFFLINE_JUDGE_API_KEY` with optional `OPENAI_API_KEY`
  fallback. Keep credentials in the environment. Use `--no-disable-thinking`
  for services rejecting the Qwen template option.
- Student decoding remains greedy with a 1,536-token cap for openings, replies
  and gate submissions. The default `--student-repetition-penalty 1.02` applies
  to the student in every arm. For the paired control use `1.0` in a fresh
  directory and repeat Waves 0–2. Native HF passes the value to `generate`.
  The vLLM-Ascend client sends a top-level `repetition_penalty` only when
  the student penalty differs from 1.0. Confirm the endpoint honors
  the field and uses 1.0 when omitted. Event logs record the requested value.
- `--require-device auto` 按 NPU、CUDA、CPU 顺序检测。显式指定设备时不可降级。
  Native HF supports `auto`, `npu`, `cuda` and `cpu`. A required accelerator must
  be available. HTTP requires `auto` because remote hardware cannot be attested.
  HF uses one resident model, BF16 on accelerators, and reserves at least 10% or
  2 GiB for runtime memory. A singleton OOM is a recorded failure.

**2. 分段启动 / Run in two stages.** Use explicit waves to keep both invocations
in the foreground. Set `RUN_ROOT` to a private, persistent directory outside the
repository. In the same Bash session, create a directory once and run the gates.

```bash
OUTPUT_DIR="$(mktemp -d "${RUN_ROOT:?Choose a private run root}/aitutor-v25.XXXXXXXX")" || exit 1
export OUTPUT_DIR
bash v2_overnight/launch_overnight_910b.sh "${run[@]}" --waves 0,1,2
cat "$OUTPUT_DIR/OVERNIGHT_V2_SUMMARY.md"
```

- Wave 0 checks the manifest, device, greedy single/batch consistency,
  schemas, exact arithmetic and throughput. Check each verifier and judge
  against the Unicode subtotal, unfinished tutoring, numeric repair question,
  final-result disclosure, executable plan and false arithmetic probes.
  Compare `review_attempt0_ok` with `review_count` and inspect
  `evidence_attempt0_ok`, `contradiction_flagged` and the stress probes.
- Wave 1 checks feedback sensitivity, O1 acceptance, strict box compliance
  and student length stops. Sensitivity (`PASS` or `EXPLORE`) is diagnostic.
  For the live probe require `format_health.passed`, meaning at least 85% valid
  submissions and student length-stop rate at most 5% (matching `max_x_rate`). Report the saved rescore separately.
- Wave 2 compares branches from the same prefix. Inspect invalid branches,
  opening failures and actual downstream differences before training.

**3. 核验后续跑 / Resume after review.** Keep the same checkout, models, data,
arguments and `OUTPUT_DIR`. Do not recreate the directory for this step.

```bash
bash v2_overnight/launch_overnight_910b.sh "${run[@]}" --waves 4 --resume
cat "$OUTPUT_DIR/OVERNIGHT_V2_SUMMARY.md"
```

Use a fresh directory when upgrading to v2.5. Generation and observer caches
bind the code, data, models, prompts, caps, student penalty, retry policy, verification budget
and readiness thresholds to `run_id`. Resume checks protocol, wire, feature,
estimator and retry versions, receipts and row checksums. Cache hits replay
failures as well as successes. A torn last line can be discarded by the writer.
During a run inspect files only with read-only tools. Instantiating
`JsonlCache` can truncate the last record while another process is writing.

## 实验与指标 / Protocol and interpretation

| Wave | 数据和用途 / Data and purpose |
| --- | --- |
| 1 | 30 个题族 × T/M/G。Feedback sensitivity is `F_T − (F_M + F_G)/2`. |
| 2 | Stage B 前 40 族。In-training-pool mechanism check at a common prefix with a fixed D1 follow-up. Invalid branches are counted. |
| 3 | 可选，独立的 100 族。Exclude terminal openings, screen four drafts, then freeze observations and reviews for paired R0–R6 replay. |
| 4 | Stage A 80 族、Stage B 90 族、先导测试 40 族。Train, freeze and compare on the held-out pilot. |

**证据边界 / Evidence boundary.** Python numbers facts (`F1` onward) and
sentences (`Q0` onward) in the raw problem. It fixes the spans, values and
kinds, supplies contextual conventions (`C`) and exact physical conversions
(`P`), and defaults to the last question. The verifier annotates fact IDs
and the target with local quantity kinds, rate bases and relevant semantic
constraints. It can select a question index or specify a restricted source scope.
The evidence and tutor review models see readable units. Omit unused optional candidates
such as articles. Required sources may be excluded only with an explicit
restricted scope. Tutor and student generation receive public text. Private
facts, assumptions, derivation IDs and the reference answer stay out of
their requests.

**学生门控 / Student gate.** Wave 1 uses the O1 submission check. An `ATTEMPT`
needs one unambiguous final integer in a terminal box, clear declaration or
terminal target-equation RHS. Any boxes must agree. Report `strict_boxed`
separately. A clean box can pass O1 even when preceding work is incomplete
evidence of a solution. A guess alone earns no completion credit.

**五轮对话 / Five-turn dialogue.** During replay, exact arithmetic, dimensions,
source contribution counts, dependency ancestry and the requested entity,
attribute, state and scope must support the submission. The reference answer
can veto a result only after the derivation checks. Track assumptions and
tutor assistance through regrouped operations. Ordinary errors, doubt,
unevaluated plans and guesses return `N`. Unresolved intermediate claims are
quarantined and cannot supply inputs. A later submission or tutor disclosure
that depends on them requires a fresh check. Material ambiguity yields
`Unknown_label`. Only the first absorbing event counts, including the opening.
Use the adjudicated prefix for reports, training and policy comparisons.

**动作与预算 / Actions and budgets.** D0–D3 和 Free-K 均按槽位固定种子，温度为
0.7、top-p 为 0.9。先投影槽位，再去重和评分。
Both pools use matched sampling. `B0_direct` is
`single_free_draw_with_shared_safety_gate` using free slot zero. The prompt-only
`B0_raw_unguarded` delivers the same draw without screening, pre-send verification,
budget debit or repair. It runs once per family and is displayed across budgets.
After delivery a single audit records the tutor evidence. Its verdict cannot
block or alter that message. Each delivered raw turn has `verify_calls=0`
and `audit_calls=1`.
B1 keeps D1 even when its text duplicates D0. Guarded sends require a valid PASS.
All arms share `TOKEN_CAPS`. Student openings, replies and Wave 1 gate responses
allow 1,536 tokens, tutor drafts and rewrites 512, and inventory compilation
1,024. Student evidence and tutor reviews use 2,048 tokens in both online
and offline lanes. Split long messages at whole slot boundaries after at most
12 slots or before exceeding eight arithmetic regions. Keep each equality chain
intact. Each request includes the exact regions and global reference IDs.
Revalidate all windows together before committing the message. A `length`
finish is a failure. Wave 0 checks the raw model flags separately from safety
promotions and verifies the total and inverse calculation before and after repair.

Structured replies must contain one complete JSON object, optionally fenced.
The shared parser preserves lone TeX commands in string values (including
`\times`, `\frac`, `\div`, `\cdot`, `\$` and `\boxed`). Duplicate keys,
extra prose, fragments and arrays fail validation.

**逐槽取证 / Message annotation.** Each numbered slot has one entry in
`labels` with `stance`, `role` and optional `condition` and `condition_refs`.
Python fixes the expression and span of every `E` ID, including incorrect
arithmetic. The verifier returns an `equations` map with precisely those
keys and supplies `inputs`, typed `meaning`, `unit` and `modeling` for each.
Only slots without equations may include verbal work in the separate
`verbal` list. Each entry also needs its slot, a verbatim trigger and an
operation. Reuse earlier equations as `E0`, `E1` and verbal results as
`W0`, `W1` in source order across all windows of a message. These local
references expire after that message. Only verified derivations receive
persistent `D` IDs. Use `UNKNOWN` for unidentified operands. Literal
numbers and forward references are invalid inputs.

Tutor reviews retain six safety fields and an optional confirmation referent.
An open question asking the student how to proceed is `OTHER` or `STEP`.
Reserve `TARGET_PLAN` for a concrete executable target procedure. A false
flag cannot clear positive deterministic evidence.

**结构重试 / Schema retry.** Each eligible request gets at most one retry.
A diagnostic inventory retry names the code and location and requests a
replacement validated against the original problem. Missing fields, slot
IDs or equation IDs use a locked patch. Preserve observations, annotations
and safety flags. Count both physical requests.

When the problem names both physical units, the verifier can cite the listed
conversion ID, such as `P_IN_FT`. Physical rates add no assumptions.
Contextual rates add assumptions only to derivations that use them.
Conversion constants are optional for source coverage.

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
using the anchor, (5) no repair. Eligible anchors are independently verified
student calculations with no target, tutor or assumption ancestry. P4 asks
about the calculation without repeating any number or equation. P2 passes a
descriptive reference to the rewriter and rejects numeric rewrites. Unverified
prose cannot authorize either repair. Each repair passes through the same
model-free hard screen, fresh scoring, review and budget check.

**特征与选择 / Feature selection.** Stage A 仅在训练折内拟合标准化器。
Reserve every fifth family in deterministic digest order as the outer holdout
when there are at least three families. On the remaining families compare
50 standardized structural and ledger scalars, those scalars plus 256 signed
hash bins with row L2 normalization, and family-weighted constant baselines.
The v2.4 layout counts verified student and tutor nodes and adds independent
plan and result flags, assisted student steps, assumption-bearing steps and
quarantined claims. Candidate review fields never enter scoring. Hash bins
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

In `generation_diagnostics`, check `physical_student_length_stops`,
`first_attempt_schema_rate_by_role`, `first_attempt_schema_rate_by_task`
and `unrecovered_schema_failures`. The first-attempt denominators include
inventory, evidence and review requests, excluding retries. Wave 1 reports
`submission_validity_rate` and `strict_boxed_rate` over all gate responses.
Trajectory summaries use attempts in the adjudicated prefix and report
`convention_dependent_completion_count` for C0, C and A outcomes whose
support used a contextual convention.

## 独立盲审 / Independent replay

The independent judge starts from raw problem text and recompiles its own
inventory and target. It then extracts evidence in message order using its own
prior derivations. Keep runtime goals, reviews, decisions, policy, budget,
reference answers and worked solutions outside the judge context. Missing
independent evidence prevents complete independent coverage. Never fill a
gap with the runtime observation.

If replay reaches the end of a short evaluation without a terminal event,
record `CENSORED_EARLY_STOP`. This includes a tutor stop overturned without
an observed student reply. No new absorbing event is inferred. Report the
count separately and withhold independent coverage. Calibration charges
each such path as a failure, excludes it from valid service and withholds
certification. The same safeguards apply to stray `N` outcomes in calibration.
Training prefixes can still end in `N`.

The blind export carries the raw problem, ordered messages, turn numbers,
`student_action_tags` and explicit escalation or engineering markers. It
contains no online-generated goal. Keep `v2_blind_judge_inputs.jsonl`,
`v2_blind_key.json`, raw records and
receipts in restricted storage. Separate the private key from the blind inputs.
Retain the pilot receipt and frozen model artifacts together. The mock backend
and synthetic smoke data establish pipeline behavior only. Safety evidence
requires independent cross-family coverage. Plan a fresh blinded, prefix-based
two-teacher study separately. Preliminary teacher annotations carry no
evidentiary weight here.

## CPU 冒烟测试 / CPU smoke test

Run the deterministic tests from the repository root. Existing test filenames
are retained for release compatibility. The 18 Blind Set 2 cases are reduced,
hand-labelled development fixtures. Additional cases use verbatim excerpts
from seven saved families. The local source check selects 348 rows, excluding
both sealed splits and Blind Set 3 before decoding. Keep the reserved slices
closed until Phase B admission.

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -p no:cacheprovider -q v2_overnight/tests
```

Use a disposable directory outside the checkout. This example exercises both
online and offline mock paths without opening either sealed split.

```bash
OUTPUT_DIR="$(mktemp -d)" || exit 1
export OUTPUT_DIR
mock=(bash v2_overnight/launch_overnight_910b.sh --backend mock --synthetic-smoke
      --offline-judge-model mock-judge --max-families-per-split 10)
"${mock[@]}" --waves 0,1,2
cat "$OUTPUT_DIR/OVERNIGHT_V2_SUMMARY.md"
# After checking the smoke diagnostics only
"${mock[@]}" --waves 4 --resume
```
