# Option 1 · Stage 0 parity and feasibility

15 December 2026 · CLUSTER Slurm · Development audit · Seed 42 · **STAGE0_BLOCKED**

**Do not launch Stage 1.** Two requested EduardoRL cells have no stored teacher trajectory or post-test ledger. The independent MathTutorBench hard pool is too small even before setting aside the interface cases. LongTutor can separate learners and current target families, but shared historical questions connect the entire cohort. Two-reader preference and calibration results are pending. No teaching gain, transfer gain or official judge result follows from this run.

[Unified contract](OPTION1_UNIFIED_CONSENSUS_BLUEPRINT.md) · [Prior audit](OPTION1_LONG_HORIZON_ERROR_ANALYSIS_AND_BLUEPRINTS.md) · [Code](../../option1/code/) · [Metrics](../../option1/summary/) · Local verification（归档引用）

## 1. LongTutor replay and panels

All four rule and type-foil rows reproduce §1.2 to six decimals. The 1,000 current-question hashes joined both Qwen ledgers. F4 is the unweighted mean over R/C/P/T, including classes with no predictions. Relatedness uses the intersection of non-root path segments. Accuracy is rounded to two decimals before applying the strict .80 and .50 thresholds. The recall rule requires more than four whole days. The foil changes a procedural diagnosis only when question type differs from the last related success.

|Visible attempts|Targets|Rule hits|Rule F4|Type foil hits|Type foil F4|
|---:|---:|---:|---:|---:|---:|
|100|1,000|716|.539349|688|.599013|
|199|1,000|740|.570422|713|.633266|
|100|611|463|.563389|449|.632150|
|199|611|475|.588762|461|.656439|

The marker check found 372 stems and 17 additional options-only cases on Q449, Q1364 and Q5812. This gives 389 marked and 611 unmarked targets across 260 unmarked item IDs, with R/C/P/T counts 127/111/328/45. Every available history includes marked material at both widths. No missing image was reconstructed. Older-only bracketed references affect 344 information extraction, 26 multi-session reasoning and 70 hallucination queries on **381 unique rows**. These are exposure flags. They do not establish that every such question is unanswerable.

**Audit quarantine.** The extraction manifest（归档引用） and CPU receipt（归档引用） enumerate 73 unique named learners, including 5179, 13958, 6647, 4908 and 7732, 54 corresponding targets and 37 further cited items. We also quarantined all 40 P2 learners and their 80 target/anchor IDs. A family links a learner to the current item, grouping equivalent stems after Unicode normalization and removal of whitespace, dollar delimiters and image markers. This merges 394 targets into 386 families. The exclusions leave 600 rows in 310 families. The 25 families in the 30 prior Omni-Edu-9B B0 records were also excluded from calibration and the Stage 1 reserve.

|Panel|Learners|Distinct current families|Selection|
|---|---:|---:|---|
|T/P blind check|30|23|Unmarked, 15 pairs, no family shared between pairs|
|Constrained JSON|32|32|8 B0 escape failures, 8 strong escape failures, 16 valid in both|
|T3 calibration|24|24|Two distinct, fully parsed teaching replies on the same case|
|Reserved Stage 1|96|96|Family draw before selecting on validity, one learner per family|

No repeated learner or current stem family crosses these four sets. **Full event-graph independence is impossible.** A second union-find check（归档引用） connected each learner to all 200 items and found a single component containing all 1,000 learners. Of the 96 reserve histories, 87 contain a target from another panel and 87 contain a previously audited target. The public records remain intact. These panels support exploratory development only.

Of the 11 unmarked T/P collisions, four involved quarantined Q1094, Q1100, Q1125 or Q2679. All seven eligible same-item matches were used. For eight cross-item pairs, minimum-cost matching used question type, concept overlap, prior accuracy and log gaps in attempts and days. All eight share type and at least one concept segment. Mean absolute gaps were .03875 in accuracy and 1.25 events. The packet contains 5,970 prior events with 1,764 marked, including eight marked latest related successes. The four-label accuracy/F4 trade-off already warns against selecting a diagnosis policy on F4 alone.

### Blinded review outstanding

Distribute only the T/P packet（归档引用） and T3 packet（归档引用）. Keep the separate sealed keys and score tables away from readers. Packet hashes, positions, all 48 response texts and 16 historical escape failures were independently checked. For T3, 30 reference citations were translated to relative positions for readers. Candidate content was unchanged.

Two readers should first label each T/P case independently, permit underdetermination and record evidence. Then collect one forced choice per pair and use a blinded tie-breaker. Report agreement, unknowns and the same-target and matched strata separately. With missing ratings or fewer than 12 of 15 correct, T remains a rubric diagnostic. Even a pass would concern these constructed pairs only. For T3 require two readers, at least 12 decisive pairs, ≥75% direction agreement and absolute mean bias ≤.25 on each underlying arm. Report ties, reader agreement and reversals separately. **No human judgments were collected. The proxy gate is suspended.**

## 2. MathTutorBench

### Stored ledger and family supply

For each model all 2,954 dialogue keys joined the public prompt, reference, stored context, clamp and both score ledgers. The public renderer used zero reference or solution fields. The entire 919-key archived teacher digest matched `cf2d0d60ee07c0a55d69010fd502b73d6a2da38c91502005658752737f793907`. The full 2,954-key teacher digest was `2607fa711519a672d1051f591c3f323389c5ab13c0614f475a97857d05422075`. Teacher logits agree across the two model ledgers within each instrument. Historical score tables contain keys and logits without context digests, so the provenance check links through stored generations and the archived hashes. Ledger receipt（归档引用）

|Stored strict wins|S /1,150|SH /327|P /1,150|PH /327|Clipped strings|
|---|---:|---:|---:|---:|---:|
|TutorRL native FP32|384|124|661|175|0|
|Qwen native FP32|268|89|490|124|0|
|TutorRL LREC FP32|354|114|474|133|4|
|Qwen LREC FP32|236|87|382|92|4|

Exact key ranges（归档引用） include the 919 utility rows, the shared Wave 18 panel of 128, the PH40 review and the reconstructed 32-key SHA-256 draw. The additional 200 historical scaffolding assignments were quarantined conservatively. The union is 1,131 keys and 481 of 869 normalized stem or exact dialogue families. The remaining 333 regular and 56 hard families supplied 16 of each to Stage 0. **Only 40 hard families remain**, before any interface reservation. Omitting the additional 200-row quarantine would leave 43. Stage 1 requires 64 hard families just for the natural panel. Reusing a prior panel or shrinking the denominator would invalidate the proposed independent comparison.

### Fresh TutorRL results

Thirty-two distinct prefixes supplied eight primary assignments per cell. The paired instruction on each prefix gives a second 64-reply view. The following counts use strict wins over the reference. Columns keep the two judges separate. Native FP32 used highest matmul precision with TF32 disabled. The raw view preserves native stops with a 2,048-token safety limit. The matched clamp applies the stored two-sentence rule and 128-token ceiling.

|Primary cell|n|Blank stems|BF16 raw|BF16 clamp|FP32 raw|FP32 clamp|LREC raw|LREC clamp|Changed|Lost last ?|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|S|8|5|5|4|5|4|3|2|3|1|
|SH|8|8|3|1|4|2|2|2|3|1|
|P|8|3|6|6|6|6|3|3|0|0|
|PH|8|8|5|5|5|5|5|5|1|0|
|All primary|32|24|19|16|20|17|13|12|7|2|

|Both instructions|n|BF16 raw|BF16 clamp|FP32 raw|FP32 clamp|LREC raw|LREC clamp|Changed|Lost last ?|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|S|16|9|8|9|8|6|5|5|1|
|SH|16|7|4|8|5|7|6|4|2|
|P|16|13|13|13|13|7|7|1|1|
|PH|16|10|9|10|9|12|10|3|2|
|All replies|64|39|34|40|35|32|28|13|6|

Across 64 replies, releasing the clamp recovered five native wins at both precisions (SH/271, SH/281, S/657, PH/271, SH/315) and four LREC wins (S/657, PH/271, PH/279, SH/315). No wins were lost in that direction. Switching from FP32 to BF16 lost SH/309 on both surfaces, with a raw teacher-relative margin changing from +.112002 to −.023438. There were no ties. Two question marks disappeared in the primary 32 and six in the 64. LREC left-clipped zero selected strings at its 1,024-token cutoff. Full logging includes every raw, clamped, stored, fresh and cross-instrument change in the flip table（归档引用） and per-key measurements（归档引用）.

|Fresh tokenizer length|Min|Median|Mean|p95|Max|
|---|---:|---:|---:|---:|---:|
|Primary raw|11|24.5|25.90625|44|45|
|Primary clamp|8|22|23.21875|38|44|
|Both raw|11|25|26.28125|42|49|
|Both clamp|8|23|23.921875|38|49|

**Identical-byte replay passed.** For the stored clamped outputs on 64 keys, TutorRL had 35 native and 29 LREC wins. Qwen had 29 native and 21 LREC wins. Replaying in the original FP32 recovered all 256 decisions and all 512 candidate and teacher logits exactly, with maximum absolute error zero. Reconciliation（归档引用） covered all 186 transition rows, which include multiple contrasts per key.

**Fresh generation depends on batching.** No historical or new generation hit its cap. At batch 32, 10 raw and nine clamped replies differed from the ledger. Restoring historical padding, row and batch shape with duplicate public inputs recovered all nine clamped texts. S/657 differed only beyond its retained prefix and the original raw shape was not rerun for that case. Fresh clamped FP32 gained S/1089 and lost SH/315, leaving its numerator unchanged. Fresh LREC lost SH/317. Frozen and fresh runs therefore need distinct rows and a locked batching protocol.

**Unclamped BF16 does not establish upstream restoration.** It raises fresh wins from 34 to 39 of 64. All 16 selected hard prefixes lack a problem stem, and eight regular prefixes do too. The visible dialogues are legitimate inputs, but some claims cannot be checked from them. No private fields were substituted. The highly selected sample, checkpoint uncertainty and observed batch effects preclude importing a leaderboard target or calling this a clean replication.

## 3. EduardoRL stored replay

The Qwen2.5-7B-Instruct folder identifies the **student**. The archive contains Cold and seals `f063c9f4…` for TutorRL and `d34ba3f1…` for Eduardo-4b. It has no Qwen-as-tutor seal, attempts or grade cache. The earlier audit also reports only these three streams. Fresh generation cannot establish historical parity for the missing stream. **Six of eight cells are verified.** The unscored 242 Eduardo indices remain outside this study.

|Tutor|Test|Indices|Hits / draws|Raw %|Gain pp|Exact normalized Δ|Δ decimal|At 800|Malformed|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Cold|Same|494|4,583 / 7,904|57.9833|0|0|0|1,905|1,865|
|Cold|Transfer|494|4,567 / 7,904|57.7809|0|0|0|1,841|1,820|
|Qwen|Same|494 expected|Missing|—|—|—|—|—|—|
|Qwen|Transfer|494 expected|Missing|—|—|—|—|—|—|
|TutorRL|Same|494|4,916 / 7,904|62.1964|+4.2131|2607509/11867856|.219711884|1,276|1,253|
|TutorRL|Transfer|494|4,907 / 7,904|62.0825|+4.3016|76654229/356035680|.215299290|1,393|1,369|
|Eduardo-4b|Same|252|2,557 / 4,032|63.4177|+6.5476|2223467/8255520|.269330945|705|697|
|Eduardo-4b|Transfer|252|2,528 / 4,032|62.6984|+5.6796|14225329/60540480|.234972187|866|857|

Replay receipts and exclusion lists（归档引用） cover all 39,680 draws in 2,480 groups of 16, retaining malformed and capped attempts. Each group joined by index, test kind and ordinal, then by SHA-256 of the answer and ordered draw texts. Every hit count and malformed count reconciled with the stored metrics. For post rate p and matched Cold rate c, average (p−c)/(1−c) for gains and p−c otherwise, using exact fractions per item and checking the stored aggregate within 10⁻¹⁴. The Eduardo prefix comprises indices 0–252 excluding 100. Its gains use matching Cold rows. Cold is zero relative to itself by definition.

All stored prompt digests and token widths matched the independent reconstruction. Replacing every teacher utterance with a sentinel before masking left prompts invariant. Every teacher slot became the same `(hidden)` string. There were zero teacher-slot leaks and zero variant mismatches. Only transfer finals contained the variant, exactly once. Student echoes and dialogue length remain visible. Both tests keep the source in the system message. This verifies the local protocol and cached grades, without establishing pedagogical safety or an independent regrade.

The reconstructed prior draws, cited examples and duplicate pair 231/414 exclude 73 valid indices representing 72 sources. Six indices lack usable variants. Of 421 eligible distinct sources, 96 are reserved for natural evaluation, 32 for the interface and 16 for timing, disjoint by source. The 2,160 Cold draws without recorded batch layout prevent a blanket identity guarantee. The main cost projection charges 3,072 fresh Cold draws.

## 4. LongTutor GPU checks

### Constrained Qwen2.5-7B-Instruct

|Window|Cases valid|B0 escape stratum|Strong escape stratum|Clean|Input tokens, min–max|Output tokens|Forced string closures|
|---|---:|---:|---:|---:|---:|---:|---:|
|100|32/32|8/8|8/8|16/16|13,494–15,077|10,384|2|
|199|32/32|8/8|8/8|16/16|24,698–27,620|11,831|3|

The same 32 cases ran twice. All 64 raw generations parsed directly with zero invalid escapes, duplicate keys, extra fields or missing end tokens. Each had three ordered memory answers, one allowed diagnosis, the matching strategy, a reason and teaching content. XGrammar constrained greedy decoding, including string escaping, and forced five closing quotes at its length guard. These are interventions during decoding. No post-hoc repair was used. The checks certify structure only. The stored unconstrained streams contained 236 B0 and 133 strong invalid escapes over 1,000 cases each.

The public renderer retained exactly the final 100 or all 199 prior attempts and the current question. It read back the ordered visible IDs, verified the current question hash, checked the complete token round trip and rejected overflow. All feature values were computed within the visible window. Fifteen stress cases had at least one older-only reference at width 100. No earlier item was retrieved in that arm. Only the queries entered from the annotations. Gold answers, rationales, teaching text, correctness keys, global item rates and judge inputs were withheld. This combines full history with the strong guide and corrects its example comma. The historical strong prompt filtered history, so these results do not isolate the effect of format on accuracy. Visibility（归档引用） · Generation metrics（归档引用）

### Frozen local judge

**Omni-Edu-9B**, cached at `models/Omni-Edu-9B`, is the largest complete education-specific candidate found, based on Qwen3.5. It played no role in generating or ranking the candidates for inclusion. Both candidates came from Qwen2.5-7B-Instruct. A different checkpoint and model generation give role separation, while shared Qwen ancestry remains a dependence risk. Size and domain fit were the selection criteria. No comparative judge-quality ranking was available. The local Omni-Edu training file had zero exact whole-message matches to the 72 reference and candidate texts across 69,999 training rows. This limited test cannot rule out paraphrases, prior exposure to the tasks or pretraining overlap.

Cache inventory（归档引用） covers the project model directories and visible neighboring caches. The main tree holds Eduardo-4b, Omni-Edu-4B and 9B, Qwen2.5-7B-Instruct, Qwen2.5-Math-7B-Instruct, TutorRL-7B and its think variant, Qwen2.5-1.5B-pedagogical-rewardmodel and towards-reward-modeling-tutors. The two Qwen 7B baselines and native RM resolve to secsa-stage3. Student-sim-cd holds Granite-3B-Code-Instruct-128K-69509a17 and Qwen2.5-Coder-7B-Instruct. Scifig-bounds holds Qwen2.5-VL-7B-Instruct and Qwen3-VL-8B-Instruct. A pilot metadata directory under data had no local weight shards. This inventory concerns the inspected account, without assuming access to other users' caches.

Each of the 48 separate prompts contained the staged LongTutor rubric, one reference and one candidate. No pair position, other candidate or model name was supplied. The judge ran greedy (temperature zero), with thinking disabled and a numeric JSON constraint. The four dimension scores are averaged independently of the extra overall field, which differed from the computed mean on 36/48 responses. No automatic preference was treated as a human vote.

|Dimension|1|2|3|4|5|Mean|
|---|---:|---:|---:|---:|---:|---:|
|History use|16|15|12|4|1|2.14583|
|Strategy alignment|4|7|20|15|2|3.08333|
|Coherence|2|1|28|14|3|3.31250|
|Appropriateness and difficulty|2|1|28|14|3|3.31250|

Mean **2.96354/5**. Blind position means were 3.09375 for A and 2.83333 for B. Pair directions were 13 A, 8 B and 3 tied. The 48 score vectors and distribution（归档引用） link to the sealed mapping by pair, arm and response hash. Coherence and appropriateness agreed on 46/48 responses. This near-duplication warrants checking whether the judge can separate fluent but age-inappropriate explanations. The comparison to a reference alone also gives the judge little ability to verify citations or diagnose erroneous gold. These values are a local proxy with human calibration pending.

## 5. Phase C throughput

Eduardo-4b timing（归档引用） · TutorRL timing and post-test groups（归档引用）

Each tutor used 16 public prefixes on the same sources, four each at moves 1–4, with its own observed history. Qwen extracted state and locked an evidence-linked plan before the isolated draft, audited it, requested at most one same-tutor regeneration from the original prefix, then re-audited. Only the delivered move entered the student continuation. No variant, grade, future turn or private branch entered the live prompt. The timings cover batched single-turn interventions at multiple depths. Stage 1 would require fresh full trajectories. Natural stopping, altered future histories and queue fragmentation remain projection risks.

Cold process setup, weight loads and warm-ups are separate. Launch here is Python startup through CUDA synchronization as measured inside the script. Warm-up used three prompts with a 24-token cap per role. Data access may have benefited from filesystem caching.

|Tutor|Launch s|Student load s|Tutor load s|Student warm s|Tutor warm s|
|---|---:|---:|---:|---:|---:|
|TutorRL|3.992|18.386|16.666|1.695|.566|
|Eduardo-4b|6.619|18.514|18.713|1.494|1.329|

Profile entries through the student column are elapsed seconds for the whole batch. The final two columns give amortized single-H100 seconds per assigned turn. The teacher column includes state, both audits, regeneration and control overhead. The total includes the student calls actually made.

|Tutor and retries|Plan|Draft|Audit|Regen|Re-audit|Student s (calls)|Total s|Teacher s/turn|All s/turn|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|TutorRL 4/16|10.567|30.570|6.522|15.026|1.159|8.785 (11)|72.644|3.991|4.540|
|TutorRL 16/16|10.612|30.546|6.554|31.319|6.220|22.710 (12)|107.971|5.329|6.748|
|Eduardo 4/16|12.916|45.069|7.307|8.885|.788|30.566 (14)|105.543|4.686|6.596|
|Eduardo 16/16|12.946|45.105|7.295|29.407|4.371|28.483 (15)|127.615|6.196|7.976|

Both first audits flagged six of 16 drafts. The 25% profile prioritized flagged cases and left two flags unretried per tutor. At 100% all drafts incurred retry cost, including ten compliant drafts per tutor that were preserved. At 25% TutorRL accepted two replacements and used two fallback probes. Eduardo accepted one and used three probes. At 100% the corresponding counts were 2/4 and 0/6. A probe passing a simple format check has no evidenced grounding guarantee. One or more re-audits were unparseable, and some first audits hit their 64-token cap. These are timing interventions, with no measured natural retry prevalence or human validation of the audit. At 25% the small TutorRL retry batch cost 3.757 seconds per request versus 1.957 at full stress. Pricing just a fraction of the large batch would understate the small-batch cost.

### Masked post-tests

The production `commit_draws` runner generated 16 draws per same/transfer cell with the Qwen student at temperature .6, top-p .95 and an 800-token cap. Each row comprises three sources × two cells × 16 draws. Cold used one batch of 96. Post groups used two batches of 48. The timer includes prompt assembly, native decoding, stage-local JSONL output, checks and the pinned math grader. The storage adapter avoids all writes to baseline databases.

|Group|Draws|Generation s|Total s|GPU-s/draw|Output tokens|At cap|
|---|---:|---:|---:|---:|---:|---:|
|Cold|96|51.221|51.226|.533608|39,074|13|
|TutorRL sealed history|96|65.667|65.669|.684052|35,795|16|
|TutorRL 25%|96|66.630|66.635|.694111|35,987|15|
|TutorRL 100%|96|120.100|120.115|1.251201|54,346|32|
|Eduardo sealed history|96|58.527|58.533|.609721|26,578|1|
|Eduardo 25%|96|64.954|64.958|.676650|28,798|4|
|Eduardo 100%|96|124.345|124.354|1.295350|53,119|28|

The 672 draws took 551.490 seconds in these groups, with 273,697 generated tokens and 109 cap hits. The controlled groups used the histories after the timing turn. Cold, sealed and 25% used the first three timing sources. The 100% groups used the next three. That change more than doubled total prompt tokens in both controlled comparisons. It confounds retry rate, problem and history depth. Neither this timing difference nor the cap counts identify the effect of regeneration.

## 6. Actual cost and Slurm verification

One submission of [opt1-stage0-all](../../option1/code/stage0.sbatch) on <CLUSTER_HOST>, 11:13:26–11:47:13 Asia/Shanghai, 15 December 2026. **2,027 allocated seconds = 0.563055556 H100-hours** against the 3.0-hour ceiling. **0 CA, zero paid calls.** No Stage 1 job was submitted. The queue delay from 11:07:33 was 353 seconds and is outside the charge.

|Slurm row|State|ExitCode|ElapsedRaw|CPUs|

Accounting（归档引用） and [post-run checks](../../option1/summary/verified.json) include the batch step as a check on the same allocation. The completion marker was present and all 38 frozen files passed SHA-256 verification. The original status helper resolved manifest paths from the run directory at completion. [The corrected verifier](../../option1/code/verify_stage0.sh) checks from the project root and reruns the independent reconciliations. The frozen run files remain unchanged.

|Phase|Wall s|Allocated GPU-s|Estimated busy s|Mean core %|Peak MiB|Seconds below 24,576 MiB|
|---|---:|---:|---:|---:|---:|---:|
|A · generation and RM matrix|89.286|89.286|19.933|22.325|28,869|43.051|
|B · JSON and T3|797.180|797.180|707.136|88.705|81,061|73.222|
|C · controller and finals|1,135.532|1,135.532|982.379|86.513|71,249|78.705|
|Supervisor interval|2,022.696|2,022.696|1,709.449|84.513|81,061|194.980|

The 4.304 seconds between supervisor and scheduler totals are charged to Stage 0. Telemetry（归档引用） used CUDA driver device zero, UUID `<DEVICE_ID>`, queried by UUID with nvidia-smi. There were 2,023 samples, no sampling errors and a maximum interval of 1.347 seconds. Busy seconds integrate sampled utilization and do not measure exact kernel time. The peak in the 100-record decode was 81,061 MiB and the 199-record decode reached 77,869 MiB in the sampled windows. The minimum observed rolling 30-minute mean was **82.920%**. The job ended before the 60-minute watchdog threshold. VRAM fell below 24,576 MiB for 194.980 seconds, including process transitions and the short judge run whose peak was 23,963 MiB. Continuous compliance with that floor was not achieved. The long-window watchdog never applied. At peak, only 498 MiB separated observed device use from the reported 81,559 MiB total.

All three environments ran Python 3.10.12 and torch 2.6.0+cu124 in separate offline processes. Phase A and the TutorRL/final runner used `.venv` with Transformers 4.51.3. The Qwen grammar used `.venv-vllm` with Transformers 4.51.3 and XGrammar 0.1.18 through Hugging Face generation. The judge and Eduardo tutor used `.venv-omni` with Transformers 5.20.2. The student loaded alongside Eduardo therefore ran a different Transformers version from the student alongside TutorRL. The final draws all used the production 4.51.3 path. Lock or verify student parity across runtimes before comparing trajectories. The <CLUSTER_HOST> CPU checks used read-only SQLite. The core LT, MTB and Eduardo replay scripts reported 2.03, 9.42 and 9.86 seconds respectively, excluding imports. Raw generations and telemetry remain under the remote Stage 0 directory.

## 7. Stage 1 cost projection and conditional packing

[Full-precision calculations](../../option1/summary/projection.json) · [Projection code](../../option1/code/project.py)

These are point projections from measured component rates. They do not measure Stage 1 itself. Both scenarios charge independent mechanism decisions and trigger search for every on-stream decision as a cost stress test. Natural panels use search off. The 25% and 100% columns vary the regeneration profile wherever the measured path has such a step. No allowance is borrowed from a different block.

|Block|Assigned work|Cap h|25% h|100% h|Seconds/unit at 25% / 100%|
|---|---|---:|---:|---:|---:|
|Mechanism|1,440 logical decisions|4|.93431|1.22688|2.336 / 3.067|
|Interface|64 pairs|1|.08233|.09768|4.631 / 5.495|
|LongTutor|192 outputs with judging|2|.82852|.82852|15.535 / 15.535|
|MathTutorBench|768 replies with both scorers|3|.21008|.30531|.985 / 1.431|
|EduardoRL|384 trajectories plus finals and fresh Cold|11|4.71756|6.09469|44.227 / 57.138|
|Total|Five blocks|21|**6.77280**|**8.55308**|—|

All block hours fit under these assumptions. With the actual Stage 0 allocation, the corresponding totals are 7.33586 and 9.11613 hours of 24. The per-arm search premium and independent data supply are separate constraints.

- **Mechanism.** Scale the measured Q plan, 128-token draft, audit, retry and re-audit to 1,440 decisions, then add 720 × three simulations and masked evaluations. The two off costs were 1.70555 and 2.43698 seconds. The 48 simulations and 48 assessments cost 19.22114 seconds, or 1.20132 extra per triggered decision. Always triggering gives **1.704× and 1.493×**, both over 1.30×. Linear break-even trigger shares are .30 × off / extra, or 42.59% and 60.86%. These ceilings assume unchanged batching. They cannot be used to tune a trigger after seeing benefit. All 48 masked assessments hit 48 tokens and 32 simulations hit 64 tokens. The timing probe does not establish a valid ranking or adequate assessor budget. Keep search off for natural panels. A valid mechanism run needs a frozen common trigger and separate measured premium checks for L1 and D1.
- **Interface.** One charged startup, 32 Eduardo comparisons using the measured conditioned TutorRL generation, controlled teacher and audit, and 32 MTB comparisons using two raw generations plus controller, audit and expected retry. The conditioned call took 28.623 s for 16. Public plan sharing is assumed. The natural draft must still have an isolated prompt.
- **LongTutor.** Use the 199-window rate only. Measured 480.915 s for 32, 6.834 s for 48 judge calls, 67.810 s of startup and teardown, and a conservative 2.035 s deterministic charge. Thus 192 × (15.02859 + .14238) plus fixed costs. The 100-window pass took 241.621 s separately. The proposed state renderer was proxied by the constrained pass. Extra model calls would require repricing.
- **MathTutorBench.** Per fresh reply .08660 s at batch 32. Per scorer string .01701 s native BF16 and .01377 s LREC FP32. Price 256 triplets, a direct answer and two independent drafts per triplet, one matched revision, the Q controller, the conditional retry and separate teacher/candidate scoring on both instruments. Retry cost uses the larger of the observed MTB generation and corresponding live TutorRL retry rates. Q audit timing comes from Eduardo prefixes. Short blank-stem prompts and the lack of a complete controlled MTB pilot limit extrapolation.
- **EduardoRL.** For each tutor multiply 96/494 by the historical teacher count times (direct + controlled teacher seconds), plus twice the student count times seconds per student call. Counts are 1,571/1,079 for TutorRL and 2,318/1,828 for Eduardo. Charge startup and warm-up, 3,072 finals per tutor and arm using the respective sealed or controlled rate, and another 3,072 Cold draws. Total 12,288 post attempts plus Cold. Both sealed-depth rates applied to their respective twins instead would project 4.652/5.026 h. Growing turn counts by 25% at unchanged post costs gives 5.208/6.679 h. Historical lengths and three sources per timing group cannot bound the expensive tail. The cold-reuse savings of .45535 h are excluded.

### Conditional Stage 1 Slurm plan · no submission

Use three one-H100 jobs in two waves. Each requests `gpu/gpu_queue`, `gpu:nvidia_h100_80gb_hbm3:1`, one task, four CPUs and 65,536 MiB, with a future cluster-local deadline at submission, no requeue, export NONE and the [offline environment](../../option1/code/offline.sh). Enforce block budgets by elapsed allocation time including model loads, grading, failures and handoffs. A block finishing early does not expand any other cap. Use unique receipts, check remaining user slots and GPU count first, and require main and batch COMPLETED/0:0 plus data verification. The planned peak is two concurrent jobs and two GPUs, within the account ceiling of three jobs and four GPUs.

|Job|Order and size|Time limit|Projected h at 25% / 100%|
|---|---|---:|---:|
|opt1-s1-screen|Mechanism 120 × 3 variants × 4 cells, then 32 TR Eduardo and 32 MTB interface pairs|05:00:00|1.01664 / 1.32456|
|opt1-s1-offline|MTB 128 × 2 prompts × 3 arms, then LT 96 × 2 at 199 and individual judge calls|05:00:00|1.03860 / 1.13383|
|opt1-s1-live|96 common sources × 2 RL tutors × 2 arms, 32 finals per trajectory, plus Cold|11:00:00|4.71756 / 6.09469|

1. Before the screen, resolve the missing stored comparisons and hard-family supply, complete the necessary human checks, freeze separate families and have readers lock acceptable mechanism moves. Run the mechanism and interface from the same precommitted controller, with no tuning between them. Use Q batches of 16 and up to 48 branches, and TR alongside Q for the interface. Keep the required TR weights ready for the interface during the longer Q section, with branch microbatches sized to fit. If the protocol needs a change between these blocks, stop the allocation. Never wait on the GPU for human review.
2. Release the screen GPU. Blindly adjudicate the completed decisions, apply the mechanism and interface stop rules and freeze the controller. Only after a separate release decision would the two natural jobs run in parallel. A scheduler dependency alone cannot establish scientific eligibility.
3. In the offline job front-load the short, low-utilization RM work. Keep both prompts on one prefix together, freeze batch width and padding, batch TR by 32 and run each RM on unpadded individual strings. Transition to Q for the long-window pass, using no more than four sequences per 199 batch. Release TR and the RMs before that prefill. The 199 phase reached 77,869 MiB in the measured interval, so do not co-load the judge during prefill. After long-context prefill and decoding, stage the judge while releasing the KV cache. Overlap the final Q handoff with the first 16-way judge batch, then use length-bucketed judge batches of 32 subject to memory checks. The judge alone at batch 16 peaked below the floor. Verify the new batch size against the frozen scoring procedure and VRAM target before relying on it. If the scores change or the floor cannot be sustained, stop the affected comparison.
4. In the live job keep Q and the active tutor resident. Pack independent histories by depth, at most 16 turns per group with the measured 90,000-token microbatch budget. Use separate RNG and histories per arm. Use six assessment cells per group, 16 draws each, 48-draw post microbatches with the production 131,072-input-token split and 96-draw Cold batches. Prepare the next tutor while draining the prior work or retain the student with its active inference cache across the handoff. Fix the student runtime before this transition. No CPU-only grading backlog should hold an allocation open.
5. Sample by driver UUID once per second. Use the previous 1,800 seconds of time-weighted core utilization and current VRAM. At minute 45 and thereafter check for underfilled batches, plan transitions before the 60-minute threshold, and schedule only useful queued work. If the job cannot sustain >50% rolling core use and ≥24,576 MiB once subject to the rule, checkpoint and exit incomplete before violation. No synthetic load. Validate each new model combination against peak VRAM. Sustained Stage 1 compliance remains untested. Projected prices use measured Stage 0 rates, with no claimed improvement from packing.

## 8. Fail-closed decision

|Gate|Finding|Disposition|
|---|---|---|
|LT deterministic and structured output|Four rows exact, 32/32 at both widths, five forced string closures|Pass for structure and visibility only|
|Independent LT population|Current learner/target partitions are disjoint, all-event graph is connected|Exploratory only|
|Human check and T3 calibration|No two-reader labels, bias or agreement|Pending, proxy suspended|
|MTB stored parity|256/256 decisions and 512/512 FP32 logits exact|Pass on identical bytes|
|MTB upstream behavior and supply|Blank stems dominate, batch-sensitive generations, only 40 clean hard families left|Independent Stage 1 panel blocked|
|Eduardo replay|6/8 available, two missing Q-as-tutor cells|Blocked|
|Time and compute|0.56306 actual hours, projected block hours fit, all-trigger search exceeds 1.30×|Time screen fits, search stays off|

### Scientific assessment

The cheapest rival has a real advantage here. The public threshold rule already gets 740 of 1,000 diagnoses right at 199, and the type foil increases F4 while losing 27 correct answers. A better T score can reflect imitation of the annotation policy. In Eduardo, feedback that elicits a new learner step can survive masking, but a final correction with no uptake cannot enter the student notes directly. Shorter or less frequently capped answers can also increase the hit rate. An intervention needs evidence of independent uptake under matched conditions, with cap and malformed rates reported alongside raw transfer. A natural quote or an RM win alone is insufficient.

**STAGE0_BLOCKED.** Do not replace the missing Q tutor with the Q student or count matched subsets as extra cells. Reproducing those cells requires the original seal and graded attempts, or an explicitly redesigned fresh-baseline comparison. A clean hard panel requires new independent material or a revised exploratory claim. Family reuse cannot make up the shortfall. The audit detects prompt access, parsing and reproducibility failures. It supplies no positive evidence that a learner independently mastered a prerequisite or that revising credit improves masked transfer.
