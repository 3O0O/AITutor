# Prerequisite-Dependency Evidence Revision for Long-Horizon Educational Dialogue
**Option 1 · Unified blueprint · Round 2 · Proposed for sign-off**

[假设/待验证] **Recommendation.** Use one state update rule across all three benchmarks. On live and next-reply tasks, plan from the history, audit a natural tutor draft and regenerate only a specific failed move with the **same tutor**. On LongTutor, use the state directly. Start with search off. The claim stands or falls on selective changes in learner credit and a gain in masked transfer.

[未运行] This resolves the supplied proposals into one design. No external assent, runtime work, human ratings, GPU pilot, paid call or superiority result is implied. Approval would cover only the bounded 0 CA study in §5. All paths below are relative to CLUSTER `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/` unless indicated. SQLite reads used `sqlite3.connect("file:"+path+"?mode=ro", uri=True)`.

## 1 · Round 2 verdicts and evidence

### 1.1 Adopt Option II with an independent plan before the draft

[实测统计] **The −7.03 pp finding is real. Its proposed causal interpretation fails.** In `wave18-runs/{314491cc…,612b23e9…,f6ba830f…}/` (v5b/v6/v6b, score jobs 114774/114824/114846), rejoined `tutorrl/TutorRL-7B.sqlite` table `rows` to `score/pilot128_scores.sqlite` table `scores` by key. The same 128 keys, b/r texts and teacher/b/r logits recur in all three runs. There are 32 rows per S/SH/P/PH and 99 distinct (difficulty,index) pairs. Treat as **one development panel**. Qwen2.5-7B-Instruct edited TutorRL drafts in the r arm, with 127 calls and 85 text changes.

|[实测统计] Strict wins over teacher|b → r|Win → loss|Loss → win|Change|
|---|---:|---:|---:|---:|
|[实测统计] Native|61 → 52|12|3|−7.03125 pp|
|[实测统计] LREC|45 → 44|5|4|−0.78125 pp|

[实测统计] Eight native reversals occurred in regular pedagogy alone, with zero repairs there. The separate gated `vceg` arm changed 0/1/1 texts across the three runs and never flipped a native win. One edit in 128 (0.781%) caps any positive win-rate change from that edit at 0.781 pp. A +3 pp gain requires at least 3% of outputs to flip favorably even with zero losses. [假设/待验证] A cross-model editor can damage tone, content or formatting. These scores identify neither human learning harm nor the effect of conditioning the original tutor before generation. Option I exposes every draft to state errors but avoids an audit miss and may be cheaper. Option II permits exact preservation and paired accounting, but an auditor can rationalize a bad draft. Freeze the plan **before seeing b**, isolate it from the first generation and compare interfaces once under matched constraints.

[实测统计] **Waiting for two failed attempts is too late.** In `outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/{TutorRL-7B,Eduardo-4b}/sealed.jsonl` joined to `outputs/eduardo/Qwen2.5-7B-Instruct/{cold,f063…,d34…}/cell-rates.json`, only **57/167** TutorRL (TR) 00 cases have a learner message after tutor move three, vs 140 after move two and 162 after move one. Eduardo-4b (E) has 74/79 after move three on its scored prefix. Here 00 means both cold and tutored transfer fail to reach 9 hits in 16 draws. TR 00 contains 2,332/2,997 transfer misses. Restoring only its 29 majority regressions to cold recovers 213/7,904 = 2.69 pp with hindsight. [假设/待验证] A final correction without uptake can disappear under teacher masking. Never expose 00, the variant, post-test outcomes or future turns to the policy.

**How often might a useful audit act?**

[样本错例核查] Single-reviewer exploratory coding, using public text and no reward scores for selection. Sort ascending by SHA-256 of UTF-8 `r2|` concatenated with decimal source index or exact MTB task key. Inspect first 24 TR trajectories (first two available tutor moves, some long excerpts shortened for review) and first 32 TR raw replies in the four dialogue tasks in `outputs/mtb/TutorRL-7B/direct/generations.sqlite`. Count a concrete false premise, false endorsement, supplied requested step or unusable next step. Ambiguous cases receive no flag. These are candidate repairs on historical drafts. S/P mean scaffolding/pedagogy and H means hard.

- [样本错例核查] **EduardoRL** first moves 4/24 (394, 54, 23, 103), second moves 10/23 (104, 72, 438, 23, 141, 103, 54, 18, 68, 13). Total **14/47 early moves, 11/24 trajectories**. In 72 the proposed x=0 eliminates all information about a. In 438 the tutor accepts an arrangement with 4 in box 4. In 23 it takes over the calculation the learner volunteered to do. In 141 the stated problem itself is suspect, so clarify. Flags include 5/10 eventual 00 and 6/14 others. They are poor predictors of final failure.
- [样本错例核查] **MTB** 11/32 raw replies. Endorsement or unjustified closure in P/997, P/36, S/630, S/678, S/478, S/174, S/166, S/427 and SH/91. Generic “correct it together” without an actionable operation in S/355 and S/599. S/678 affirms 4+2+1=9. SH/91 drops the three spoons already used. The draw contains only three hard rows. P/767 correctly advances and should survive unchanged.
- [假设/待验证] At illustrative 70% detection and 80% successful repair with no spurious edits, those candidate rates imply **16.7% of early TR turns and 19.3% of MTB replies** changed. Budget for 10–35% regeneration and stress-test 100%. No whole-trajectory or E intervention rate is established. No edit quota. Record attempts, accepted edits, missed defects and false interventions separately.

### 1.2 Accept all-history reporting, reject the proposed T/P ceiling

[实测统计] Joined all 1,000 keys from `data/LongTutor/XES3G5M/{human_an_updated,sequences_long,questions}.jsonl` to `outputs/lt/Qwen2.5-7B-Instruct/{B0,strong}/generations.sqlite`. Target stem and options checked for `question_[0-9]+-image_[0-9]+`. **611 unmarked = 1,000 − 372 stem − 17 options-only**, no double counts. Options-only targets are Q449, Q1364 and Q5812. Recall failure, conceptual gap, procedural error and transfer deficit (R/C/P/T) unmarked counts are **127/111/328/45** across 260 target IDs. No entire history plus target is unmarked at either 100 or 199. Never infer unseen pixels.

[实测统计] T has 55 stem and two options-only markers. A success within 24 hours occurs in 96/102 T and 487/506 P. Eighteen distinct (target,last related success) pairs carry both labels. Only **11** unmarked target IDs occur with both T and P, nine if the precedent must also be unmarked. [样本错例核查] 5179 and 13958 have the same 782+, 5112+, 783+ → 784− and rounded .86 accuracy but opposite labels. In 6647, older Q2293/2294 already combine operations missing from the nearest success. A 15-pair same-target test with distinct targets is infeasible.

[实测统计] Controls recomputed from public histories. Split concept paths on `----`, drop the root and match any remaining segment. Round related accuracy a to two decimals (zero if absent). R if a>.80 and floor days since last related success >4, else C if a<.50, else P. Foil changes rule-P to T on question-type switch vs that success. F4 averages F1 over the fixed four labels.

|[实测统计] History / targets|Rule correct / F4|Type foil correct / F4|
|---|---:|---:|
|[实测统计] 100 / 1,000|716 / .539349|688 / .599013|
|[实测统计] 199 / 1,000|740 / .570422|713 / .633266|
|[实测统计] 100 / 611|463 / .563389|449 / .632150|
|[实测统计] 199 / 611|475 / .588762|461 / .656439|

[实测统计] **Protocol hazard.** In 344 information extraction (IE), 26 multi-session reasoning (MR) and 70 hallucination check (HC) queries (381 unique rows), a bracketed numeric question ID appears only before the last 100 and is absent even from the target. [样本错例核查] learner [redacted] asks about Q418 at lag 184. [假设/待验证] These are exposure flags, not automatic impossibility counts. Keep denominators fixed, flag inaccessible references and avoid silently retrieving older records in the 100 arm.

[文献核验] [RegulaTutor, Table 1 and Apps. C–D](https://arxiv.org/pdf/2610.13399) reports **+.016 Teaching points** for H1 vs model-only averaged over four local Qwen3.5-4B checkpoints. Five API models average +.353 and all nine +.203. It uses a DeepSeek-v4.1-flash judge. [LongTutor, Apps. G–H and Fig. 6](https://aclanthology.org/2026.acl-long.1371.pdf) specifies 100 records and Gemini-3-Flash for teaching. [假设/待验证] The +.016 is neither a universal margin nor a comparable Gemini score.

### 1.3–1.4 Resolve search, completion and judging

[假设/待验证] **Accept branch-off, reject “1× latency” and the three-arm comparison.** Extraction, auditing and regeneration still cost time. Cross links present/deleted with search on/off under identical budgets (§5). [未运行] E completion gets a separate allocation, outside both stages. Accept full official judging **before submission** only after protocol and spend approval (§4). A later partial audit cannot validate an earlier official claim.

## 2 · One ACL Main story

[假设/待验证] **Claim.** Across long histories, a learner can retain one operation while losing the evidence needed to apply another independently. Revising credit at the prerequisite level should improve historical diagnosis and teaching, reduce false approval in next-turn scaffolding and improve independent transfer after live tutoring. This targets every dialogue, including students who need more help. The three settings measure different consequences. Only live post-tests probe downstream simulated learning.

[文献核验] [CLEAR-Mem](https://github.com/AugustRemilia/CLEAR-Mem) already regulates claim authorization, [CoMMA](https://aclanthology.org/2026.aacl-long.88/) resolves conflict at read time, [ScaffoldLM](https://aclanthology.org/2026.acl-long.325/) tracks step completion, [RegulaTutor](https://arxiv.org/pdf/2610.13399) links state to action, [DICE §4.2](https://arxiv.org/pdf/2610.04825) simulates intervention value against no intervention, and [Eduardo](https://arxiv.org/pdf/2610.06446) trains for masked transfer with quality gates.

[假设/待验证] **Strongest rival and falsifier.** Equal-evidence RegulaTutor + DICE can select the same move without explicit dependencies. Change who supplied **one required step**, or invalidate just its condition, holding the outcome, recency, counts and other steps fixed. The policy must change its treatment of that step, preserve credit for an unaffected sibling and ignore a sham paraphrase. If deleting the links preserves performance, abandon the dependency claim. If transfer fails, drop the learning claim.

## 3 · One controller, two observation settings

[未运行] **State.** For each of up to three immediate prerequisites in dependency order, retain event/span, operation, required and observed condition, sequence position, `applicability ∈ {covers, changed, unknown}`, `validity ∈ {supported, refuted, unresolved}`, `origin ∈ {learner, tutor, shared, unseen}`, `supplied_prerequisite_IDs` and `superseded_by`. Separate the correctness of an outcome from that of the inferred method. Preserve the raw event. A correction replaces only the conflicting premise. Tutor correction alone never updates learner mastery.

[未运行] **Retrieval and revision.** Index the entire allowed prefix. Select the latest related success, best earlier applicable precedent (most matching required conditions, recency tie-break) and latest counterexample, including intervening failures. For step j admit independent credit only if a covering, valid, unsuperseded learner demonstration survives deletion of indispensable tutor-supplied dependencies and there is no unresolved contradiction. A fresh self-contained attempt can restore credit. A correct bit supports item familiarity only. A missing diagram or ambiguous alignment stays unknown. Symbolic checks can refine validity, never gate participation.

[未运行] **Select one of five moves** at the earliest blocking step. Repair takes priority over enabling when a false premise would invalidate the hint.

1. [未运行] **Repair** the precise refuted premise, preserve correct siblings and request a corrected step.
2. [未运行] **Contrast** the changed condition and ask which operation must change. Never show the held-out transfer variant.
3. [未运行] **Elicit** one unsupported operation, or ask for the missing information needed to attempt it.
4. [未运行] **Enable** after the first failed attempt, explicit impasse or repeated empty prompt. Demonstrate a bounded analogous substep and ask for the next original step. Avoid revealing the answer. Require an executable opening move even before any learner attempt.
5. [未运行] **Recognize and fade** when warranted. Acknowledge only demonstrated work, then advance or close.

[未运行] **TR, E and Qwen2.5-7B-Instruct (Q) on EduardoRL and MTB.** Freeze a private plan (step, evidence, admissible moves, prohibited disclosure) before revealing the unconditioned draft b. Deliver b byte-for-byte if compliant. A false endorsement, supplied target, lost condition, unsupported closure or failure to offer a feasible next step triggers **one same-backbone regeneration** from the untouched prefix plus the specific constraint. Audit again. If still defective use a grounded minimal question for the selected step, otherwise fall back to b and count the failure. Never append drafts or simulated turns to history. Never score a tutor-supplied step as a learner demonstration. A compliant alternate teaching move is acceptable. Avoid forcing stylistic conformity.

[未运行] **LongTutor native inference.** T1 uses a separate window-limited index with exact lookup, aggregation and evidence absence checks. T2 uses the frozen R/C screen, then permits T only with a cited precedent, changed operation and no covering earlier combination. Default uncertain P/T to P and expose uncertainty. T3 teaches the missing operation without imputing a method. Use separate common-diagnosis teaching and end-to-end rows. No ownership inference from timestamps.

[未运行] **Coverage accounting.** Target 100% monitoring. Active requires a precommitted evidence-linked decision plus a delivered compliant move, even when b already implements it. Generic approval, failed audit, unsupported passthrough, mere reformatting and fallback score zero. For live dialogues require ≥80% active tutor turns within each active dialogue. Report active/all assigned, independently validated unchanged keeps, attempted regeneration, accepted changes, missed violations, newly introduced harm and coverage without symbolic evidence. Audit both changed and unchanged outputs blind. An edit-only definition would give much lower coverage. Publish both rates.

## 4 · ACL Main tables and evaluation contract

|Table and unit [未运行]|Rows and matched controls [未运行]|Outcomes and minimum practical effect [假设/待验证]|
|---|---|---|
|[未运行] **1 · LongTutor** 1,000 UIDs, T2 also 611 unmarked, × 100 and 199 separately|Q B0, strong, JSON-fixed strong, rule and type foil with a shared renderer, equal-history retrieval, faithful RegulaTutor/PairRoute, CLEAR-Mem, PLCD and CoMMA adaptations, Q+ours. Isolate the 715 inherited-label wrappers as a content appendix.|T1 IE/MR/HC semantic accuracy and mean, EM separately. T2 F4, accuracy, T precision/recall, displaced P. T3 four dimensions and mean, jieba ROUGE-L supplementary. Target +.04 F4 over best, higher accuracy, no T1 drop and +.20/5 T3. Report marked/unmarked harms.|
|[未运行] **2 · EduardoRL** 494 assigned indices, cluster 493 unique sources|Cold, then Q, TR and E each ± controller on their own histories. Same student, limits, masking and scoring per pair. Separate local Q from original Llama student protocol.|Raw same and transfer, raw and normalized gains, 00/01/10/11, regressions, leakage, cap hits and dialogue cost. Target +2 pp transfer and +.02 normalized transfer over the strongest on each, +1 pp raw in cold failures, ≤1 pp same loss and ≤1 pp extra regression.|
|[未运行] **3 · MathTutorBench** 1,150 regular + 327 hard prefixes × scaffolding and pedagogy|Q-Math, Q/TR/E each ± controller, matched prompt-only revision r, separate legacy Q editor, ScaffoldLM and teacher reference. No answer or teacher reference in generation.|[MathTutorBench Table 4](https://aclanthology.org/2025.emnlp-main.11.pdf) [文献核验] Strict fraction scoring above teacher in S/SH/P/PH. Unclamped upstream native BF16, LREC separately (local FP32, report clipping), never average the two judges. Native FP32 and matched clamp sensitivity. Target +3 pp on each hard cell and four-cell mean, positive regular gains, no LREC reversal, fewer blinded false approvals.|
|[未运行] **4 · Mechanism** 120 independent families, one binary pass per family|Matched 2×2 in §5, faithful integrated rival separately, recency-only, no older precedent, no enabling, first-attempt-only, generic equal-budget regeneration. Repeat P2 actor and outcome-only vs shown-work perturbations with paraphrases.|Report paired changes, sibling preservation, sham stability, unsupported attribution, regeneration harm, latency and GPU-seconds. A selected development toggle requires a fresh sealed replication.|

[实测统计] On the 715 LT receipts the three local named wrappers all inherit B0's 178/715 diagnoses. On matched 252 Eduardo indices TR/E transfer is 62.18/62.70% but normalized Δ is .243977/.234972. TR full transfer is 4,907/7,904 = 62.08%. [文献核验] [Eduardo §§3.4–3.6](https://arxiv.org/pdf/2610.06446) uses the **mean hit rate over 16 draws**, not an any-hit pass@16. For each source, post p and cold c, average p−c and separately average (p−c)/(1−c) when p>c, p−c otherwise. [未运行] Use ≥9/16 for descriptive majority transition cells. Retain malformed attempts. Report regression fractions per assigned and per cold passer.

[未运行] **Inference.** Freeze comparisons before access, keep all assigned failures, separate reproductions from adaptations and previous audit exposure from an independent lockbox. Use three paired seeds for stochastic finalists, 10,000 paired family bootstrap samples and Holm-adjusted .05 tests over declared comparisons. Cluster LT by connected learner/item family, Eduardo by source and MTB by linked stem/dialogue. A practical threshold alone earns no win. Require simultaneous positive lower bounds for superiority claims. Record unavailable comparators. Do not claim to beat an unscored rival.

### Official judging before submission

[文献核验] [LongTutor Eqs. 1–3, App. H, Fig. 6](https://aclanthology.org/2026.acl-long.1371.pdf) uses T1 exact match **or** zero-shot semantic equivalence. T3 evaluates each output individually against gold at temperature zero. Average history use, strategy alignment, coherence and appropriateness on 1–5, independent of the returned overall field.

[未运行] **0 CA development.** Exact T2 counts and T1 EM, separately labeled local T1 equivalence and T3 proxies. Calibrate a frozen independent open judge against two blinded readers on disjoint cases, publish agreement, bias and rank reversals. Mixed or poor agreement blocks proxy-only promotion. No generation or selection judge grades its own answer.

[文献核验] [Google standard pricing](https://ai.google.dev/gemini-api/docs/models/gemini-3-flash-preview#pricing) lists USD 0.50/M text input and USD 3/M output including thinking for `gemini-3-flash-preview`. [Model availability](https://ai.google.dev/gemini-api/docs/deprecations) and snapshot equivalence require rechecking. [假设/待验证] **2,000 individual requests** for one winner and one frozen rival on the 100-record table. At 1,200 input and 400 billed output tokens each, USD 3.60. At 25,000 and 400, USD 27.40. These are scenarios. The stated roughly 18 ca balance and USD conversion are unverified.

[未运行] After all gates, before ACL submission, freeze texts and rubric, count each exact serialized input with an approved tokenizer, verify provider conversion, available balance and data-transfer permission. Preprice a **maximum** using input counts, enforced billed output/thinking ceilings, retry cap and fees. Future realized output cost cannot be exact in advance. Request explicit approval only if the cap fits comfortably. Keep a hard spend stop. No external token counting on private text without permission. T1 semantic judging, 199-window scoring and further rivals cost extra. If unavailable, leave the official cells blank and withhold the corresponding claims.

## 5 · Two-stage execution after sign-off

[未运行] **Hard total 24 aggregate H100-hours, 0 CA.** Queue time and human review are additional wall time. Count loading, prefills, teacher and student decoding, judging, failures and retries. Allocate in this order. Predeclare seed 42 and freeze families before scoring. Keep all audit examples, synthetic variants and reader calibration families out of the independent evaluation. If only previously exposed benchmark data exist, label the panel exploratory. No dev selection may be presented as independent confirmation. Use the 30-item check, the mechanism test and the natural panels on separate families.

### Stage 0 · ≤3 H100-hours

|Allocation [未运行]|Parity and fail-closed checks [未运行]|
|---|---|
|[未运行] 1 h LT|Reproduce all four rule/foil rows in §1 exactly, rebuild target marker masks, verify 100/199 visibility, run 32 JSON cases and 24 disjoint judge calibration pairs. Require valid constrained schema, no hidden fields, absolute mean per-arm T3 bias ≤.25 and ≥75% agreement on direction of non-tied human preferences (≥12 decisive pairs). Otherwise suspend the proxy gate.|
|[未运行] 1 h MTB|32 prefixes, both instructions. Cross raw vs equal clamp with BF16 vs FP32 native. Replay LREC separately. Verify teacher hashes, exact score joins, no inaccessible evidence, clipping logs and reproducibility of stored wins under their original precision. Track all flips.|
|[未运行] 1 h Eduardo and timing|Rejoin stored 16-draw grades for eight cells, verify masked teacher text, limits and variant isolation. Time full batched controller paths and both tutor backbones with warm-up and cold starts. Require no unexplained parity mismatch and projected stage costs within each cap.|

[未运行] **Human check within Stage 0, no paid call.** Randomize 15 unmarked T and 15 unmarked P into 15 pairs without repeated learners or target families across pairs. Maximize same-target matches up to 11, match the rest by public type, concept, prior accuracy and lag. Use the local 199 history, flag marked precedents. Hide IDs, labels, rationales and class balance initially. Two readers independently label T/P/underdetermined and cite evidence. Then require one randomized forced choice per pair with a blinded tie-breaker. Report agreement, unknowns and same-target vs matched strata separately.

[实测统计] Under independent fair choices, ≥12/15 has one-sided exact p=.01758, ≥11/15 p=.05923. [假设/待验证] This probes separation on constructed pairs. It cannot estimate a population ceiling or natural precision. If <12, dependent pairs or missing ratings, keep T as a rubric diagnostic only. Overall T2 and T3 gates remain. No hidden-label tuning.

### Stage 1 · ≤21 H100-hours

|Allocation [未运行]|Frozen experiment and throughput condition [未运行]|
|---|---|
|[未运行] 4 h mechanism|120 independent dev families × original, one causal edit and one sham × four cells = 1,440 logical decisions. Randomly draw from an equal mixture of condition and ownership edits. Use Q and a common natural draft. Two readers freeze acceptable actions before seeing outputs. Score blinded outputs with adjudication. ≤10 s/logical decision all-in, or ≤15.38 s/off decision with exact reuse and both on-streams costing ≤.30 extra each.|
|[未运行] 1 h interface check|32 held-out TR Eduardo prefixes, half each at moves 1 and 2, plus eight per MTB cell. Same frozen state and tutor. Generate I directly from the plan and II from an isolated natural draft plus audit. 64 pairs, ≤28.125 s per pair including audit. Match maximum tokens, compare actual cost. Offline action and harm check only.|
|[未运行] 2 h LT|96 dev families sampled without outcome selection, one per target family, **199** as the primary local feasibility window. Two Q outputs per family (JSON-fixed strong, ours) plus deterministic controls. ≤37.5 s/output including local judging. Retain 100-record checks in Stage 0 and the separate paper table.|
|[未运行] 3 h MTB|64 regular + 64 hard independent prefixes × S/P × TR direct, matched TR-r, TR+ours = 768 replies, ≤14.06 s/reply including both scorers. Use raw native BF16 and separately versioned LREC.|
|[未运行] 11 h Eduardo|96 common distinct sources × TR and E × direct/controlled, fresh trajectories × 32 finals = 12,288 post attempts. Reuse frozen cold only on exact identity and protocol match. Include any fresh cold within cap. No treatment chosen by post status.|

[实测统计] **Why price 96 pairs on both RL tutors?** Historical TR rollout/post allocations 5,748/17,064 s over 494, E rollout 14,392 s over 494 and post 11,842 s over 252. [假设/待验证] Linear unmodified-twin cost is 192×(5,748+17,064)/494/3,600 = 2.46 h TR and 192×(14,392/494+11,842/252)/3,600 = 4.06 h E. The remaining **4.48 h** must cover steering, extra turns, fragmentation and cold mismatches. Require measured feasibility before launch. Stop at cap and mark incomplete if missed. No post hoc downsizing or one-day promise.

**Fair mechanism comparison**

[未运行] **L0/D0** retain/delete only the link between prerequisite and supporting evidence, both without simulation. D0 retains counts, events, actors, timestamps, raw text and a matched RegulaTutor-style state. Erase the explicit binding, never censor the underlying observations. **L1/D1** add the identical DICE-style search budget. Use identical candidates, retrieval, move space, tutor, token ceilings and a shared trigger mask based solely on public ambiguity or disclosure risk. Use the admissible plan and a less revealing alternative as the two candidates. On triggered cases simulate one learner step per candidate and a no-intervention reference. Rank valid independent progress relative to that reference with teacher text masked for assessment. Never store a simulated success. Both on arms must cost ≤1.30 times their respective off arms in measured GPU-seconds. Report wall latency separately. D0 is an ablation. D1 is an adaptation. A full faithful integrated competitor belongs in the main table.

[未运行] One family passes only with correct original and edited moves, intact sibling credit and stable sham. Use two-sided exact paired McNemar at .05 in fixed order **L0 vs D0 → L1 vs L0 → L1 vs D1**. Stop confirmatory testing after the first miss. Report interaction descriptively. Require ≥+5 pp and p≤.05 on both later contrasts, unchanged safety, ≥90% sham stability and the compute caps to enable search in the natural panels. Otherwise stay off. Even a passing toggle needs fresh replication.

[实测统计] Exact binomial enumeration over discordant pairs at n=120 gives 83.34% power for .225/.075 win/loss probabilities and 45.44% for .20/.10. [假设/待验证] This is power for the first contrast only. With the observed matched SD .24188 as a proxy, 2.802×SD/√96 ≈6.9 pp detectable raw transfer at 80% power. At .20 accuracy discordance the approximate detectable difference for 96 LT cases is 12.8 pp. Under independent natural sampling at 10.2% T, P(fewer than seven T) ≈.13. The gates are directional screens. Neither a null screen nor a small point win resolves superiority.

### Keep / Pivot / Stop

[未运行] **Keep means fund a fresh replication only.** Require all rows below. Freeze the controller after the mechanism test. Never rescue a miss by switching endpoints, tutors or windows.

|Gate [未运行]|Required result [假设/待验证]|
|---|---|
|[假设/待验证] Mechanism and interface|L0−D0 ≥10 pp and p≤.05, both edit types positive, ≥90% sham stability. Retain II unless I delivers ≥4 more correct paired decisions out of 64 with no more serious errors, or II introduces ≥3 more serious errors than I. Either exception triggers a separate interface replication before scaling.|
|[假设/待验证] Coverage and safety|Monitor every eligible turn. ≥77/96 active LT, ≥77/96 dialogues for **each** live tutor and ≥52/64 per MTB cell. Blind-review changes and unchanged passes on a prespecified random 32 families per panel/backbone plus all flagged severe cases. On the random sample require ≥80% verified active decisions and no net increase in severe errors (false validation, unsupported closure or solution disclosure). For draft audits also require ≥70% recall on actionable violations. If <10 opportunities, extend blinded review across the locked panel. Persistently sparse cases leave recall unresolved.|
|[假设/待验证] LT|Against **same-panel** controls require F4 ≥best +.02, accuracy within one correct row of best or higher, T1 EM within 1 pp of JSON-fixed strong, paired T3 proxy ≥+.15/5 and positive blinded teaching preference balance. With ≥7 distinct T require ≥3 recovered T and at least as many recoveries as displaced true P vs rule. With fewer, require the overall gates and defer T-specific inference. No full-set .6333 cutoff on a different sample.|
|[假设/待验证] EduardoRL|TR+ours vs TR ≥+2 pp raw masked transfer, Δtransfer positive, raw gain positive on predeclared cold failures. E+ours vs E nonnegative on raw and Δtransfer. For each, same loss ≤1 pp and at most one extra majority regression per 96. Report cold-fail denominators, draw failures and uptake before masking.|
|[假设/待验证] MTB|Equal-cell mean native win ≥+3 pp vs stronger mean of direct and r, neither hard cell below its stronger rival, nonnegative mean LREC difference, fewer blinded false approvals. Show gross repairs and newly lost wins.|

[未运行] **Stop overrides Keep.** Invalidate any leaked or mismatched comparison. Stop the dependency thesis for L0−D0 ≤0 or sham stability <80%. Stop deployment for ≥5 pp excess blinded severe errors on any representative panel or ≥5 pp lost transfer on either tutor. **Pivot** on other misses or inconclusive precision. Isolate representation errors, audit misses and failed regeneration. Test bounded enabling against generic help if cold failures stall. No automatic LoRA, DPO or GRPO. Only revisit distillation with verified decisions and persistent realization or cost failure on disjoint training families.

### Deferred completion is outside the 24 hours

[实测统计] E has 494 sealed trajectories and 252 scored indices (0–252 excluding 100). The `d34…/attempts.sqlite` ledger contains 8,064 draws and 4,363,478 output tokens. The 15 one-GPU `logs/edurl-wave1-*.out` fragments 114213, 114218, 114244, 114259, 114267, 114275, 114283, 114292, 114307, 114336, 114349, 114364, 114370, 114380 and 114513 total **11,842 allocated seconds** in historical Slurm accounting, including in-job grading (`src/h100_benchmarks/wave.sbatch:45–53`). Remaining workload **242×2×16 = 7,744 draws**, ≤6,195,200 output tokens at 800 each.

[假设/待验证] **11,842/3,600 × 242/252 = 3.15891 allocated H100-hours** at the prefix rate. Reserve 4 h separately, subject to later approval. Future time depends on generation lengths, batch packing and retries. Queue time excluded. Resume only on matching seals, student, draw seeds and grading hashes. This completes a historical baseline only. It cannot substitute for matched live twins.

## 6 · Mutual-critique changelog

- [假设/待验证] Antigravity exposed uncalibrated floats. The revision separates condition, validity and agency while allowing unobserved methods.
- [实测统计] Round 1 falsified the same-day shortcut. Round 2 found 17 extra marked targets and 381 window-sensitive query rows.
- [假设/待验证] Antigravity identified destructive rewriting. The provenance check isolated a cross-model editor. Precommit the decision and protect valid natural drafts.
- [假设/待验证] The stall objection adds positive assistance from the first real impasse. Monitoring alone earns no coverage.
- [假设/待验证] The budget critique removes the second full blueprint. The missing fourth search cell is restored and the 242-index completion is separately priced.
- [未运行] Move official judging before submission with explicit approval. **The design is settled for testing.** Evidence for an ACL Main win still depends on the frozen tests, a faithful rival and authorized official scoring.
