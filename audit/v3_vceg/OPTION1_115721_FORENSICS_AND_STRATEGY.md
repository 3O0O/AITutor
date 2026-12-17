# 115721 · When does another tutor move help?

**[实测统计] STOP_SCALING stands.** The nominated router failed every panel gate. The striking MathTutorBench score increase is real under the two scorers. The blind comparison cannot establish better teaching over native. The new live panel did not replicate the earlier effect at comparable magnitude. [假设/待验证] **Retire static guide selection as the main method. Test whether a tutor can predict the marginal value of intervening at a particular learner state.** Fund one disjoint test of that proposition before adapter training or another benchmark sweep.

## 1 · What was actually run

[实测统计] Read the two offline and two live blind packets before mappings. Locked the MTB side decisions first. TR and E blind packets were remote. [样本错例核查] All qualitative findings are model audits. They cannot satisfy the pending independent reader gates.

## 2 · The lost replication

[实测统计] TR results（归档引用）. N native, B COACH alone, U universal three questions, R topic-routed questions, C filtered Qwen3-14B, S filtered Qwen2.5-7B-Instruct. U/R/C/S share GUIDANCE and COACH. Masked transfer is mean hit rate over all 16 attempts, including failures. Majority requires ≥9. W denotes formatted wrong and M malformed here.

|[实测统计] TutorRL-7B|Hits / draws|Majority|W / M|Tutor turns|Learner tokens|
|---|---:|---:|---:|---:|---:|
|115424 N|1,054 / 1,920|62|414 / 452|372|54,215|
|115424 C|1,177 / 1,920|74|377 / 366|401|65,070|
|115721 N|1,241 / 1,920|80|350 / 329|386|59,756|
|B|1,248 / 1,920|79|365 / 307|418|63,643|
|U|1,268 / 1,920|81|375 / 277|386|57,082|
|R|1,247 / 1,920|80|375 / 298|406|56,358|
|C|1,254 / 1,920|79|369 / 297|390|52,826|
|S, first 60|672 / 960|43|146 / 142|195|29,229|

[实测统计] **Difficulty shifted. The treatment pattern also changed.** Historical Cold transfer from `outputs/eduardo/Qwen2.5-7B-Instruct/cold*/cell-rates.json` rose from 1,019 to 1,189 hits. Diagnostic only, never a selection input.

|[实测统计] Historical Cold hits|Old / new n|Old N → C hits|New N → C hits|
|---|---:|---:|---:|
|0|21 / 17|24 → 8|1 → 1|
|1–8|38 / 25|203 → 291|142 → 112|
|9–15|31 / 42|357 → 421|532 → 574|
|16|30 / 36|470 → 457|566 → 567|

[实测统计] Reweighting each panel's four within-bin C−N rates to the common 240-source mix gives **+6.23 vs −0.02 pp**. The 1–8 bin swung from +88 to −30 hits. Raw C−N moved from +6.41 to +0.68 pp [−2.97,+4.01]. Gross source gains/losses moved from +222/−99 to +112/−99. Largest single gain fell from 16 to eight. On the new panel C saves 32 M but adds 19 W. Matched direct flows into versus out of hits are W 99−76 and M 50−60. Forty-two net M→W complete the accounting. Every M reaches 800 tokens. R saves 31 M but adds 25 W. U saves 52 but adds 25. R−U is −21 hits, −1.09 pp [−4.90,+2.66].

[实测统计] Pooled N 2,295 and C 2,431 of 3,840, **+3.54 pp**. Replayed paired percentile intervals, Python Random(42), 10,000 resamples in saved order, nearest ranks 250/9750. Pooled [+0.21,+6.74] pp, six-source blocks [+0.42,+6.64]. Independent within-panel resampling gives old minus new [−0.73,+12.40]. These endpoints differ slightly from the brief. [假设/待验证] A positive exploratory average remains plausible. Neither a stable effect nor a statistically established regime change follows. The first result was selected after P failed. Same prompts can produce different live samples under batch-dependent seeds. One live trajectory with 16 endings cannot identify tutor variance.

|[实测统计] Slots replaced|115424 C n / ΔN hits|115721 C n / ΔN|115721 S n / ΔN|
|---|---:|---:|---:|
|0|27 / +45|17 / −4|7 / +2|
|1|24 / 0|18 / +6|15 / +25|
|2|23 / −6|27 / −17|16 / −3|
|3|46 / +84|58 / +28|22 / +8|

[实测统计] Full fallback C−N fell from +11.41 to +3.02 pp on selected subsets. Retaining any C wording went from +39 to −15 hits. The new router differs from U on 95/120. All 58 full C replacements share R's exact trajectory. Identical requests are deduplicated by [design](../../option1/disentangle_live_code/dialogue.py). These ties provide no evidence of independent reproducibility. C changes only seven net hits versus R on the other 62. Unresolved C notes 115→114, disagreements 42→37. Of 246 rejected C slots, 220 were numeric/punctuation, 24 forbidden words, two missing. [Guide filtering](../../option1/disentangle_live_code/guide_logic.py) confounds mathematical quality with allowed English surface form. [样本错例核查] Old 452's sign cue coincided with −3 instead of −1 and 0→16 hits. New 35's sum constraint supported 255 total and five envelopes, 8→16. On 21 a specific sine-law note still yielded nine M and 15→4 hits despite the learner reaching 2. Neither specificity nor solving the source guarantees usable subsequent reasoning.

### S deserves a control, not a promotion

[实测统计] Matched N/B/U/R/C/S hits **640/635/645/641/644/672**. S−N +3.33 pp [−1.35,+7.92], 16 improved, 33 tied, 11 declined, +67/−35 gross. S−C +2.92 pp [−1.25,+7.40] by the saved reversed C−S interval. S−U +2.81 [−1.98,+8.13]. S−N saves 28 M and four W, adds one majority passer. Only +5 hits on the 34 sources with no M in either arm. Its top three gains against C account for 27 of 28 net hits. On Cold <9, S adds **two** hits over N, on Cold ≥9 it adds 30.

[实测统计] S differs from R on **38/60**. All 22 identical notes share trajectories. Thirteen S and C notes coincide. All S notes are unresolved, 113 rejections（归档引用） include 80 numeric/punctuation. S is prepared by the resident **student** model before the dialogue. Backbone, tokenizer, runtime, samples and filtering differ from C. No student-alignment effect is identified. [未运行] A crossed guide-author × student-family test with matched retention and length would be necessary to claim one.

- [样本错例核查] **454** S kept a binary-position question. TR suggested converting binary 100 to base three, learner obtained 981, transfer 16 versus C 7 and N 12. This is a useful mathematical cue and potentially excessive help.
- [样本错例核查] **499** “Is it possible that the function is not odd?” led to testing f(−x), 16 versus N 9. B and U also scored 16. **294** S retained only “What plausible competing mistake could there be?” yet gained seven hits. **419** S=C=R, praised a telescoping answer of 0 instead of 1, scored 1 versus N 10.
- [样本错例核查] **460** both C and S learners obtained 3392 on Horner's rule. S transferred 16/16. C gave −2174 seven times and 580 three times, only six hits. [假设/待验证] Test the *effect of the learner's resulting work* before attributing a win to the guide author.

### Eduardo-4b · continuation risk

[实测统计] E panel（归档引用）, 36 sources including 27 historical Cold passers. Native 439/576 versus **408** for TR native on these same sources. E N/B/R hit 439/411/435, majorities 28/27/29, W 74/70/63 and M 63/95/78. B−N −4.86 pp [−13.54,+3.30], R−N −0.69 [−5.56,+4.17]. B lost 27 net direct hits to M and one to W. N/B/R took 157/194/201 teacher turns, 31,491/41,632/44,944 learner tokens, 13/20/28 student caps. R hit four turn limits plus one context limit. Where B added >200 learner tokens (14 sources), B−N was −36 hits with +39 M. Elsewhere +8 hits. Post-treatment split.

[样本错例核查] **416** E-R's learner reached 110 twice. At tutor move four a new box task entered the masked learner history through subsequent student replies. They alternated 108, 54 and 110. N/B/R took 4/6/11 moves and hit 15/1/9. The 54 belongs to the *new* task. Scoring it as an incorrect revision of 110 would itself be a mistake. **456** B introduced a new quadratic on move six and reached 11 moves, 4,357 student tokens, ten M and 3 hits versus N 14. **152** goes the other way, B 16 versus N 3. [假设/待验证] Unnecessary practice can compete with relevant memory and the final budget. Difficulty also drives persistence. A same-prefix intervention is needed to separate them.

## 3 · Why the offline results diverge

**[实测统计] MathTutorBench（归档引用）**. Strict wins over teacher, 64 regular + 32 hard families, two instructions. Native BF16 / LREC FP32. Cell order S, SH, P, PH.

|[实测统计] Arm|Native wins|LREC wins|Equal-cell means %|Mean generated tokens|>2 sentences*|
|---|---|---|---|---:|---:|
|W rewrite|26/8/38/11|22/10/32/13|39.84 / 39.06|32.3|44|
|N|28/8/44/15|32/11/38/13|46.09 / 46.09|33.5|67|
|B|44/16/41/14|36/13/33/12|56.64 / 46.48|45.3|108|
|U|44/20/47/22|37/18/39/23|68.36 / 61.72|52.3|115|
|R|43/21/47/22|38/19/37/23|68.75 / 62.11|52.2|116|

[实测统计] *Punctuation proxy counts sentence endings followed by whitespace/end. All 18 B empties and R's one empty are the literal stop string `Teacher:` before [visible text extraction](../../option1/disentangle_code/mtb.py). The R copy alarm is P/1148. It reproduced all three ratio probes after “4” was offered as the part in a percent question. No answer-key flags. Only 86 prefixes have a screenable numeric reference.

[实测统计] R−N +22.66/+16.02 pp, R−U **+0.39/+0.39**, respective R−U intervals [−2.34,+3.13] and [−2.73,+3.52]. U and R share 134 requests and 135 identical replies. Same original weights within each slice (hard ×2). Blank separate stems (106) give R−N +30.95/+22.62, nonblank (86) +6.82/+3.41. Longer R replies (158) give +28.50/+20.56, equal or shorter (34) −7.14/−7.14. Within ten tokens (49), +6.06/+4.55. On 174 mutually nonempty B/R pairs, R−B shrinks to +6.44/+9.44. Counting only nonempty wins with ≤2 estimated sentences, retaining every denominator, reverses N vs R to 31.64/32.03 vs 21.88/21.09%. This last sensitivity is **unofficial**. Length and missing context are entangled with difficulty and response choice.

[样本错例核查] Blind packet（归档引用） is **R vs U**, 16 identical. Locked first side on 4/5/6 and second on 16/20/22, ties elsewhere → R 3, U 3, 18 ties. Both praised 163−156=13 in case 15. To inspect the actual gain, randomly selected 12 of 26 N double-loss→R double-win prefixes (sorted keys, Python Random(721), then random side order). Locked masked-side preferences before decoding, R 4, N 3, tie/unclear 5. Selected, sometimes repeated contexts, model review only. S/415 R correctly adds the $400 shortfall N endorsed subtracting. SH/302 R pushes option B without visible options. PH/290 R asks another math question after “yes please bye thx i learned”. [假设/待验证] Mixed real repairs and evaluator sensitivity. Neither “all style” nor an educational gain of 22.66 pp is supported.

**[实测统计] LongTutor（归档引用）**. All three generated arms scored 11/288 T1 EM (IE/MR/HC 9/0/2), zero on 45 queries citing older-only items. Of 94 English gold `Unknown` answers, strong/U/R returned exactly `未知` 39/37/36 times. R also returned it on 38 other references. Strict EM understates equivalence, while missing evidence remains real. No semantic rescore.

|[实测统计] T2, 96 learners × last 100|Correct / F4|Gold recalled by class, conceptual / procedural / recall / transfer|
|---|---:|---:|
|Rule|81 / .6424|11/56/14/0|
|Type foil|80 / .6888|11/54/14/1|
|JSON-fixed strong|68 / .4868|7/49/12/0|
|U|60 / .3934|7/47/6/0|
|R|59 / .3923|7/46/6/0|
|Denominators|96|11/56/23/6|

[实测统计] R broke 23 rule wins and rescued one rule error. Against strong it broke 16 and rescued seven. U/R agreed on 85 labels. No generator predicted transfer. On 69 targets without image markers, R still trailed the rule 47–59. [LT code](../../option1/disentangle_code/lt.py) routes on target concepts and appends English teaching prompts to joint memory, diagnosis and teaching generation. It maps diagnosis to strategy and supplies no new historical evidence. [样本错例核查] Q1516 gets R “recall failure” despite nine related attempts, 100% accuracy and zero-day lag. Blind T3 pair 1's strong response invents a cake task for [1072], actually integer partitions. Pair 2 both assume unseen geometry. [未运行] T3 remains on hold. No RegulaTutor comparison ran here. [假设/待验证] Separate historical computation from learner-facing language. A question about a possible misconception cannot certify its diagnosis.

## 4 · Research check before choosing a method

- [文献核验] Jakub Macina, Manu Kapur, Mrinmaya Sachan, [The Assistance Dilemma: Learning to Teach via Multi-Turn Reinforcement Learning](https://arxiv.org/abs/2610.06446), 2026 preprint. Eduardo already optimizes teacher-masked near-transfer with correctness and handover gates. Rollout success alone is inadequate.
- [文献核验] Jian Zhong, Meiping Wang, Zeyu Liu, Rongduo Han, Shunye Tang, Pingchuan Cao, Guohuan Xie, Houlin Wei, Ziyang Wu, Tianyu Lin, Xudong Li, Huihui Yuan, Jianhong Lv, Wei Wang, Haining Zhang, [TutorForge: Learning to Assist, Not to Tell—A Self-Calibrating Multi-Turn Tutor for the Assistance Dilemma](https://arxiv.org/abs/2612.24061), 2026 preprint. Ownership, fading, stall support and disclosure gates already coexist. [Eq. 7](https://arxiv.org/pdf/2612.24061#page=4) shares a trajectory advantage.
- [文献核验] Xin Shi, Chao Zhang, Yifan Zhu, Xueqiao Zhang, Yawei Luo, [Beyond Pedagogical Principles: Multi-Horizon Preference Optimization for Efficient Socratic Tutoring](https://aclanthology.org/2026.acl-long.518/), ACL 2026 Main. Teacher candidate preferences already combine local pedagogy and Monte Carlo continuation quality.
- [文献核验] Haoyu Peter Wang, Yuxin Chen, Liang Luo, Buyun Zhang, Ellie Dingqiao Wen, Pan Li, [Implicit Turn-Wise Policy Optimization for Proactive User-LLM Interaction](https://proceedings.mlr.press/v306/wang26x.html), ICML 2026 Main. Sparse outcomes can supply local process signals across math, writing and medical interactions. Yunxiang Li, Xixin Wu, Helen M. Meng, [When and How Should an Agent Clarify? CIGAsk: Teaching LLMs to Clarify via Counterfactual Information Gain](https://aclanthology.org/2026.findings-emnlp.314/), EMNLP 2026 Findings, measures the value of a reply by withholding it. Gold-answer likelihood can reward copying.
- [文献核验] Lang Feng, Zhenghai Xue, Tingcong Liu, Bo An, [Group-in-Group Policy Optimization for LLM Agent Training](https://proceedings.neurips.cc/paper_files/paper/2025/file/420c9f777c0b4f78d515e53cf74d58b2-Paper-Conference.pdf#page=8), NeurIPS 2025 Main. Same-state comparisons improve 7B ALFWorld success from 77.6 to 90.2 in Table 1. Amrith Setlur, Nived Rajaraman, Sergey Levine, Aviral Kumar, [Scaling Test-Time Compute Without Verification or RL is Suboptimal](https://proceedings.mlr.press/v267/setlur25a.html), ICML 2025 Main. Verification helps under specified reward and trace conditions. Neither experiment measures tutoring transfer.
- [文献核验] Pengchao Zheng, Xinan Wang, Ziyi Wei, Haoran Liu, Lei Wei, Jiajun Niu, Bohan Guo, Han Wu, [ProgMem: Programmatic Belief-State Memory for Long-Horizon Conversational Agents](https://aclanthology.org/2026.findings-aacl.120.pdf), IJCNLP–AACL 2026 Findings. Evidence-checked memory programs support temporal updates. Yonggang Li, Boqian Han, Rui Sheng, Yushi Sun, Zixin Chen, [RegulaTutor: A Theory-Informed Framework for Long-Term Personalized Learning](https://arxiv.org/abs/2610.13399), 2026 preprint. Evidence-linked policies and PairRoute already cover staged diagnosis and refinement.
- [文献核验] Kangwen Zhao, Jianfeng Cai, Jinhua Zhu, Ruopei Sun, Dongyun Xue, Wengang Zhou, Li Li, Houqiang Li, [Bias Fitting to Mitigate Length Bias of Reward Model in RLHF](https://aclanthology.org/2026.acl-long.133/), ACL 2026 Main. Length bias can be nonlinear. This motivates controlled generation, without establishing bias in these two checkpoints.

## 5 · PI decision — learn the value of changing course

[假设/待验证] **Working title — When Should a Tutor Change Course? Learning from Paired Futures of the Same Learner.** A tutor should change its next move only when evidence from this learner predicts that the alternative will improve later unaided work. A fluent extra turn can replace a sound method with an irrelevant one. A correct source solution can still leave unusable notes. Static prompts change the distribution of whole dialogues without estimating either risk. The data reject the tested prompt policies as reliable winners. They do not prove a universal ceiling on prompting.

[假设/待验证] **One method, a learned comparison against the incumbent.** Freeze the deployable tutor. At the same public prefix h, produce its native draft n. Build a compact record of the active task, last learner claim, last conflicting or confirming observation, prior help and intervening task changes. Keep literal spans with source IDs, actor and time. Index outcome logs directly. Use deterministic checks where available, otherwise an independent source-only math critique with an explicit uncertain option. Uncertainty never becomes a finding of error. Preserve prior task boundaries. For 416 this means tagging the practice box as a separate task, then deciding whether to start it at all. For 419 it means checking the two boundary terms before praising the learner. No free-form graph extraction.

1. [未运行] Compare n with a **single targeted alternative** a from the same tutor. Request one discriminating check of a specific conflict, a bounded analogous substep on a stall, or recognition without a new exercise after demonstrated success. Also compare a legitimate close c after a complete, supported attempt. Suppress dismissal of open questions, unsolicited answers, invented givens and unsupported praise. Missing evidence permits clarification. Match decoding limits, enforce at most two sentences on MTB for all controlled arms, retain untouched native separately. Fall back to n on unsafe or unsupported changes. Record decisions on every dialogue, separately report eligibility, genuine alternatives, actual changes and misses.
2. [未运行] From an identical training prefix, run each possible future with its own learner continuation and the same frozen subsequent tutor policy. Pair random streams and assessment layouts. Score two unseen, independently verified siblings, one numerical and one requiring a changed constraint. Teacher text is masked. **Only the isolated training evaluator** sees sibling stems or keys. Let Y be the equal-weight fraction correct, counting caps as failures. Fit a small regularized value head to **Y(h,a)−Y(h,n)** and **Y(h,c)−Y(h,n)**. Use the same contrasts for malformed risk. Retain per-sibling outcomes. No learned reward from official reward models. Native resampling estimates stochastic dispersion. For action j in {a,c}, regress the observed paired difference on φ(h,j)−φ(h,n), including interactions of action with unresolved conflicts and task change indicators. Only available actions enter fitting. The head sees only pre-action evidence and draft features. It never sees realized continuations at decision time.
3. [未运行] Use frozen Qwen2.5-7B representations of prefix plus candidate, last-claim agreement, task switch, previous support, saturation and length features. Fit train-only 32-component projection and ridge on paired feature differences with state interactions. Freeze regularization by family-grouped training folds. Choose the largest safe predicted advantage ≥.03 with predicted malformed increase ≤.01, otherwise native. A single decision per dialogue in the pilot avoids sequential off-policy extrapolation. Compare against always intervene, length/turn-only, last exchange only, and an absolute-outcome head with identical features and training rows. Keep native sample two as a placebo, never pick the better native by its score.
4. [假设/待验证] **Novelty boundary.** Test whether same-prefix *relative* value predicts which intervention survives a change of condition better than absolute quality or response length. A win must survive a held-out tutor and removing earlier evidence must selectively hurt decisions needing it. This is a proposed distinction from MHPO, ITPO, TutorForge and Eduardo. If an ordinary stopping threshold or absolute critic matches it, abandon the algorithmic claim.

### Where the same decision can and cannot transfer

- [未运行] **EduardoRL** — TR and Eduardo-4b each ± frozen selector against native, B, U, R, C, S and equal-compute resampling. Report 494 valid sources as a previously studied public evaluation, plus a genuinely new independent set. Separate raw same/transfer ×16, fresh Cold-normalized gains, ≥9 majority, regressions, W/M, handover and compute. Multiple live seeds. Never shorten or edit an already graded history. A deployed close must be an allowed tutor action.
- [未运行] **MTB** — same selector on public prefix and competing next replies. No terminal shortcut for an active request. Full S/SH/P/PH, N/W/B/U/R, both tutors, equal-length and question-count controls, native BF16 and LREC separately. Compare R or the new winner directly to N in a new blind sample stratified by missing context and score reversals. Require better math and adherence, regardless of scorer gains. No learner transfer is observable here.
- [未运行] **LT** — apply the same preserve-versus-revise principle to an incumbent interpretation. T1 typed, window-bounded retrieval for IDs, timestamps, counts and absence. T2 anchor on the fixed rule. Propose one alternative from the closest applicable success and latest counterexample, including the type foil. Estimate whether conditioning on that evidence improves prediction of subsequent observed outcomes on independent chronological training histories, using only earlier events at each decision. No inferred learner method from a bit. T3 explicitly contrast the supported condition and invite the next step, withholding missing diagrams. Compare identical index with and without revision against strong, rule, foil and faithful RegulaTutor. At 100 and 199 report T1 EM plus semantic scoring, T2 accuracy/F4 and per-label harm on 1,000/611, T3 four official dimensions only with later authorization. [假设/待验证] Predictive history value is observational. It cannot identify the causal effect of teaching or uniquely determine a diagnosis. This requires a separately calibrated head. If only indexing helps, report an engineering result and drop the unified claim.

## 6 · Exact next decision within Stage 1

**[未运行] One proposed job `opt1-paired-futures`, one 80 GB H100, gpu/gpu_queue, 07:15:00 hard maximum (7.25 H100-h), 0 CA. No submission here.** The immediate question is whether a prespecified public-state policy can beat the best constant action on new families. No full RL or repeat on the seven remaining benchmark items.

**[未运行] CPU admission before requesting the GPU.** Freeze 240 independent source families, half word problems and half algebra, counting, geometry or number theory. Use training splits only. [实测统计] CLUSTER has GSM8K main and Socratic training parquet under `data/mathtutorbench/gsm8k`. They can represent the same problems. The Eduardo transfer directory inspected contains test data. [文献核验] [Hendrycks MATH training splits](https://huggingface.co/datasets/EleutherAI/hendrycks_math) exist. [未运行] Their availability locally and a clean set of 480 validated siblings are **not established**. Each family needs two independently checked variants with distinct answers from the source, executable reference solutions or independent reviewed derivations, no generated-label self-grading. Screen text, normalized quantities, solution structures and semantic near duplicates across all sides against all 500 Eduardo rows including variants, MTB contexts, LT, earlier panels and other partitions in an isolated split builder. Reserve all versions of a template family together. Prioritize disjointness over filling quotas. Block if quality, permissions or coverage fail. Preparation is real work outside the GPU estimate.

[未运行] Lock 144 fit and 96 untouched evaluation families balanced by domain, groups of six, fixed hash order. Freeze the policy, features, exclusions and decoder before evaluating. Tutor sees public problem and prefix only, never answer keys or sibling information. Split builders expose IDs only. Separate rollout and grading processes. Hash replay, 38 controls plus sampled width and teacher-mask sentinels. Keep the student pinned. No benchmark labels, previous checkpoint rewards, or generated variants from benchmark problems for fitting.

[未运行] TR first. Preassign the intervention after the first substantive learner turn on half and the second on half. Shared native start. Four potential futures **native, independent native, targeted alternative, eligible close**. Preserve the native result for unavailable branches, including early endings, with no selection on later outcomes. Eight finals per branch, four per sibling. At a close, generate an ordinary permitted ending and score the entire unedited history. Never drop learner messages or manufacture a stop marker for evaluation. At most **960 branch trajectories, 7,680 finals**. These are diagnostic draws, not official pass@16. Lock estimated choices before revealing evaluation scores. Compare complete paired outcomes by family, never oracle-select a branch. Include a second independent learner continuation on a fixed validation subset in a later replication before claiming stability.

|[实测统计] 115721 timing basis|[假设/待验证] Hard planning allowance|
|---|---:|
|TR live 5,116 s / 660 logical dialogues, post 13,362 s / 10,560 draws. Shared prompts lowered live cost.|960 × 10 s + 7,680 × 1.50 s = 21,120 s|
|E live 2,885 s / 108, post 3,553 s / 1,728. E is deferred.|Parity, source critique, features, fitting and sealing 3,000 s|
|[假设/待验证] New workload is unmeasured.|24,120 s projected (6.70 h) + 1,980 s reserve = 26,100 s|

[未运行] Use one resident TR/Q pair, Q as the fallible source critic without new model loads, batched features and CPU ridge, no 14B swap or reader wait. Start at ≤16 live and ≤48 finals with the existing token ceilings. Split by widest matched branch before generation. Reprice from excluded controls and first complete training blocks, retain ≥4 GiB free headroom. Preserve 115721 allocator, handoff and release safeguards. Log 1 Hz, forecast from minute 45. Require >50% trailing 30-minute core and ≥24,576 MiB after hour one through release, both breach counts zero. Checkpoint and exit before a projected breach, by minute 55 if unsafe, or before exceeding the allocation. No padding, partial-panel claims or automatic requeue.

**[未运行] GO only to replication.** Require ≥77/96 genuine decision opportunities, complete denominators, no key/copy breach. On 768 held-out finals require **≥31 extra hits over native**, ≥16 over the strongest fixed action including native two, positive lower 95% paired family bound versus native, positive point gains in both domains and on changed constraints, fewer W and ≤7 extra M. Require ≥16 hits over the better of length-only and absolute-value controls. Report a history-deletion control with the same estimator and only the last exchange. Require a positive full-history advantage on late decisions before a long-horizon claim. Report 10,000 paired resamples with control reselected and six-family block sensitivity. Require no added severe error or answer handover in 32 preselected blinded comparisons against native. Hold while unread. [假设/待验证] With paired SD .20, 96 families have roughly 80% power near 5.7 pp for a single two-sided .05 test. The joint screen is harder. A miss stops scaling, not proof of equivalence. If opportunity alone fails, reconsider decision timing before training. If only brevity wins, retain that control and end the credit-assignment story.

[假设/待验证] **Beyond the cap** request a separate **24 H100-h ceiling only on GO**. Price 120 new families × two tutors × two live seeds × two policies = 960 trajectories, plus 30,720 same/transfer draws and 3,840 fresh Cold draws. At TR/E live 10/30 s, post 1.35/2.15 s and Cold .60 s, that is 75,264 s (20.91 h), leaving 3.09 h for overhead. Reprice from the pilot. This excludes full public tables, additional controls, offline calibration and official judging. No ACL Main win is established until the method clears all three independent evaluation contracts.

[实测统计] Integrity baseline outside this report, 33,521 permitted entries, SHA-256 `fa3f3a7aca4e346e3b1a3d9a1ebabb31b85c2c9cc51563e89b505aa2c37754fb`. Protected trees excluded and 31 restricted entries metadata-only. [未运行] No runtime changes, CLUSTER writes, Slurm actions or paid calls.
