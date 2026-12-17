# Option 1 · Consensus debate R1
**Antigravity ↔ gpt-6.3-astra | Decision proposed for sign-off**

[假设/待验证] **Keep one question. Which step can the tutor safely ask this learner to do unaided now?** Test a frozen controller on top of trained tutors. Demand a change in the right decision when the evidence supporting that step changes, stability when irrelevant evidence changes, and better learner transfer. Reject a blanket “changed problem ⇒ transfer deficit” rule. [未运行] This is a response to the supplied critique. Sign-off remains open. No training, runtime changes, submissions or paid calls.

## Part I — What separates the 102 T cases from the 506 P cases?

[实测统计] CLUSTER root `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/`. Rejoined `data/LongTutor/XES3G5M/{human_an_updated,sequences_long,questions}.jsonl` (SHA-256 prefixes `03f72952c60a / b23c98b69dd0 / 153e372ae27f`) to `outputs/lt/Qwen2.5-7B-Instruct/{B0,strong}/generations.sqlite`, `results` by UID + current-question hash. Both stored targets agree on memory and diagnosis for 1,000/1,000. All database reads used `sqlite3.connect("file:"+path+"?mode=ro", uri=True)`. Each history contains 199 timestamped outcomes before a current miss. There is no record of who supplied a method. The remaining labels are 212 recall (R) and 180 conceptual (C).

[实测统计] Match the run in `src/h100_benchmarks/tasks.py::longtutor` and `src/longtutor_scripts/compute_history_stats.py:8–25,126–199`. Split concept paths on `----`, drop root, require any common segment. Let n count related events, a be their accuracy rounded to two decimals, + the last related correct event in file order, d the floored elapsed days since +, lag the record distance. All 608 have a +. The table counts rows unless marked median.

| Evidence and observable | T /102 | P /506 |
|---|---:|---:|
|[实测统计] Distinct target IDs |69|253|
|[实测统计] Target with no image marker / stem marker / options only |**45 / 55 / 2**|**328 / 176 / 2**|
|[实测统计] Target and + both unmarked / entire history and target unmarked |31 / 0|296 / 0|
|[实测统计] d=0 / same calendar date / exact timestamp tie |96 / 95 / 46|487 / 474 / 274|
|[实测统计] Earlier clock time on same date / lag 1 / lag ≤3 |49 / 72 / 94|200 / 314 / 434|
|[实测统计] Median n, a / a≤.50, (.50,.80], >.80 |21, .85 / 1, 39, 62|24, .86 / 8, 192, 306|
|[实测统计] a>.50 and d<4 / last 20 median accuracy / last 20 ≥.80 |98 / .85 / 67|493 / .85 / 357|
|[实测统计] Median item error / error ≥.50 / harder than + |.36 / 16 / 73|.37 / 154 / 373|
|[实测统计] Single choice / fill-in / type differs from + |44 / 58 / 31|132 / 374 / 59|
|[实测统计] Shares full path / leaf with + / full path with any earlier success |49 / 50 / 63|215 / 234 / 364|
|[实测统计] Stem similarity <.20 to + / even to best related success / median best |87 / 71 / .122|394 / 261 / .182|

[实测统计] Marker means `question_[0-9]+-image_[0-9]+` in target stem or options. The two options-only T cases are learner [redacted] Q449 and learner [redacted] Q5812. Thus **57/102 have a marker**. A stem-only check gives 47 apparently textual cases. No pixels were inferred. Unmarked text can still be incomplete. Reaching 51 true T requires at least six marked cases even with perfect recall on the 45. Item error pools 3,437 sequences including targets. [假设/待验证] Treat this as transductive. Replace it with a pre-cutoff training statistic or omit it.

[实测统计] Similarity is character-bigram set Jaccard on stems after stripping markers, keeping ASCII letters and digits and U+4E00–9FFF, lowercasing and collapsing digit runs to 0. Empty union scores zero. Best means maximum over related successes. Lower best similarity ranks T above P with AUC .625. This proxy loses mathematical operators. Within 29 shared target IDs (54 T, 101 P), it is lower on T in 72 of 152 dependent T–P pairs, tied in 42 and higher in 38. **d=0 occurs more often in P** (96.25% vs 94.12%). [样本错例核查] learner [redacted] crosses dates in 42,837 seconds. [假设/待验证] None of these counts establishes a boundary shift in 96 cases.

[实测统计] A direct wording check compares the sets of literal stem cues present in the target vs + (`不经过 必须 至少 至多 最多 最少 最大 最小 不同 往返 多于 少于 不能 恰好 除外 只 一共 剩下 还剩 大于 小于 不超过 可能 所有`). Sets change in **25 T vs 159 P**, including 24 vs 152 with d=0. Restricting both stems and options to unmarked pairs gives 9/31 vs 104/296. Type changes there give 8/31 vs 20/296. [假设/待验证] Cue presence misses implicit changes and can respond to irrelevant wording. A semantic boundary judgment needs independent annotation.

### Matched counterexamples

[实测统计] **18 distinct (target, +) pairs carry both labels**, covering 23 T and 32 P. Fifteen remain mixed when also matching lag and d. Two still mix after matching rounded a (5179/13958 and 5129/937). The complete 608 question/outcome sequences are distinct. These collisions refute sufficiency of a local comparison. They cannot prove inaccessible metadata or a ceiling on full-history prediction.

|Evidence · T UID vs P UID|Public evidence and challenge|

### What the labels and cheap competitors actually test

[实测统计] `src/longtutor_scripts/gpt_memory_diagnose.py:12–32,190–199,315–324,360–378,446–447` and `eval_ai_tutor.py:105–112` supply a priority guide. High accuracy >.80 and d>4 favors R, <.50 or a new concept favors C. Above .50 with d<4, novel application/wording favors T before complex multi-step P. These overlap and leave boundary values open. Three T have d=4, learner [redacted] has a=.50. The drafting, optional refinement and mapping checks do not implement a deterministic gold oracle. The stored `_draft` diagnosis agrees with 936/1,000 finals, including 88 T and 497 P. **Audit only**. Exclude drafts, annotations, strategies, reference answers, identifiers as features and later observations. No model was fit.

[文献核验] [LongTutor, ACL 2026 Main, §3.3, Apps. D–H, Tables 5–6 and 17–18](https://aclanthology.org/2026.acl-long.1371.pdf) distinguishes execution with understood concepts from failure to apply isolated knowledge in a new setting. Two expert labels plus adjudication define the 1,000 gold cases (overall κ=.90). Separate synthetic training examples do not establish gold provenance. The paper specifies **100** recent records. [假设/待验证] Annotation convention and unobserved reasoning remain rivals. Have two blinded readers predict P/T/underdetermined from public histories, then measure agreement and disagreements against sealed gold. No claim of 50% **useful** T recall yet.

[实测统计] Strong gets 496/1,000, four-class macro-F1 (F4) .3541. For gold T it emits 74 P, 10 C, 2 R, 16 unreadable, **0 T**. No literal T recovered from those 16. For P the counts are 388 P, 20 C, 3 R, 90 unreadable, 5 T. The rule assigns R if a>.80 and d>4, C if a<.50 (zero when absent), P otherwise. Its zero T is by construction. Recomputing on just the latest 100 changes 90 decisions and gives 716/.5393. Literal full-path matching over 199 gives 509/.3620. These are rule sensitivities, not generated runs.

|[实测统计] Post hoc diagnostic on all 1,000, changing only rule-P to T |Flagged|True T|Lost P|Correct / F4|
|---|---:|---:|---:|---:|
|[实测统计] Unchanged rule|0|0|0|740 / .5704|
|[实测统计] d=0|618|96|486|350 / .4528|
|[实测统计] Cue-set change|243|25|158|607 / .5768|
|[实测统计] Type change|142|31|58|713 / **.6333**|
|[实测统计] Best similarity <.20|466|71|261|550 / .5858|

[实测统计] The original 764 P calls include 505 P, 102 T, 83 C and 74 R. For this restricted edit, net correct = recovered T − displaced true P. At 51 T hits, **≤50 P losses** are allowed to beat 740. [假设/待验证] Compare against both the accuracy rule and type-switch F4 foil. A higher T recall or F4 alone can hide major damage. All reported thresholds are exposed audit controls. Freeze decisions elsewhere.

## Part II — Where the counter-proposal fails

1. [假设/待验证] **Discretization moves the error into extraction.** A prompted “core method” can be fabricated from an item, an unseen diagram or a successful bit. Learners can own one substep and quote another, produce an independent error or correct an earlier mistake. “Outcome only” describes observability, “scaffolded” describes exposure. A single status cannot encode both. A changed number may preserve the operation. Unchanged wording may reverse a constraint. Require cited spans, uncertain relations, revision and an older competing precedent. On LT the effect of tutor ownership is unidentifiable. On MTB there is no live reply to a probe.
2. [实测统计] **Avoiding regression misses most of the opportunity.** In the [read-only baseline dossier §§4–5](OPTION1_LONG_HORIZON_ERROR_ANALYSIS_AND_BLUEPRINTS.md), Qwen student, ≥9/16 masked transfer hits, cold→TutorRL-7B (TR) 00/01/10/11 = **167/40/29/258**. Of 2,997 misses, 2,332 (77.8%) fall in 00. Restoring just the 29 to cold with hindsight adds 213/7,904 = 2.69 pp. This bounds that specific rescue. TR scores 4,907/7,904 (62.08%). On the ordered 252, TR 2,507/4,032 (62.18%) vs Eduardo-4b (E) 2,528 (62.70%) reverses under normalized Δ (.243977 vs .234972). E lacks 242 post-tests. E 00 contains 1,152/1,504 misses. TR has 1,369 malformed transfer draws at the 800-token cap and 89/196 failing problems with ≥8 malformed. [假设/待验证] Length, learner capacity and sample noise compete with a teaching explanation. Keep malformed attempts in the denominator. Use cold status only for prespecified analysis. Selecting on post-treatment 00 biases the comparison.
3. [样本错例核查] **A request for independence can be empty.** In 207 TR endorses 72. E corrects it to 36 in the last message, with no learner revision before teacher masking. TR 236 supplies 45, repeated on all 16 variants. TR 75 has 14 malformed transfers. E 196 fixes the batch size on the source and a post-test draw carries 3k into a variable-size problem requiring kx. [假设/待验证] Showing the hidden variant to the tutor would leak the evaluation. Ask which quantity varies using the source alone. Repeated “try again” can starve 00 learners. Provide an enabling step before another attempt.
4. [样本错例核查] **Judge reward can prefer the defect.** MTB PH/49 revives returned balls, PH/65 mishandles a restart, PH/11 gets rewarded despite false validation. [实测统计] The local clamp removes a question mark from 107/327 TR hard pedagogy replies. In the [919-row gate](v3/h100_benchmarks/PHASE1_MTB_919_UTILITY_AND_OPS_REPORT.md), native repairs/losses were 9/4 vs LREC 15/0. [假设/待验证] Retain P2 speaker swaps, evidence checks and paired loss accounting. Retire any universal zero-harm premise.
5. [实测统计] **Harness gains can masquerade as science.** All five local LT content wrappers (r, u, PLCD, CLEAR-Mem, RegulaTutor) in `outputs/lt-comparators/Q*/…/receipts.sqlite` inherit B0 diagnosis, 178/715. [未运行] No superiority claim over their namesakes. A 24 H100-hour screen sacrifices full reproductions, backbone replication, independent seeds, rare-harm precision and small-effect power. A simulator can reward its own verbosity. “1.3×” and “one day” require measured throughput, branch cost and queue access.

### Collision test

|Existing mechanism, grounded in primary work|What v1 must show beyond it [假设/待验证]|
|---|---|
|[文献核验] [RegulaTutor §2](https://arxiv.org/pdf/2610.13399), 2026 preprint, evidence-linked state, uncertainty, teaching policy and PairRoute refinement|At fixed retrieved episodes and policy budget, identifying **which prerequisite** an event supports changes correct action. Reproduce the harness separately.|
|[文献核验] [CLEAR-Mem](https://doi.org/10.1109/ACCESS.2026.3752519), IEEE Access 2026, [author implementation](https://github.com/AugustRemilia/CLEAR-Mem) already governs admission, revision and action authorization. Full text unavailable here.|A global support flag or general claim permission must lose to selectively removing the contribution of a supplied step while retaining the learner’s other work.|
|[文献核验] [CoMMA §§3.2–3.5](https://aclanthology.org/2026.aacl-long.88.pdf), IJCNLP–AACL 2026 Main, provenance, conflict resolution and clarification at read time|Same evidence and conflict groups, different required substep. Explicitly test nonconflicting but insufficient support.|
|[文献核验] [ScaffoldLM Fig. 1](https://aclanthology.org/2026.acl-long.325.pdf), ACL 2026 Main, planning, step completion and adaptive help|Keep completion constant, swap who supplied the pivotal step, preserve credit for unaffected steps.|
|[文献核验] [Eduardo §§3.3–3.6](https://arxiv.org/pdf/2610.06446), 2026 preprint, masked transfer, correctness and no-handover incentives|Improve independent masked performance on top of a trained tutor at equal turns. Repeating the student-writing incentive is insufficient.|
|[文献核验] [DICE §4.2](https://arxiv.org/pdf/2610.04825), [NeurIPS 2026 Main poster](https://neurips.cc/virtual/2026/poster/151451), simulated progress relative to non-intervention|Change only the dependency of the required learner operation on supplied evidence. Test retention on a real held-out student run outside the selection simulator.|

[假设/待验证] **Strongest rejection case** — a faithful RegulaTutor state plus DICE move selection, given identical candidates, evidence, simulations, length and inference budget, does equally well. Then a dependency record adds no demonstrated value. The claim below is an incremental, testable prediction. The literature comparison cannot establish priority by itself.

## Part III — Verdicts on the five critiques

|#|Verdict|Reason|
|---|---|---|
|1|**Partially Accept** [假设/待验证]|Retire the four self-reported floats. Their calibration is untested. Reject the three-way status and latest-success shortcut. Scope and agency constrain the same step but are separately observable.|
|2|**Partially Accept** [实测统计] [假设/待验证]|The 00 concentration demands positive teaching and live RL twins. It does not prove prompt failure or justify training now. Use R1 first, test added lookahead separately.|
|3|**Accept** [实测统计]|Exclude wrapper diagnoses, install the rule and faithful rivals, and test full histories. Reject the inference that 96 short gaps identify changed conditions.|
|4|**Partially Accept** [假设/待验证]|Cap the whole screen at 24 including parity. It can falsify a large mechanism effect. It cannot certify three benchmark wins in one day.|
|5|**Accept** [文献核验] [假设/待验证]|Generic memory plus lookahead already faces direct rivals. A late paid sample can audit a judge. It cannot establish a full Task 3 result.|

## Part IV — Unified Consensus Architecture v1

### Claim, operation and falsifier

[假设/待验证] **Claim.** Withholding credit only where supporting evidence fails should preserve valid learner work, focus teaching on the earliest missing prerequisite and improve independent transfer. **Discriminator.** Move a hint from an irrelevant step to the required one, or invalidate only its applicability while holding success, counts, lag and task demands fixed. Change the response to that step, preserve a supported sibling step and stay stable under paraphrase. Equal performance after deleting step-to-evidence links defeats the mechanism.

[未运行] **One operation on every prefix.** Recompute which prerequisites still have support. The same record can support item familiarity without supporting independent execution.

1. [未运行] From the public task derive at most three necessary operations in prerequisite order, each with a checkable condition. For each, read the latest related success, best earlier applicable success (most matched required conditions, ties by recency) and latest counterexample, including intervening failed attempts. Record `(operation, required condition, event/span, actor, observed result, supplied prerequisite IDs, sequence position, superseded-by)`. A problem-implied method is tagged as a requirement. Only learner text can establish method use. Missing image, ambiguous alignment and unresolved timing stay unknown.
2. [未运行] Link each event to each required operation as `covers / changed / unknown`, with a cited condition. Track validity `supported / refuted / unresolved` independently of origin `learner / tutor / unseen`. For step j, take the set of valid covering demonstrations. Exclude from this set any that depend on tutor-supplied indispensable content, unresolved switches or superseded premises. A later self-contained explanation **on a fresh instance** can restore support. Permit “learner can do j unaided” only if a surviving learner demonstration exists without unresolved contradiction. This is a conservative permission to assert competence. Preserve all other steps. Optional math checks can change validity alone.
3. [未运行] Choose the earliest unmet prerequisite. First repair a refuted premise. Otherwise contrast an uncovered changed condition, elicit an unsupported step, or fade help and advance when supported. **On an unsuccessful elicitation**, give a bounded worked analogous substep and request completion of the next original step. No repeated empty probe. With missing information ask a targeted clarification. End within the native limit and never record uptake without a learner turn.
4. [未运行] **LT** allows only outcome precedents. Give a tentative T when a solved related operation now requires an uncovered change in its use (cite the old and new condition and the resulting operation change), P when the combination is already covered and execution is plausible. Retain the frozen R/C screen and default P on unresolved P/T ties, log uncertainty. Contrast changes in Task 3 without claiming demonstrated reasoning. Answer Task 1 from cited history independently. **Eduardo** sees source and prefix only, then observes real uptake. **MTB** emits one instruction-compliant turn. No hypothetical answer enters memory.

[未运行] **Selective lookahead.** Only branch if two plausible alignments prescribe different moves or the candidate would supply the needed step. Compare the chosen move and one less revealing alternative with one simulated learner response each. Prefer a valid new learner-produced operation after masking tutor text for the check, break ties toward less disclosure then original move. Simulation is a ranking feature only. Cap incremental branch cost at .30 of measured unbranched controller cost (at most 15% cost-weighted triggers if each adds 2×). Log actual cost vs bare tutor too. Test branch-off and same-budget generic simulation in the main study.

|Realization [假设/待验证]|Decision and risk|
|---|---|
|[假设/待验证] R1 frozen controller|**First choice for this budget.** Same Qwen2.5-7B-Instruct (Q) for LT, plug into TR for live and prefix pilots. Preserve the trained tutor’s skill. Test Q, TR and E with/without it on suitable tasks in the main study. Prompt interference and false withholding can erase the gain.|
|[假设/待验证] R2 LoRA with paired preferences|Defer. Synthetic preferences may encode the author’s wording or gold conventions. A trained model can compress bad attribution. GRPO additionally consumes interactive rollouts. No paired evidence of a win over E.|
|[假设/待验证] R1 then R2|Conditional longer-term choice if the correct decision is independently verified but realization fails on >10% of audited moves or routing overhead exceeds budget. Distill on disjoint training families with blinded, independently checked positive and counterexample pairs. Compare with equal-data generic DPO, R1 alone and R2 alone on a new lockbox. Never train on inspected items, evaluator variants, benchmark rationales or judge labels.|

### Phase 1 after approval · 0 CA, ≤24 aggregate H100-hours including parity

[未运行] Freeze splits, prompts, adapter versions, seeds, order randomization, cost caps and gates before outcomes. Use disjoint development families, block exact and near-duplicate source, learner and template overlap. Previously inspected benchmark panels are descriptive if reused. One GPU for 24 active hours or four for six ideal hours, excluding queue and human adjudication. Record loading, scoring and retries. Stop at the cap with an incomplete verdict if measured throughput fails.

|Allocation [未运行]|Locked comparison and acceptance condition|
|---|---|
|[未运行] ≤3 h parity, first|1 h LT replay rule on 1,000 and constrained JSON on 32 dev rows, 100 vs 199 separately. 1 h MTB replay 32 prefixes, both prompts, raw vs clamped × BF16 vs FP32. 1 h Eduardo replay eight cells and measure full serving cost. Require exact stored joins, rule and grade reproduction, zero hidden answer access, identical visible-input hashes between paired arms before intervention, explicit display policy and feasible remaining throughput. Log precision flips. Stop for any unexplained mismatch.|
|[未运行] 4 h decisive test|120 independent held-out families × three histories × two policies = 720 compact decisions, ≤20 s each including simulation. Sample independently from a fixed equal mixture of condition and actor changes, with a sham rewording of the original in each triplet. Use Q with matched RegulaTutor-style evidence and DICE-style search in both arms. Collapse step links to overall counts only in the rival, preserving all raw text, moves and budget. This isolates links within an adaptation. Full author-method replications remain deferred. No arm identifiers. Two blinded readers and a tie-breaker freeze admissible actions before scoring.|
|[未运行] 2 h LT screen|96 distinct target families × two Q outputs, ≤37.5 s/output including local grading. Compare v1 with JSON-fixed strong on identical local histories. Also score the deterministic rule and type foil. Preserve labels and report family sampling weights. Report T hits, lost P, F4, accuracy, T1 and blinded Task 3 proxy.|
|[未运行] 3 h MTB screen|64 regular + 64 hard families × two instructions × TR vs TR+v1 = 512 outputs including native grading at ≤21.09 s/output. Use upstream display and BF16.|
|[未运行] 11 h Eduardo screen|48 unselected distinct sources, fresh TR and TR+v1 trajectories, identical student and cold anchor, 16 same + 16 transfer per arm = 3,072 finals. Reuse cold only if exact protocol and source match. [假设/待验证] At 100 aggregate decode tokens/s the 800-token cap costs 6.83 h, leaving 4.17 h for trajectories, prefill, grading and any required cold draws.|
|[未运行] 1 h reserve|Measured overruns only. No opportunistic extra treatment or outcome-driven sample replacement.|

[假设/待验证] **Single powered contrast.** One family passes only if both original and edited actions are correct, the unaffected operation is preserved and the sham remains stable. Compare paired passes. With independent draws, v1-only probability w=.225 and rival-only l=.075, discordances D follow Bin(n,w+l), wins W given D follow Bin(D,w/(w+l)). Sum over D,W rejecting when twice the smaller inclusive Bin(D,.5) tail ≤.05. [实测统计] Exact two-sided McNemar enumeration gives power .7975 at 111, **minimum n=112** for .8018, .8334 at 120. For w=.20, l=.10, power is .4544 at 120 and reaches .8014 at 249. At D=36, W=25 gives p=.0288, W=24 gives .0652. [假设/待验证] The minimum depends on these assumed rates, valid independent families and one endpoint. Subgroups and the joint gate have no such guarantee.

[实测统计] From paired transfer entries in `outputs/eduardo/Qwen2.5-7B-Instruct/{f063…,d34…}/cell-rates.json`, SD(E−TR)=.24188 over 252. [假设/待验证] Using this proxy SD, two-sided .05, 80% power, normal approximation 2.802 SD/√n gives **9.8 pp** at 48 or about **1,148 independent sources** for 2 pp. Within-backbone variance could differ. Even zero harms in 48 leaves a one-sided 95% upper bound 6.05%. Sixty-four MTB families at .20 discordance resolve roughly 15.7 pp. Repeated draws and alternate instructions do not multiply independent units.

[未运行] **Precommit the decision, with stop taking precedence.**

- [未运行] **Keep for replication only** if paired improvement ≥10 pp with exact p≤.05, both intervention types positive, sham stability ≥90%, and ≥80% active coverage per benchmark and MTB instruction. Active means a linked or explicitly missing observation led to a concrete delivered move, on ≥80% of eligible live turns. Count fallback, format-only and empty replies as inactive. Aim for 100%. Additionally require LT F4 above the rule, type foil and fixed strong, accuracy no lower than the rule and positive Task 3 proxy difference, Eduardo raw transfer ≥+2 pp, positive Δ difference and positive raw difference on cold failures, and MTB mean win gain ≥3 pp with neither hard cell negative.
- [未运行] **Stop this mechanism** for nonpositive paired effect, sham stability <80%, or ≥5 pp excess blinded false confirmations or handovers on any panel. Halt and invalidate a leaking or non-parity comparison. **Pivot** on other misses. If the 95% paired upper bound still admits +10 pp, report statistical uncertainty. If mechanism passes but stalled learners do not benefit, test the enabling substep against generic hinting before training. No scale-up on inconclusive evidence.

### Main table after separate approval

[未运行] One frozen policy, all assigned examples. For every backbone include its untreated twin, matched prompt-only revision r, the link deletion, no-lookahead and equal-cost generic search. Give the strongest faithful RegulaTutor + DICE combination the same evidence and token opportunity. Label adaptations, checkpoint differences and unavailable arms. Report incremental losses, active coverage, turns and measured GPU-hours. All targets below are prospective.

|Panel [未运行]|Required comparisons|Native endpoints and practical target [假设/待验证]|
|---|---|---|
|LT 1,000, paper 100 and local 199 separate. 715 paired content appendix|Q B0, strong, JSON-fixed strong, rule + JSON, type foil, retrieval, RegulaTutor/PairRoute, CLEAR-Mem, CoMMA and PLCD where reproducible. Separate shared-diagnosis from end-to-end.|[LongTutor Apps. G–H](https://aclanthology.org/2026.acl-long.1371.pdf) [文献核验] T1 semantic accuracy IE/MR/HC and mean, T2 macro-F1 and accuracy, T3 history, strategy, coherence, appropriateness and mean (1–5), supplementary jieba ROUGE-L. Target +.04 F4 over best including foil, beat best accuracy, no T1 loss, +.20 T3. List T recall/precision and P losses. Mark all proxy scores separately.|
|EduardoRL 494, 493 unique sources [实测统计]|Cold, Q, TR, E, each with own paired trajectory arms where applicable. Complete all 242 missing E posts under matching protocol or rerun the cohort. Separate local Q student from original Llama protocol.|[Eduardo §§3.3–3.6](https://arxiv.org/pdf/2610.06446) [文献核验] With post p and cold c over 16 draws, average (p−c)/(1−c) for gains and p−c otherwise. Target ≥+.02 normalized Δtransfer and ≥+2 pp raw masked transfer over best on each, ≥+1 pp raw in cold-failures, ≤1 pp same loss or extra regressions. Report Δsame, 00–11, cap hits, factuality and leakage.|
|MTB 1,150 regular + 327 hard × S/P [实测统计]|Q, Q-Math, TR, E, matched r on each, ScaffoldLM, reference teacher. [实测统计] [Local design §A](GPT63_ASTRA_POST_AUDIT_LITERATURE.md) defines r as prompt-only. Existing Q logs do not supply a full paired TR+r.|[MathTutorBench Table 4](https://aclanthology.org/2025.emnlp-main.11.pdf) [文献核验] Native strict win vs teacher for scaffolding and pedagogy, regular and hard separately. Target ≥+3 pp on each hard cell and four-cell mean, positive on both regular cells. Show matched clamp, FP32, LREC and blinded false approvals separately.|

[未运行] Three paired rollout seeds for stochastic finalists. Cluster by learner/item family, source, or linked stem/dialogue respectively. Resample intact clusters 10,000 times with seeds inside. Freeze primary contrasts, correct by Holm at .05, require positive adjusted lower bounds for each asserted win. Avoid a pooled “beats all” if any comparator, native score, independent replication or precision is missing. Disclose prior audit exposure. Require an independent sealed family evaluation for generalization.

### Judge and budget

[文献核验] [LongTutor Appendix H](https://aclanthology.org/2026.acl-long.1371.pdf) uses Gemini-3-Flash at temperature 0 individually over the entire dataset. [Google’s standard price](https://ai.google.dev/gemini-api/docs/models/gemini-3-flash-preview#pricing) for `gemini-3-flash-preview` is USD 0.50/M input and 3/M output including thinking. [Availability](https://ai.google.dev/gemini-api/docs/deprecations) and the paper’s exact served snapshot must be rechecked.

[未运行] **0 CA development.** Freeze a separate local open judge, blind arm identity, score individually and compare to two educators on the same cases. Report paired differences, disagreements and rank reversals. [假设/待验证] For two arms × 100 paired cases, 1,200 input + 400 billed output tokens per call gives 200×(1,200×.50+400×3)/10⁶ = **USD 0.36**, or USD 2.74 at 25,000 input. At 1,000 pairs these become USD 3.60 or 27.40, before retries, provider markup or other judges. No verified USD/ca conversion, balance check or assumed permission.

[未运行] Only with explicit later approval for data transfer, model and hard spend cap, preregister a random 100-pair subset and one frozen rival before unblinding. Log model version, rubric, tokens, retries and paired intervals. A camera-ready slice is a **judge audit only**. Without a protocol-matched full run before a claim, leave official T3 unreported. A local substitute or a future camera-ready result cannot substantiate a submission-time official win.

## Part V — Round 2 decisions still open

- [假设/待验证] **Label identifiability.** Will blinded experts distinguish T/P on matched histories using only public evidence, particularly marked items? If agreement collapses, keep all rows and narrow causal wording to predicting the rubric.
- [假设/待验证] **Mechanism versus search.** Require the link-deletion result before crediting the architecture, and equal-cost branch-off evidence before retaining simulation. A tie with the integrated rival defeats the novelty argument.
- [未运行] **Resources and sign-off.** Resolve independent development families, faithful comparator availability and the final judge protocol. Recommend R1 only for a bounded test. No runtime implementation, GPU work, training or paid evaluation before sign-off.
