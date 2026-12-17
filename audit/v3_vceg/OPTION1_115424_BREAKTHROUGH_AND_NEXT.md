# 115424 · What survived the transfer test

**[实测统计] Keep the coaching result as exploratory. Stop PERFORM.** The [frozen decision](OPTION1_115316_AUTOPSY_AND_PIVOT.md) required P to beat both rivals by ≥39 hits. It lost to C by 51, missed by 90 against the observed leader, had 37 more valid errors and six fewer majority passes. The actual gate stopped. [假设/待验证] The most useful next test is whether **a relevant question about a possible mistake adds value over equally adaptive coaching without that information**. No 14B or learner-execution claim survives on its own.

## 1 · Reconstructed result

[实测统计] Read-only CLUSTER `option1-runs/check_live_eduardo/`. Joined `public/panel.json`, 120 scored entries of `guides.json` (four other checks), 360 dialogue and 120 transfer checkpoints, 20 groups, sealed grading fields for audit only, `summary/{gate,guide,verified,gpu,cost,families}.json`, accounting and 1 Hz telemetry. Recounted stored grades, matched all 1,160 decision guide hashes to arm assignment and verified draw coordinates, seeds and padded widths across arms. The saved verifier reports 5,760 native regrades and 38 greedy controls. [未运行] No new generation or grading run.

|[实测统计] TutorRL-7B, order N / P / C|Hits / 1,920|≥9 of 16|Valid wrong|Malformed|800 cap|Tutor turns|Student tokens|
|---|---:|---:|---:|---:|---:|---:|---:|
|Native N|1,054 (54.90%)|62|414|452|460|372|54,215|
|Guide + PERFORM P|1,126 (58.65%)|68|414|380|385|387|61,606|
|Guide + COACH C|1,177 (61.30%)|74|377|366|379|401|65,070|

[实测统计] Native masked near-transfer, mean hit rate over all draws. A majority requires nine. Fourteen sources scored zero everywhere. No same-test, fresh Cold or Eduardo-4b continuation. [实测统计] Replayed [metrics.py](../../option1/check_live_code/metrics.py) with panel order, seed 42, 10,000 paired percentile resamples, then 20 blocks of six. Rows below show movement by draw **and** uncertainty by source. [实测统计] [Live seeds](../../option1/check_live_code/protocol.py) hash entire request batches. A single live history per arm and source leaves trajectory randomness in these contrasts.

|[实测统计] Δ|Hits / pp|Source 95% pp|Block 95% pp|Better / tie / worse|Gross source gains / losses|Majority gains / losses|
|---|---:|---:|---:|---:|---:|---:|
|C−N|+123 / +6.41|+0.83…+11.98|+1.67…+11.09|39 / 56 / 25|222 / 99|17 / 5|
|P−N|+72 / +3.75|−0.78…+8.33|−0.52…+8.02|33 / 62 / 25|163 / 91|11 / 5|
|C−P|+51 / +2.66|−1.93…+7.40|−2.50…+7.71|34 / 61 / 25|154 / 103|12 / 6|

[实测统计] The brief gave +12.03 and −1.88…+7.34. Replay yields [16,230] and [−37,142] hits, a one-hit endpoint discrepancy. The saved P−C interval is [−142,37]. Same decision. Top five C−N gains sum to 74, top ten to 129. Post-selection intervals are descriptive.

|[实测统计] Matched 1,920, destination H hit / W valid wrong / M malformed|From H → H/W/M|From W → H/W/M|From M → H/W/M|
|---|---:|---:|---:|
|N→C|898 / 81 / 75|158 / 200 / 56|121 / 96 / 235|
|N→P|913 / 88 / 53|110 / 228 / 76|103 / 98 / 251|
|P→C|972 / 77 / 77|136 / 214 / 64|69 / 86 / 225|

[实测统计] **Two different decompositions matter.** C−N removes 86 M and 37 W in the margins. Direct net hits are **+46 from M and +77 from W**, with 40 net M→W. All malformed draws reached 800, yet 8/5/13 capped N/P/C draws were formatted. Among 1,320 pairs both finishing below 800, C gains 157 and loses 79. C−P is **+59 from W and −8 from M**, plus 22 net M→W. [假设/待验证] Completion matters. Calling 86 hits “format rescues” misreads the flows. Conditioning on completion or aligning random draws cannot identify a causal mediation share.

## 2 · Whose guidance?

|[实测统计] Matched sources|n|Hits N / P / C|Malformed N / P / C|C−N / C−P hits|
|---|---:|---:|---:|---:|
|No replacement|27|194 / 238 / 239|129 / 95 / 89|+45 / +1|
|One replaced|24|256 / 236 / 256|44 / 47 / 59|0 / +20|
|Two replaced|23|248 / 260 / 242|47 / 55 / 49|−6 / −18|
|All replaced|46|356 / 392 / 440|232 / 183 / 169|+84 / +48|
|Solve/challenge disagree|42|397 / 392 / 412|132 / 104 / 86|+15 / +20|
|No disagreement flag|78|657 / 734 / 765|320 / 276 / 280|+108 / +31|
|Unresolved|115|1,003 / 1,070 / 1,116|436 / 364 / 348|+113 / +46|
|No issues|5|51 / 56 / 61|16 / 16 / 18|+10 / +5|
|Historical Cold <9|59|227 / 254 / 299|394 / 339 / 334|+72 / +45|
|Historical Cold ≥9|61|827 / 872 / 878|58 / 41 / 32|+51 / +6|

[实测统计] Independent splits overlap. Historical transfer from `outputs/eduardo/Qwen2.5-7B-Instruct/cold*/cell-rates.json` is diagnostic only. Among Cold failures N/P/C pass 11/12/18. Among Cold passers 10/5/5 regress. [实测统计] All 208 replaced slots out of 360 match the [public router](../../option1/check_live_code/guide_logic.py). All 46 full replacements match it verbatim, spanning ten texts, including ten uses of the default. **The 46 sources with zero surviving 14B wording contributes 84/123 (68%) of C−N and 48/51 (94%) of C−P**. The 74 retaining any wording contribute +39 and +3. Partial replacement alone contributes −6 and +2.

[实测统计] The router uses 11 ordered topic regexes plus a default. The Qwen3-14B non-thinking solve/challenge/distill path checks three distinct English questions, safe openers, ≥4 words each, restricted punctuation, no numeric or solution language, candidate-word exclusion and ≤96 tokens. Failed proposals get whole-slot salvage, over three questions lose all slots. Only one distillation was unfinished. Original strings were stripped, so a rejection histogram by exact cause is unrecoverable. Of 240 upstream checks 121 verified a narrow arithmetic statement, 109 were unsupported, six refuted, four inapplicable. Every replacement flags unresolved, 25 solely for the guide flag. Another 22 of 27 unreplaced guides had upstream issues including disagreements, gaps or incomplete work. No-flag agreement need not mean correctness. “Unresolved” never vetoed serving the note.

[假设/待验证] Full replacement remains selected by the generator and filter. Native hit rates differ sharply across strata. Topic cues, private-note framing, attention, chance and interactions are inseparable here. No evidence identifies the value of retained 14B words or synergy. Even no replacement can include cleaned wording.

## 3 · Teaching audit

|[实测统计] Common bins defined by N, never reassign a source|n|Hits N / P / C|C−N / C−P|
|---|---:|---:|---:|
|1–2 tutor turns|25|241 / 268 / 291|+50 / +23|
|3|63|567 / 600 / 617|+50 / +17|
|4+|32|246 / 258 / 269|+23 / +11|
|Student tokens <300|42|497 / 488 / 505|+8 / +17|
|300–599|48|480 / 525 / 561|+81 / +36|
|600+|30|77 / 113 / 111|+34 / −2|

[实测统计] C uses fewer/equal/more tutor turns than N on 24/49/47 sources, yielding +49/+64/+10. Against P the corresponding 28/54/38 yield +15/+53/−17. Tutor tokens N/P/C total 91,224/86,326/87,897. C produces longer student histories yet 29,900 fewer transfer output tokens than N. P and C each hit one live context limit (113 and 497, retained). [假设/待验证] “Just more turns” fits poorly. Length is treatment-dependent.

[实测统计] [COACH](../../option1/check_live_code/protocol.py) leaves check timing optional. PERFORM requests an early test, a bounded retry and fading. It cannot enforce execution. Tutor turns containing check/test/verify/substitut*/plug* number 82/137/106, corresponding student replies 68/79/80 out of 252/268/282. [假设/待验证] More test language need not elicit more usable work. Premature commitment is plausible. The 51-hit gap cannot establish P harm or the value of independent checking.

[实测统计] [Review](../../option1/check_live_code/review.py) matches the **source** answer anywhere plus a finality marker anywhere in the same tutor turn. N/P/C mentions 139/136/143 (37.4/35.1/35.7% per turn), flags 34/48/39 (9.1/12.4/9.7%). In 27/43/35 flagged turns an earlier student message already contained that literal. Restrict to a literal within 40 characters after a marker, absent from stem and earlier student text, and 5/3/2 remain. C still adds 63 over N on the 70 sources unflagged in both, and 70 over P on 59 such sources. These selected slices are sensitivity checks. Key and guide-copy detectors found zero. [样本错例核查] C nevertheless supplies 96 on carriage problem 398 turn 3 and 64 on sequence 417 turn 4, both 0/16. [未运行] Blind packet of 48 prefixes pending. No certified zero handover.

|---|---:|---:|---|
|153 · retained ellipse focal sum|3/3/3|0/15/16|N ends at 2√5 and all 16 finals truncate. C learner derives a right angle, C asks why 90° helped. All C finals give 6.|
|452 · partial, projection sign|2/3/2|0/1/16|C learner gives −3 before confirmation. P computes −3 then announces +3 as magnitude. N boxes −1 sixteen times, P gives +4 fifteen times, C gives −4 sixteen times.|
|123 · partial, hours versus days|4/3/3|0/0/15|C introduces a 24-hour day, then endorses 14 instead of 19. N/P endorse 16. C gets variant 34 fifteen times. A transfer win coexists with false praise.|
|242 · full default, substitute into original condition|3/3/3|2/8/16|C asks for interval signs. Learner recovers −1 and 4. P endorses [3,4], missing union coverage. C gives −13 throughout.|
|57 · partial, chord through center|3/4/4|16/15/3|P exploits a+b=1. C takes a distance detour and praises √6−1 instead of 4. C has 13 malformed versus one P.|
|440 · partial, scalar versus vector|3/2/3|16/0/0|N preserves signed scalar. C asks for magnitude. Both guided arms return vector expressions on all finals. Opposite to 452.|
|333 · full default, substitution|4/3/4|15/7/1|All student paths reach 8 on the source. N/P/C have 1/9/15 malformed on the integral variant.|

## 4 · Reviewer boundary after primary-source retrieval

- [文献核验] Jakub Macina, Manu Kapur and Mrinmaya Sachan, [The Assistance Dilemma: Learning to Teach via Multi-Turn Reinforcement Learning](https://arxiv.org/abs/2610.06446), 2026 preprint. Masking preserves student writing. Their ablations separate transfer from factuality and handover safeguards.
- [文献核验] Woojin Lee, Yoonkyu Woo, Jinah Kim, Hyeok-Min Gwon and Jin-Xia Huang, [MisconceptDialogue: Evaluation Criteria Shape Measured Success in LLM Math Tutoring](https://aclanthology.org/2026.aacl-long.112.pdf#page=19), IJCNLP–AACL 2026 Main, Table 15. Even emphasized wrong same-type versus gold diagnoses gave 82.1% versus 81.7% remediation, CI spanning zero. A cue needs a relevance control.
- [文献核验] Gihyeon Choi and Harksoo Kim, [Interactive and Scalable Evaluation of LLM Math Tutoring via Simulated Teacher-Student Dialogues](https://aclanthology.org/2026.findings-aacl.166.pdf), IJCNLP–AACL 2026 Findings §3.3. Hint-only solvability tests overinformative feedback beyond answer strings.
- [文献核验] Zechen Li, Qiannan Zhu, Mei Wang, Jia Li and Hua Huang, [Planning-Guided Tutoring with Assessment-Driven Memory for Pedagogical LLM Tutors](https://aclanthology.org/2026.acl-long.325/), ACL 2026 Main. Solution-derived planning and adaptive memory already exist.

[假设/待验证] **Defensible now** — one frozen tutoring package showed higher masked simulated transfer than native on one fresh panel. The preregistered learner-execution thesis failed. The stop rule stands. Its attribution to stronger mathematics goes beyond the design. A longer prompt winning here is thin ACL Main evidence. The research question is when a *relevant, answer-free premise check* improves subsequent independent reasoning under discretionary timing. Require evidence of actual correction, preserved correct work and transfer across tutors. Require a history-removal control before claiming long-horizon dependence. No classroom effect.

## 5 · One overnight decision, subject to approval


**[未运行] Primary test.** Use frozen TutorRL-7B and all public turns. N native. B COACH only, removing the private-note reference. U identical GUIDANCE+COACH with the same universal three-question default on every problem. R identical wrapper with the existing topic router on every problem, no model preparation. C exact 115424 14B pipeline. S the same public solve, challenge, distill, filter and token caps using Qwen2.5-7B-Instruct. R is the sole nominated candidate. Freeze without editing templates after seeing examples. Score all sources including default matches. Record routing coverage, note length and rejection reasons. Share identical rendered requests with correct per-owner provenance.

[未运行] B−N tests framing, U−B the added note package, R−U routed versus universal questions, C−R the delivered preparation pipeline, C−S model substitution including family effects. Reproduce C−N independently. R−U also changes wording and length. A matched shuffled-topic control and crossed framing design are necessary before claiming semantic specificity or synergy. If only C wins, require a subsequent matched trial of TR privately seeing a **public-stem-only 14B generated solution**, 14B directly tutoring, C, S and R, with common student, cost and disclosure audit. Never supply a gold solution. [未运行] Those two expensive controls remain untested tonight. No size superiority, equivalence or distillation claim.

[实测统计] Frozen [split](../../option1/check_live_code/split_utils.py) leaves 270 candidates before duplicate removal, 247 after, **127** outside 115424. [未运行] Recheck newer exclusions and cross-side families in isolation. Hash-order 120 fresh sources with seed 42 and a new fixed purpose `route-replication`, no Cold or outcome selection. Block below 120. This spends nearly all untouched families. Keep 115424 exploratory forever. Lock 20 groups of six, learner runtime 4.51.3, matched draw slots, masks, cap 800, grading and all 16 draws. Counterbalance arm order, freeze batching rules and log actual live seeds, repeat parity and sentinel checks, isolate variants and keys. Replace fixed old roster/count assumptions in a future approved implementation before launch. No interim arm selection.

**[假设/待验证] One array submission, 15 independent one-H100 elements, concurrency three, 55 min hard each on gpu/gpu_queue.** 13.75 H100-h maximum, 1.588 h left, 0 CA. Five scheduling rounds at full concurrency take ≤4 h 35 min of execution. One submission still incurs 15 dispatches. Queue, implementation and review time cannot be promised. Confirm site array policy before launch. This trades dispatches for a hard end before the 60-minute threshold without hiding teardown.

|[未运行] Fixed elements|Exact work|[假设/待验证] Budget basis|
|---|---|---|
|10 paired TR shards|12 sources each × N/B/U/R/C, first six also S. 660 dialogues, 10,560 transfer draws.|66 × (4,491/360 + 16 × 7,110/5,760) ≈2,127 s each. Reserve 600 s for prep/parity and 573 s for batching tails and exit.|
|3 Eduardo-4b shards|12 each from a prehashed 36 of the same sources × N/B/R. 108 dialogues, 1,728 draws. Same isolated student.|Cost prior（归档引用） 36 × (35.15 + 16 × 1.30) ≈2,014 s. Directional only.|
|1 MathTutorBench|64 clean regular + 32 clean hard families, both instructions × TR N/B/U/R and matched rewrite, 960 replies. Use dialogue for blank stems. Fixed padding. Unclamped BF16 strict win over teacher by S/SH/P/PH, LREC separately.|[Stage 0 projection](../../option1/summary/projection.json) 1,099 s for 768, scaled ≈1,374 s.|
|1 LongTutor|96 reserved learners, window 100, Q JSON-fixed strong/U/R, 288 joint outputs. Localize the probes from public target concepts only. Identical visible history, no inferred ownership. Same-window rule and type foil scored on CPU.|Stage 0 batches（归档引用） ~7.55 s/output → ~2,174 s. Report T1 EM, T2 accuracy and fixed four-label macro-F1, T3 blinded. No 199-window extrapolation.|

[未运行] Preflight each workload against worst widths and measured throughput. Log 1 Hz through termination, require ≥4 GiB headroom, forecast every group, checkpoint before unsafe work, stop computation by minute 52, flush and synchronize worker exit before minute 55. Require zero work and release breaches, no automatic retry, padding workload or partial-panel pass. Merge on CPU only after sealing all outputs. A cost miss is incomplete evidence.

**[未运行] Decision fixed before unblinding.** On 120 TR sources require R ≥39 hits over **each** N/B/U, positive lower paired 95% source and block bounds for R−N, fewer valid errors than N, ≤19 extra malformed and no majority loss versus N. Require a positive R−U lower source bound to advance routing. Use the same 10,000 paired resamples. Report C and S regardless, with C−S on its matched 60. Separate the replication endpoint C−N from candidate selection. A material R deficit to C (≥39 hits) blocks replacing C. [假设/待验证] Observed C−N paired SD .310 implies ~7.9 pp for 80% power at two-sided .05 on 120 under similar variance. Small nulls cannot establish parity.

[未运行] Advance the three-benchmark thesis only if E R beats N and B by ≥12/576 hits each, MTB R improves equal-cell mean ≥3 pp over the best control mean with neither hard cell down and no LREC reversal, and LT preserves T1 EM and beats the strongest matched T2 control on each metric. Blind 24 presampled pairs per benchmark for uptake, unsolicited solutions and false praise. Require positive LT T3 preference balance and no added severe harm. Hold while unread. Zero key/copy flags required. Otherwise stop scaling and publish the component limits internally. A coaching-only win stays an engineering result. [未运行] Full same/Cold, second live seeds, history ablation, faithful LongTutor memory rivals, both windows and official judging remain prerequisites for broader claims. No paid evaluation authorized.

[实测统计] Integrity baseline excluding this new report comprises 33,338 permitted entries, aggregate SHA-256 `3df1317cec59259545691d50755d8c37afcf3a43f6faa6c0f059f69a510dade0`. Protected directories excluded, 31 restricted entries metadata-only. [未运行] No implementation, submission or paid evaluation in this audit.
