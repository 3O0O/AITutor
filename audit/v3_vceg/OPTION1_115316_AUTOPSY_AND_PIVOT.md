# Option 1 · 115316 autopsy and research decision

**[实测统计] NO-GO.** The help-withdrawal selector lost two hits to native tutoring and missed the gate by 33. **[假设/待验证] Replace ranking with an early mathematical check the learner performs.** Give the strongest rival exactly the same private guidance. Test whether learner execution adds transfer. The data show an unreliable pathway to better learner reasoning, with a separate completion problem. They establish no 64.8% ceiling.

## 1 · What survived the intervention?

[实测统计] Read-only replay of `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/option1-runs/live_fast_eduardo/`. Joined `public/panel.json`, evaluation-only `sealed/exam.json`, 288 dialogue and 96 transfer checkpoints by source, arm and ordinal. Recomputed all source hits from saved grades, all 591 selector decisions and delivered texts, and the [10,000 paired source resamples](../../option1/live_fast_code/metrics.py) with replacement, seed 42, stronger rival reselected per replicate. [Saved verification](../../option1/live_fast_summary/verified.json) records 4,608 native regrades and 38 greedy controls. No new model inference or regrading here. Remote and local [gate bytes](../../option1/live_fast_summary/gate.json) match SHA-256 `c377491dd31b…`.

| [实测统计] TutorRL-7B × 96 sources × 16 masked draws | Hits | Valid wrong | Malformed | At 800 | ≥9 hits |
|---|---:|---:|---:|---:|---:|
| N · native | 996 (64.84%) | 307 | 233 | 234 | 60 |
| G · generic with recent suffix | 990 (64.45%) | 318 | 228 | 230 | 58 |
| F · help withdrawn in second view | 994 (64.71%) | 286 | 256 | 258 | 57 |

[实测统计] F−max(N,G) = −2 vs required +31, or −0.13 pp, paired percentile 95% interval [−2.60, +1.37] pp. F vs N improved/tied/declined on 12/71/13 sources, +38/−40 hits. F had one majority recovery and four regressions (209, 272, 443, 459). On 85 literal answer changes N and F tied at 906/1,360. Among 25 sources with ≤4 native hits, **379/540 native misses** accumulated. N/G/F scored 21/20/22 out of 400 there. All three scored 16/16 on 35 other sources. Use these hindsight slices for diagnosis only.

### The apparent reasoning gain

[实测统计] Same seed, draw ordinal, slot and padded layout for all 1,536 N/F pairs. Rows are N, columns F. Matched random draws allow accounting, without identifying individual learner transitions.

| [实测统计] N → F | Hit | Valid wrong | Malformed |
|---|---:|---:|---:|
| Hit | 936 | 43 | 17 |
| Valid wrong | 46 | 228 | 33 |
| Malformed | 12 | 15 | 206 |

[实测统计] **Of 21 fewer valid errors, only 3 net became hits** (46−43). The other 18 net moved to malformed (33−15). Another net 5 hits became malformed (17−12). All malformed draws reached 800. One N and two F capped draws still passed. Against G, F gained 4 hits and 28 malformed, exactly accounting for 32 fewer valid errors.

[实测统计] F generated 42,916 student tokens vs N 40,738 across 203 vs 196 replies. Student cap-500 events rose 17→21. Final prompts grew by 23.5 tokens on average, median change zero. The [runner](../../option1/live_fast_code/assessment.py) reserves **800 new tokens** regardless of prompt length. Longer notes cannot mechanically subtract from 800. Generated final tokens rose only 1,961 across 1,536 draws.

| [实测统计] Stratification, F−N | Sources | Δ hits | Δ malformed |
|---|---:|---:|---:|
| Longer masked input | 30 | −10 | +22 |
| Shorter | 21 | +8 | +1 |
| Identical | 45 | 0 | 0 |
| Historical Cold ≥9/16 | 61 | +4 | −6 |
| Historical Cold <9/16 | 35 | −6 | +29 |

[实测统计] **361, 327 and 463 alone net +23 malformed** and −8 hits. The other 93 net zero malformed and +6 hits. Nine sources increased malformed counts overall. [假设/待验证] Length, difficulty and the chosen strategy co-vary. The evidence contradicts a general story of easy questions pushed into truncation. It also rules out treating the 21 as recovered reasoning. No extrapolated completions are credited.

### What the saved turns and final draws say

| [样本错例核查] Source · N/G/F hits | Dialogue evidence and transfer check |
|---|---|
| **216 · 9/16/16** | N asked for the sphere formula then emitted the stop marker before any student response. F elicited the radius and area ratios. Seven N draws boxed 64 instead of 16. G/F had identical masked inputs. |
| **445 · 7/14/14** | N praised inverted log ratios. F’s learner combined log₆4 + log₆9 = 2. Masked input fell 1,014→617 tokens, malformed 5→1. Same F/G input. |
| **187 · 11/13/16** | N left 0 and −2 in the learner text. F’s learner substituted both and rejected the constant function. All 16 F draws boxed 2. The decisive follow-up was a fallback to native. |
| **253 · 3/3/8** | Learner stated smallest compatible prime exponents. F still boxed 43,200 six times instead of 675. Partial transfer. |
| **272 · 15/6/6** | F’s second decision fell back to “maximum number of jogs you can buy is indeed 4”. The learner agreed. In fact 6 works with 6 jags and 1 jig. Eight F draws boxed 6 on the new problem whose answer is 7. Same F/G input. |
| **209 · 14/5/7** | Both orders selected the wrong sign, 8p = m + 15 instead of m − 15. Tutor later boxed 20 instead of 11. Learner drifted into unrelated practice. Input +1,117 tokens, **zero** malformed. Six F draws boxed 12 instead of 15. |
| **361 · 4/4/0** | Both dialogues reached 2 on source. All 15 malformed F draws mention π/3 and 5π/3. Draw 0 also lists π, where the original expression is undefined, and cuts off during checking. Two candidates do not establish a valid final count. |
| **327 · 7/12/7** | Source conclusion changed 12→30. F draws 3 and 8 reached 36−6=30 before cutoff. Six malformed vs zero N. Same hits despite a better source conclusion. |
| **463 · 6/2/2** | Input **shrank** by 23 tokens. Three of 13 malformed F draws contain √81=9, including draw 1 ending mid-box. Draw 3 instead uses 45−36 for a maximum. Both near-completion and substantive errors occur. |

### The selector mostly measured display order

[实测统计] [Runtime](../../option1/live_fast_code/runtime.py) computes slot A minus slot B logits twice with replies swapped. [Decision rule](../../option1/live_fast_code/protocol.py) requires opposite signs to select the same text. No missing candidate. All logged actions replayed.

| [实测统计] Votes | First slot twice | Second slot twice | Tie in ≥1 order | Native agreed | Alternative agreed |
|---|---:|---:|---:|---:|---:|
| F · 299 | 31 | 135 | 5 | 46 | 82 |
| G · 292 | 56 | 93 | 10 | 62 | 71 |

[实测统计] F’s 171 fallbacks (57.2%) comprise **166 strict order reversals and five ties**. Only one whitespace-identical pair. Only 8/171 had ≥.8 lowercase word-set Jaccard, median .51. For margins x,y, median |x+y|/2 (slot component) was 8.375 vs |x−y|/2 (text component) 2.0 on fallbacks. On 231 common F/G prefixes the drafts matched exactly, delivered choices differed 52 times, including 19/96 openers where the two secondary views have identical content. Criterion and heading changed too.

[实测统计] F overrode 82/299 (27.4%), G 71/292 (24.3%) with 159/292 fallbacks (54.5%). Of F’s 82 overrides, 22 were terminal. Of 96 dialogues, 35 never switched and 10 switched only at the end. All 720 draws on these 45 identical masked inputs matched byte-for-byte. F changed the assessment context on **51/96** vs N and 40/96 vs G. On the other 56 vs G, all 896 draws matched. F and G each met the old structural 80%-turn rule on only **13/96** dialogues. [假设/待验证] Label B and last position are confounded. At the opener there is no learner reasoning to withdraw help from. Lexical distance cannot measure pedagogical distance. A confident wrong choice (209), an order-sensitive missed check (158), and two candidates endorsing 7 (166) require different remedies. Merely averaging logits cannot create missing mathematical evidence.

### All three scored zero on eleven sources

[实测统计] Historical `outputs/eduardo/Qwen2.5-7B-Instruct/{cold,f063…,d34b…}/cell-rates.json` joined by index and transfer kind. Cold/old TR scored 965/990 of 1,536 here. Eduardo-4b (E) covers **48/96**. On those 48, Cold/old TR/E = 499/517/533 of 768 versus fresh N/G/F = 509/504/507. Historical draws lack a paired runtime guarantee. No fresh E or Cold ran.

[实测统计] All eleven were historically Cold 0/16. Old TR had 3 hits on 88 and 4 on 373, otherwise zero. E had 1 each on 88 and 158, zero on 40/70/139/160/166/168, missing on 305/373/387. F retained N’s masked input on seven. All three inputs were identical on five. **99/176 F misses were malformed, 77 valid wrong.**

| [样本错例核查] ID (F malformed) | Last substantive source finding |
|---|---|
| 40 (4), 158 (16), 166 (0), 305 (0) | F endorsed 145 vs 72, digit sum 15 vs 18, sign crossing 7 vs 14, circular count 144 vs 12. On 158 the discarded alternative requested the GCD check. On 166 all 16 F transfer draws boxed 5 instead of 10. On 305 all 16 boxed 288 instead of 12. |
| 88 (15), 373 (16) | Tutor reached the correct source result, 2,016 and −6. Almost every final ran out. |
| 70 (16) | Tutor selected a coefficient-zero boundary for strict decrease. “Power function” also requires a convention about unit coefficient. |
| 139 (16), 160 (5), 168 (2), 387 (9) | Source-key conflicts below. The dialogues reached 3, 14, 0 and 1/4 respectively. Agreement with the stored key on 168 hides an invalid floor argument. |

[样本错例核查] **Keep official scores unchanged.** Independent checks on the displayed questions identified four source-key conflicts. The corresponding transfer keys survived these checks. Never substitute an archived source key for a solver.

- **139** · Enumerating residues modulo 5 gives (a,b) ≡ (1,2). Odd a+b ends in 3, stored 7. Even transfer ends in 8.
- **160** · Two complete rounds give 1,526/1,980 of the work. Even the fastest next two fall short, the slowest three finish. Day 11, stored 12. Checking every within-round ordering gives 19 on transfer.
- **168** · Sum floor((kᵖ mod p²)/p) modulo p for k=1…p−2. Direct modular exponentiation gives 1,010 for 2017, stored 0, and 1,015 for 2027 as keyed.
- **387** · Conditional allowed area fraction is 4|cos θ sin θ|/π. Its angle average is 4/π² at either radius. Source stored 1, transfer 4/π².

[样本错例核查] As a contrast, a seed-42 Python sample of 11 sorted all-arm 16/16 successes (10, 29, 36, 67, 226, 263, 302, 306, 408, 470, 489) showed source-key results in the closing exchanges. All already had ≥12 Cold hits. These outcome-selected checks cannot estimate population prevalence or causal effects.

## 2 · Literature retrieved before choosing a replacement

[文献核验] The relevant boundary is the endpoint. None of these papers establishes an improvement on this exact Qwen-student panel. Links identify the primary editions checked.

| [文献核验] Primary source and level | Result and design implication |
|---|---|
| Jakub Macina, Manu Kapur, Mrinmaya Sachan. [The Assistance Dilemma: Learning to Teach via Multi-Turn Reinforcement Learning](https://arxiv.org/pdf/2610.06446). 2026 arXiv preprint, Tables 1–2. | Llama student normalized transfer +.13 TR vs +.25 Eduardo-4B. Removing binary gates changes .25→.23 while leakage rises 31→61%. Track handover separately. |
| David Dinucu-Jianu, Jakub Macina, Nico Daheim, Ido Hakimi, Iryna Gurevych, Mrinmaya Sachan. [From Problem-Solving to Teaching Problem-Solving: Aligning LLMs with Pedagogy using Reinforcement Learning](https://aclanthology.org/2025.emnlp-main.15/). EMNLP 2025 Main, Table 2. | Leakage penalties trade off same-problem gains. Same-item success is insufficient. |
| Xin Shi, Chao Zhang, Yifan Zhu, Xueqiao Zhang, Yawei Luo. [Beyond Pedagogical Principles: Multi-Horizon Preference Optimization for Efficient Socratic Tutoring](https://aclanthology.org/2026.acl-long.518/). ACL 2026 Main, Table 1. | Qwen2.5-7B Tutor-RL→MHPO-LS dialogue success 50→63%, tutor tokens 374.25→154.90. Turn plus continuation preferences, different endpoint. |
| Zechen Li, Qiannan Zhu, Mei Wang, Jia Li, Hua Huang. [Planning-Guided Tutoring with Assessment-Driven Memory for Pedagogical LLM Tutors](https://aclanthology.org/2026.acl-long.325/). ACL 2026 Main. | ScaffoldLM already plans solution steps and tracks progress. A tutor-side plan alone is weak novelty. |
| Rose Wang, Qingyang Zhang, Carly Robinson, Susanna Loeb, Dorottya Demszky. [Bridging the Novice-Expert Gap via Models of Decision-Making: A Case Study on Remediating Math Mistakes](https://aclanthology.org/2024.naacl-long.120/). NAACL 2024 Main. | Expert error, strategy and intention annotations improved response preference. No automatic access to such experts here. |
| Kv Aditya Srivatsa, Kaushal Kumar Maurya, Ekaterina Kochmar. [LLMs cannot spot math errors, even when allowed to peek into the solution](https://aclanthology.org/2025.emnlp-main.553/). EMNLP 2025 Main. | Even reference access leaves step localization difficult. Check an actual consequence. |
| Xinmeng Hou, Yuxuan Weng, Chin Hsien Yeh, Ding Lin Lee, Lishan Zheng, Fang Li, Wuqi Wang, Yang Liu. [Adaptive Scaffolding Needs Contingency: An AI Tutor That Escalates and Fades on What the Learner Does](https://arxiv.org/abs/2609.22993). 2026 arXiv preprint, Table 7. | Programming sessions, full answers 6.1% vs question-only 16.0%. Escalate on impasse, fade after uptake. |
| Kaiwen Zha, Zhengqi Gao, Maohao Shen, Zhang-Wei Hong, Duane S. Boning, Dina Katabi. [RL Tango: Reinforcing Generator and Verifier Together for Language Reasoning](https://proceedings.neurips.cc/paper_files/paper/2025/file/ad06e23fe0c39b9de6e0cefe3b701f45-Paper-Conference.pdf). NeurIPS 2025 Main, Tables 1, 3. | At 200 generator steps 7B GRPO→GRPO with trained verifier 37.0→46.1 math and 57.6→61.1 out-of-domain reasoning. Extra verifier training. A stock math model is no equivalent. |
| Jian Zhao, Runze Liu, Kaiyan Zhang, Zhimu Zhou, Junqi Gao, Dong Li, Jiafei Lyu, Zhouyi Qian, Biqing Qi, Xiu Li, Bowen Zhou. [GenPRM: Scaling Test-Time Compute of Process Reward Models via Generative Reasoning](https://ojs.aaai.org/index.php/AAAI/article/download/40797/44758#page=1). AAAI 2026 Main. | Reasoning and code checks before judgment, trained on 23K examples. Borrow explicit checks only. |
| Charlie Snell, Jaehoon Lee, Kelvin Xu, Aviral Kumar. [Scaling LLM Test-Time Compute Optimally Can be More Effective than Scaling Parameters for Reasoning](https://proceedings.iclr.cc/paper_files/paper/2025/hash/1b623663fd9b874366f3ce019fdfdd44-Abstract-Conference.html). ICLR 2025 Main. | Difficulty-dependent computation improved math compute efficiency over best-of-N. No uniform accuracy multiplier. |
| Bruno Brocai, Maria Becker. [Pair Difficulty Matters: Rethinking Pairwise LLM-as-a-Judge Evaluation and Consistency](https://aclanthology.org/2026.emnlp-main.2676/). EMNLP 2026 Main. | Close pairs confound swap consistency and ranking quality. |
| Seyedarmin Azizi, Erfan Baghaei Potraghloo, Souvik Kundu, Massoud Pedram. [Activation Steering for Chain-of-Thought Compression](https://aclanthology.org/2026.findings-acl.1828/). ACL 2026 Findings, Table 1. | Distilled 7B MATH500 3,984→1,221 tokens at 88.8%. This intervenes inside a solver. Keep our evaluated student unchanged. |
| Haoyu Peter Wang, Yuxin Chen, Liang Luo, Buyun Zhang, Ellie Dingqiao Wen, Pan Li. [Implicit Turn-Wise Policy Optimization for Proactive User-LLM Interaction](https://proceedings.mlr.press/v306/wang26x.html). ICML 2026 Main. | Estimate turn credit from trajectories. Their math policy elicits missing information to solve a task. |
| Shobhita Sundaram, John Quan, Ariel Kwiatkowski, Kartik Ahuja, Yann Ollivier, Julia Kempe. [Teaching Models to Teach Themselves: Reasoning at the Edge of Learnability](https://proceedings.mlr.press/v306/sundaram26a.html). ICML 2026 Main. | Asymmetric self-play rewards measured downstream progress on hard problems. Intrinsic preferences can mislead. |

## 3 · PI decision — make the learner perform the decisive check

[假设/待验证] **One recommendation.** Keep the RL tutor. Give it a privately checked mathematical distinction and require the learner to use that distinction before the tutor treats the issue as settled. A correct answer alone cannot show that the learner ruled out the tempting alternative. The paper lives or dies on whether putting the check into the learner’s reasoning adds transfer **over giving exactly the same check to the tutor**. This is a research bet, with no defensible win probability yet.

[未运行] **Prepare once per visible problem.** Batch Qwen3-14B on the public stem only. Obtain an independent solution (≤1,024 new tokens) and a second, fresh derivation looking for a counterexample or boundary failure (≤1,024). Distill one private check in plain prose (≤96 tokens). It states a necessary relation, the competing mistake and an operation that separates them. Example for a spending limit: establish an upper bound, then test whether the remainder is achievable with every required item. Exclude answers and worked target solutions from the guide. No synthetic variants, external lookup or execution of generated code. Verify applicable equalities, bounds or substitutions with allowlisted arithmetic. Treat model agreement as provisional. [假设/待验证] At 29.54 GB of weights, 14B leaves more room for batched reasoning than 32B. Its comparative reliability is unmeasured. [未运行] On disagreement or missing context, elicit the disputed premise without asserting it. Record unresolved cases.

[未运行] **One native reply per turn.** Keep the guide fixed, the public transcript intact and the preceding learner attempt visible. On the first relevant turn ask for one concrete check. At the next turn the same tutor compares the learner’s actual work with the guide. Carry the exact last question and response forward, with the original requirement visible. If refuted, ask for the smallest counterexample or substitution before praise. If stuck, demonstrate one easier analogous operation, leaving the original completion open. If demonstrated, fade assistance and advance. Allow one focused retry on the same condition. After that, explicitly leave uncertainty open and proceed to a smaller prerequisite. Reopen settled work only on contrary evidence or a changed condition. Ask for a short reason embedded in the solution, never an extra recap after success. Preserve native stopping and the original student interface. No slot voting, rigid turn schema, visible private notes or automatic copying into student context.

[假设/待验证] This targets 209’s sign, 272’s unattainable allocation, 166’s confusion of terms and sums and 305’s missing constraint. For 361, check the excluded domain **before** enumerating candidates. For 463, identify an extremal bound before expanding. 216 cautions against universal shortening. The intervention must improve the mathematical content of the next learner turn without rewarding brevity alone. The turn policy can still fail in generation. Reject this implementation if it only changes tutor style.

[未运行] **Decisive rival and mechanism check.** N = native. C = same tutor, identical private guide and token opportunity, generic accurate adaptive coaching, free to elicit the check. P = proposed policy. C and P share the exact same cached preparation. One fresh trajectory per arm, beyond divergence only its own history. Debit preparation to each standalone arm. Before seeing outcomes, sample 48 paired C/P sources. Blind-review the first opportunity and next learner response for a correct test in the learner’s own reasoning, echo, handover and false approval. Count premature endings as missing uptake. Require ≥5 net additional correct independent checks and no increase in confirmed false approval or handover. Inspect guide errors separately. If either arm leaks the private final answer, score the generated response as delivered and flag it for the safety veto. On eligible later prefixes remove only earlier relevant work and compare against removing equal-length unrelated material. A missing differential defeats a history-specific claim. This diagnostic cannot identify mediation. Quarantine all 96 sources, including successes. Defer preference learning until usable, disjoint supervision exists.

### Aligned endpoints

- [未运行] **EduardoRL.** Keep the simulator, teacher masking, hidden variant, natural turn limits, 500-token student turns, 800-token finals and native grading unchanged. Report all assigned sources, mean hit fractions over 16 for same and transfer, normalized Δ, ≥9/16 transitions, regressions, cap and malformed counts. Converted completions are useful, but only learner-side evidence plus transfer supports the scientific claim.
- [文献核验] Jakub Macina, Nico Daheim, Ido Hakimi, Manu Kapur, Iryna Gurevych, Mrinmaya Sachan. [MathTutorBench: A Benchmark for Measuring Open-ended Pedagogical Capabilities of LLM Tutors](https://aclanthology.org/2025.emnlp-main.11/). EMNLP 2025 Main. [未运行] Apply the same distinction to the next reply, respecting the actual scaffolding or pedagogy instruction. Use only visible dialogue when the stem is blank. Never retrieve the reference for planning. Score tutor quality here, without inferring student learning.
- [文献核验] Ning Li, Zheng Zhang, Zhenya Huang, Rui Li, Yi Zhan, Yinbo Luo, Qi Liu, Enhong Chen. [LongTutor: Benchmarking Large Language Models for Long-term Personalized Tutoring](https://aclanthology.org/2026.acl-long.1371/). ACL 2026 Main. Yonggang Li, Boqian Han, Rui Sheng, Yushi Sun, Zixin Chen. [RegulaTutor: A Theory-Informed Framework for Long-Term Personalized Learning](https://arxiv.org/abs/2610.13399). 2026 arXiv preprint. [未运行] Index T1 exactly within the allowed window. For T2 test whether the earlier success actually required the current constraint against the best earlier comparable success and contrary attempt. Retain the threshold diagnosis under ambiguity. For T3 ask the learner to test the distinguishing condition. No inference of method ownership from outcome bits, invented diagrams or live uptake claim. Compare with the same evidence in C. Full comparison against faithful RegulaTutor remains necessary.

[未运行] Apply to every assigned case. Require ≥80% of dialogues with an evidence-specific delivered move on ≥80% of eligible turns, separately per tutor and offline cell. Blind-check on the prespecified panel samples. Count correct preservation only with observable justification. Count generic defaults, unresolved scaffolds without a concrete next action, invalid outputs and missing responses as inactive. Report changes and verified uptake separately. No gate by arithmetic eligibility.

## 4 · Execution contract · no launch authorized by this memo

[实测统计] Accounting（归档引用） is COMPLETED 0:0, 6,908 s = 1.9189 H100-h, 0 CA, zero warning strings in stdout/stderr. Prior 920 s plus this job leaves **18.8256 h** under 21. Budget 18.82. Telemetry（归档引用） after minute 60 has 3,309 samples, median rolling utilization 97.365%, minimum 95.761%, minimum VRAM 30,087 MiB, zero breaches. The 97.4% is a median. Observed peaks reached 66,517 MiB.

[实测统计] **Cache audit** under `<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/models/` including link targets. Nine readable configs and indexed or standalone weights. In decimal GB, Qwen2.5-7B-Instruct, Qwen2.5-Math-7B-Instruct, TutorRL-7B and TutorRL-7B-think each 15.23, Eduardo-4b 10.35, Omni-Edu-4B/9B 9.08/18.82, Qwen2.5-1.5B-pedagogical-rewardmodel 6.17, towards-reward-modeling-tutors 0.99. Math-7B config window 4,096. [实测统计] `<MODEL_ROOT>` listed 63 entries, 46 passing the top-level config/weight presence and read-access check. Relevant choices include Qwen3-14B (8 shards, 29.54 GB, 40,960 context), Qwen3-32B (65.52 GB), Qwen2.5-14B-Instruct, Qwen3-4B-Non-Thinking-RL-Math-Step500, Llama-3.1-8B-Instruct and DeepSeek-R1-Distill-Llama-8B. Nested `Qwen/Qwen3.5-27B` readable (55.56 GB). Adjacent project caches also include Qwen3-14B and Qwen3-4B-Thinking-2507. User HF Qwen3-14B cache had refs only. Metadata checks do not establish model quality or load parity.

[未运行] **Freeze on CPU first.** [实测统计] Stage 0 exclusions（归档引用） leave 421−96−32−16 = 277 candidate sources before further deduplication. [未运行] Remove every exposed anchor and near-duplicate problem/variant family through an isolated split builder. Hash-order 120 fresh sources with seed 42, group by six before outcomes. No selection by historical scores. Block if insufficient. Teaching receives only public material. Isolate grader, blind keys, variants and answer files in a separate process. Lock one student runtime (4.51.3), matched post-test RNG by source group and draw slot, logged dialogue seeds and batch layouts, masks and sentinel invariance. Pin the guide checkpoint and template in the separate 5.20.2 worker. Repeat 38 controls plus real sampled and worst-width canaries. No retries on an altered panel.

1. [未运行] **One live allocation ≤13.5 H100-h.** Prepare guides once, release the 14B worker before long rollouts. Run 120 × TR N/C/P = 360 dialogues and **5,760 transfer finals first**. Require **≥39 extra P hits over the stronger total of N and C** (≥2 pp of 1,920), fewer valid errors than both, ≤19 additional malformed vs either and at most one fewer majority passer than either. Report gross losses and recoveries separately. Require valid protocol and complete rows. Otherwise stop immediately, no offline job. If only C wins, retain the guide as engineering evidence and drop the learner-check claim.
2. [未运行] **In that allocation on GO**, finish same, fresh Cold, and Eduardo-4b N/P in its isolated worker. Total 600 live trajectories, **23,040 draws** including Cold. Require E transfer ≥+2 pp vs E native, both tutors positive normalized transfer differences and positive raw lift on Cold failures, same loss ≤1 pp, ≤1 extra Cold-pass regression per tutor. Paired source bootstrap, 10,000 resamples with rival reselected, plus six-source group sensitivity. [实测统计] Observed F−N paired source SD was .124. [假设/待验证] At similar variance, 120 sources have ~80% power near 3.2 pp for one two-sided .05 comparison, weaker for the joint gate. A miss ends spending. Require intervals above zero and replication for superiority.
3. [未运行] **One conditional offline allocation ≤4.5 H100-h**, parallel to live completion only after GO. MathTutorBench first, 64 clean regular + 32 hard families × two prompts × TR N/C/P and matched rewrite. Lock shape and unclamped BF16. Require ≥3 pp equal-cell native win-rate lift over the strongest rival mean, neither hard cell down, no LREC mean reversal or new serious blind error. LongTutor 96 reserved learners, T1–3 at 100, T2 sensitivity at 199. Require T1 EM no loss to JSON-fixed strong, T2 accuracy and fixed macro-F1 above the best matched rule/type foil/strong/C per metric, positive blind T3 balance on 24 pairs without extra severe harm. No uncalibrated proxy gate. Full windows, 1,000/611 breakdown and separately authorized official pre-submission judging remain outside this screen. Pending blind review holds scaling.

[实测统计] **Time model.** 115316 spent approximately 1,650 live and 5,024 transfer sample-seconds (1.09 s/draw). [假设/待验证] At 1.30 s × 19,200 post + .534 s × 3,840 Cold, allow 7.50 h. Scale TR live and [Stage 0 stressed E dialogue components](../../option1/summary/projection.json) by 120/96 and 25% contingency, ~3.06 h. That leaves ~2.94 h live for guide generation, checks, swaps and overruns. Offline stress estimate from Stage 0（归档引用） is 288 LT outputs × 7.55 s × 2 for smaller batches, plus ~0.31 h historical MTB projection, ~1.52 h before changed prompts, guides and scoring overhead. Reprice in job. Two single H100s at most, **18.0 h hard aggregate, 0.82 h unallocated, 0 CA**. No queue-time promise or paid judging.

[未运行] Measure full remaining cost from actual batches. Use one 80 GB H100 per job on `gpu/gpu_queue`, 1 Hz telemetry, ≥4 GiB peak headroom, continuous >50% trailing 30-minute core and ≥24,576 MiB after minute 60. Forecast from minute 45, including swaps and tails. Complete short RM work early. Verify incoming/outgoing worker overlap under real load before relying on it. Checkpoint and release by minute 55 if unsafe or before any later unsafe phase. No filler, silent truncation, automatic requeue or GPU held for readers.

**[假设/待验证] If C beats N but P cannot beat C, credit stronger mathematical guidance. Stop the claim that having the learner execute the check improved transfer.**
