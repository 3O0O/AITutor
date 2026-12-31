> 本文记录十篇论文的实验设计和当时提出的对照方案。当前执行矩阵见 [V3 定稿](../../../docs/handoff_2026-12-31/03_FINAL_LOCKED_PLAN_V3_pyramid_320_160_100_and_acceleration.md)。

# Does adaptive math tutoring help students do the work?

**Full-scale experiment protocol · 31 December 2026 · two A800-80GB GPUs**

**Decision.** Run the same 18 policies on the same 160 problem families with both Eduardo-27b and Qwen3.8-27B. Compare who first supplies the mathematical reasoning, how often the tutor gives it away, and how well the student solves a related problem with the tutor's words hidden. Extend five policies to all 494 transfer pairs when the measured reservation covers them. Freeze this choice at Gate 3, before accessing the held-out population. Run all 18 policies on 192 classroom prefixes in either tier.

| Decision for the team | Commitment |
|---|---|
| Primary contrast | V6.1 vs Fair-B5 within family, averaged equally across both tutors. Check native reasoning on *both sides* of this comparison and in the Native controls. |
| Seven-day allocation | Plan for 160 families in **157.69 node-hours**. The 494-row plan needs **219.23 node-hours** under the central assumptions. Gate 3 replaces both estimates with local timings. |
| Human review | Budget **44.57 person-hours** for preparation, independent ratings and adjudication. Verify milestone cards only for the 160-family panel. |
| Isolation | Future work lives under `v7_full_eval/`. Keep `v4_multiturn/` and `v6_closed_loop/` read-only. All prompts, checks, pilots and thresholds precede the first test rollout. |
| Main inference | Evidence of stronger independent work requires both educational and safety checks in §6.4. Report simulator transfer and classroom response quality separately. |

**Jump to** [evidence](#1-master-evidence-table) · [paper notes](#2-close-reading-of-the-experiments) · [sampling](#42-one-nested-matrix) · [18 policies](#52-the-18-policies) · [human budget](#63-reliability-sample-and-human-effort) · [inference](#64-paired-decision-rules-and-power) · [result tables](#7-four-result-tables) · [compute](#83-throughput-scenarios-and-bill) · [execution](#10-execution-checklist)

**How to read a result.** Independent work (IW) is the fraction of mathematical milestones the student first establishes. Disclosure is the tutor's share, set to 100% if the tutor gives away the final answer. H16 is the student's fraction of correct solutions across 16 masked transfer draws. One family contributes one paired difference, averaged over the two tutors. A larger H16 panel cannot rescue an imprecise IW estimate. At 160 independent families the planning MDE for IW is **6.64 percentage points**. The design can return an inconclusive answer even at full scale.

**Code mapping that affects interpretation.** The current `V6_1` and `Bo5_Native` already share candidate screening. The clean test of intent diversity compares NoRepair to Bo5_Native. V6.1 vs Fair-B5 tests a package of selection and repair. Both learners get a final response opportunity after the tenth nonterminal tutor message.

All projected costs and sample assignments below are design values. The results tables are empty by design.

## 1. Master evidence table

Each row cites one edition. The exact section titles, supporting numbers and short quotations in §2 belong to the same row. **NR** means the cited experimental text gives no usable value for that field. **N/A** means the experiment has no such stage. Counts preserve the authors' unit. A student solution draw, a rated reply and a problem are different observations. The set includes proceedings papers, two dated preprints and an AI2 preview.

| Paper & Exact Sections | Datasets & Exact Test N | Tutor Backbones | Student Simulator & Draws | All Baselines by Category | All Metrics | Judge Protocol & IAA | Compute / Latency Disclosed |
|---|---|---|---|---|---|---|---|
| [EDUARDO · 2610.06446v1](https://arxiv.org/html/2610.06446v1) §§3.1–4.3, 5.1–5.4, Apps. A–F, H, Tables 1–5, 7–10 | BigMath 10,000/500 → 9,876/494 pairs. MathDial and Eedi 500 turns each. TutorMoments 100/condition. MathTutorBench N NR | Qwen3.5-4/9B, Qwen3-14B, Qwen3.8-27B and four Eduardo variants | Frozen Llama-3.1-8B-Instruct T=.6, student opens, 16 prior and 16 masked post draws. Training turn count 22 incl. system. Replay Gemini 3.7 Flash | Thinking bases and DPPO, Qwen2.5-7B-Instruct, TutorRL-7B, frontier Gemini 3.1 Pro/3.6 Flash. Replay also 3.5 Flash, Opus 4.8, plain/rubric. 4B remove gates/mask/transfer | Transfer and same gain, leak, pedagogy/factuality, Ped-RM and wins, MathTutorBench axes, scaffolding, rigor, over-help, moves, JS, turns, termination and token statistics | Qwen3.6-27B 3 votes per gate, Gemini 3.1 Pro whole dialogue, 10k resamples. Human IAA NR | 8 GH200 × 10–12 h plus student/judge servers, ≈41M tutor tokens/100 steps. Eval 16,384 / turn 4,192 |
| [MathDial · 2023.findings-emnlp.372](https://aclanthology.org/2023.findings-emnlp.372.pdf) §§3–6.4, Apps. B–F | 1,131 GSM8K problems, 2,861 dialogues, 20% conversation test, exact interactive N NR | BART 139/406M, T5 250/780M, Flan-T5 250/780M/3B, OPT 125M/1.3B, ChatGPT | text-davinci-003 T=.4, six profiles. 50 paths T=.7 for error mining. Success at 5/10 turns, repetitions NR | SFT families, zero-shot ChatGPT, Flan grounding variants. Interactive NextStep, ChatGPT with solution, Flan-780M, human | sBLEU, BERTScore, KF1, uptake, Success/Telling@k, coherence, correctness, equitable tutoring, moves, confusion resolution | 3 experts × 50, κ .29/.69/.34. 102-turn move check κ .60/.67 | 10 epochs, ≈6 min/chat collection, $12/h. GPU/time per generation NR |
| [Bridge · 2024.naacl-long.120](https://aclanthology.org/2024.naacl-long.120.pdf) §§3–7.2, Apps. C–F | 700 grade 1–5 excerpts, 420/70/210, two expert replies each | GPT-4, GPT-3.5-turbo, Llama-2-70B-chat | Fixed past five messages through mistake, no rollout or transfer | Each direct, expert plan, own predicted plan or random plan. Expert, novice. Preliminary excluded models in §2.3 | Relative overall, usefulness, care, naturalness, entropy, bigram log odds | Blind teachers, 40 pairs × 3 per comparison, −2…2, IRR value NR | Greedy, $50/$40 per h development/annotation. Token/latency NR |
| [TutorMoments · AI2 preview](https://tutormoments.allen.ai/static/paper/tutormoments-preview.pdf) §§2.2, 3.1–3.4, 4.1–5, Apps. D–E | 462 transcripts, 1,536 marked moments, 260 scaffolding + 260 rigor | Claude Opus 4.8, Sonnet 4.6, DeepSeek V4 Pro, Gemini 2.5 Pro/3.5 Flash, GPT-5.5/5.4-mini | Opus 4.6, profile plus original session, 3 tutor/2 synthetic learner turns, thinking off, T/repeats NR | Human reference, each LM plain and evaluation-aware | Opportunity success without over-help, overall avoidance, 13 actions, both KL directions, facet P/R/F1, latency | 27 teachers. Opus 4.6/4.8, GPT-5.5, two Geminis checked. Opus 4.8 F1 .9313/.6401, κ NR | Two evaluation-aware models >10 s mean, full token/GPU bill NR |
| [SocraticLM · NeurIPS 2024](https://proceedings.neurips.cc/paper_files/paper/2024/file/9bae399d1f34b8650351c1bd3692aeae-Paper-Conference.pdf) §§3–6.3, Apps. B, D, F–G | MAWPS/GSM8K 11,147 problems. Overall 1,000, targeted 4 × 100 | ChatGLM3-6B P-tuned, plus comparison LMs | GPT-4 Dean, teacher and student in synthesis. Six states, 3–12 rounds observed, T/draws NR | ChatGPT, GPT-4, Vicuna-7B, Llama2-7/13B, Llama3-8B, ChatGLM3-6B, EduChat-32B, data/prompt removals and scale | Overall win + half ties, IARA, CARA, SER, SRR, BLEU-4, ROUGE-1/2/L, problem accuracy | Ten blind humans on 100 common pairs κ .70. No transfer or LM judge | Six RTX 3090, 2 epochs, batch 64. Elapsed time NR |
| [MRBench · 2025.naacl-long.57](https://aclanthology.org/2025.naacl-long.57.pdf) §§3–6, Apps. A–E, Tables 2–9 | 60 Bridge + 132 MathDial, 192 prefixes, 1,596 rated replies. No split stated | GPT-4, Gemini, Sonnet, Mistral, Llama-3.1-8B/405B, Phi3 | Static mistake or confusion at prefix end. One reply/system, no learner draws | Seven expert-role prompts vs expert on 192 and novice on 60 | Identification, location, revelation, guidance, actionability, coherence, tone, human-likeness. Desired annotation match rate, Pearson correlation | Four-person pilot Fleiss κ .65, 40 double-scored dialogues mean Cohen κ .71. Prometheus2 and Llama-3.1-8B vs human | Character lengths Table 7. Training, tokens and latency NR |
| [BEA 2025 · 2025.bea-1.77](https://aclanthology.org/2025.bea-1.77.pdf) §§2–7, Tables 2–6 | MathDial/Bridge dev 300/2,476 and test 191/1,547 dialogues/replies | Same seven LM sources as MRBench plus expert and novice | Fixed response classification, no learner | Dev and test majority, participating prompt, fine-tune, RL, ensemble and routing classifiers | Identification, location, guidance, actionability, strict/lenient macro-F1 and accuracy, exact nine-class tutor ID | Human gold. Fleiss κ .65, six-way check on 83 replies κ .64 | Shared generation budget and latency N/A |
| [Tutor CoPilot · 2410.03017v3](https://arxiv.org/html/2410.03017v3) Methods → Analysis RQ1–4, Results Tables 1–2, Table 3, Apps. A, C–I, M–N | 900 tutors randomized, 783 teaching, 1,013 learners, 4,136 sessions. 3,521 ticket attempts | Human tutor with editable GPT-4 suggestions | Real rotating students, no simulated draws. Up to 10 recent messages as context | Access plus familiarization vs usual tutoring. Shared training. Seven binary RoBERTa-large strategy models | Participation, exit attempts, conditional/unconditional pass, attitudes, ratings, heterogeneity, strategy OR/F1, use, interviews and auxiliary assessments | 3,000 blind classifier examples, GPT-4 labels corrected by 2 authors. F1 ≥.60 retained. Human IAA NR | App. N $1,419.66 for two months. First pilot >30 s, deployed latency NR |
| [TutorRL · 2025.emnlp-main.15](https://aclanthology.org/2025.emnlp-main.15.pdf) §§4.1–6.2, Apps. A–C | 10k/500 BigMath, seven test sources. MathTutorBench, MMLU, GSM8K, MATH500 | GRPO Qwen2.5-7B, Qwen2.5-3/7/14/72B, Math-7B | Llama-3.1-8B-Instruct, randomized start, same problem with transcript. 16 turns, training 8 dialogues/problem, K=8, T=1 | SFT, MDPO, λ grid, thinking/hard/no-solve, SocraticLM, LearnLM 1.5 Pro/2.0 Flash Experimental, DeepSeek V3-0324, GPT-4o, Qwen controls | Solve Δ, leak, Ped-RM micro/macro, problem accuracy, Socratic BLEU, F1, localization, correction, scaffolding/instruction wins | Qwen2.5-14B × 2 per gate, Gemma3-27B test leak, human IAA NR | ≈48 h × 4 A100-80GB/run, ≈$400, FP8 student, AWQ4 judge |
| [ScaffoldLM / ScaffoldEval · 2026.acl-long.325](https://aclanthology.org/2026.acl-long.325.pdf) §§4.2–4.3, 6–7.4, Apps. B–E | BigMath 10k/300, 300 comprehension + 300 mixed, 210 static. Separate solve/leak N NR | Qwen2.5-7B-Instruct SFT, 5,635 plans, 49,815 turns | Rule-controlled, 20-turn cap. Mixed 200 stochastic + 50 confused + 50 irrelevant. Synthesis Doubao T=1 | Qwen2.5-7/72B, DeepSeek-V3, GPT-4o, SocraticLM, TutorRL, InnoSpark-turbo, EduChat-7B, minus plan/assessment/both, Math-7B, TutorRL roster as in §2.10 | Answer, recovery, scaffold, question depth, guidance, static understanding/response, plan validity, solve Δ/leak, Ped-RM, math accuracy | GPT-4o-mini T=0. Two teachers × 90/dimension, exact agreement 75.3%, judge vs consensus 79.6% | 8 A800-80GB × 2 epochs, BF16, context 12,288, batch 64. Inference hours NR |

## 2. Close reading of the experiments

Blockquotes reproduce short passages from the linked version. The italic line gives their locations in order. PDF wrapping and typographic spacing are normalized. The surrounding notes distinguish training settings from evaluation settings and explain which design decisions transfer.

### 2.1 EDUARDO (Macina et al., 2026)

Macina, Kapur & Sachan, *The Assistance Dilemma: Learning to Teach via Multi-Turn Reinforcement Learning*

[arXiv:2610.06446v1, 5 October **2026**](https://arxiv.org/abs/2610.06446v1) • [source](https://arxiv.org/e-print/2610.06446) • [official Eduardo-27b card](https://huggingface.co/eth-nlped/Eduardo-27b). The card links this paper, Qwen3.8-27B and `dmacjam/eduardoRL-transfer-dataset`. This is the 2026 preprint associated with the checkpoint. TutorRL (§2.9) is the separate 2025 paper.

Use 494 paired problems for the full environmental comparison. Mask tutor turns on the transfer test. Keep the full conversation for a separate pedagogical judgment.

*§4.3 Implementation Details · App. D.3 post-test prompt*

> The learning gain is estimated from 16 student samples on the masked post-test.

> The conversation with the teacher has ended.

**§3.3 Condition 1: Near-Transfer Dataset, App. E.1 Generation Procedure, E.2 Solve-Rate Distributions, Table 5.** BigMath 10,000/500 source items. Gemini 3.1 Pro rewrites and independently resolves in a fresh context, up to 3 regenerations for mismatches. Reject target prior >.75 or absolute source–target difference >.375. The text says 9,876/10,000 train and 494/500 test and describes original-problem fallback. The 8,671-pair figure corresponds numerically to the 8,238 + 433 filtered statistics panel (exclude zero or >.9 per E.2). Table 5 also prints ranges [0,1]. Retain that tension. Table 1 and App. F actually use 494. Neither 433 nor 500 is the denominator for the main paired environmental result.

**§§3.1 Problem Formulation, 3.2 Three Conditions on Measuring Learning, 3.4 Condition 2: Masked Post-Test Objective, 3.5 Condition 3: The Cost of Telling via Binary reward gates, 3.6 Reward Formulation, App. D.1–D.3 System Prompts.** Frozen Llama-3.1-8B-Instruct, temperature .6, unscripted errors, collaboration prompt and student opening. Tutor sees problem and history. The cold source and target priors each use 16 solutions (E.1). On the unseen target, keep student turns, replace tutor utterances by (hidden), preserve roles, ask for a standalone boxed solution, with 16 new samples. Positive gain is (post − pre)/(1 − pre), otherwise post − pre. Reward scales positive gains by visible and thinking efficiency, with −.2 on gate failure (Table 4). This formula is distinct from raw accuracy and raw gain.

**§4 Experimental Setup, §§4.1 Baselines, 4.2 Datasets and Evaluation Protocol, 4.3 Implementation Details, §5.1 One Recipe Across Sizes and Architectures, Tables 1–3.** Thinking bases Qwen3.5-4B/9B, Qwen3-14B, Qwen3.8-27B and respective Eduardo variants, Qwen2.5-7B-Instruct, TutorRL-7B, Gemini 3.1 Pro and 3.6 Flash in Table 1. Table 3 uses Qwen3.8-27B, Gemini 3.5 and 3.6 Flash, Claude Opus 4.8 and Eduardo-27B, both plain and rubric-aware, n=100 each condition. §5.2 Conditions Ablation removes gates, masking or near-transfer separately at 4B. No reported matched self-revision or best-of-five arm.

**Table 1, §§5.3 Out-of-Domain Generalization, 5.4 Behavioral Discovery, Figs. 1–3, App. F Environment Evaluation Details, Tables 7–8.** full dialog identifies the trajectory evaluation unit. The paper specifies masking for the post-test and full history for dialogue judgment. It does not establish a separate unmasked-target test column or a different test-only draw count. Removing masking in training is a separate intervention. Eduardo-27B transfer/same/leak = +.29/+.46/9%, base +.22/+.44/9%. Whole-dialog pedagogy/factuality 1–5. MathDial and Eedi each use 500 middle teacher turns, Ped-RM score, win vs human, pedagogy, factuality and thinking tokens. MathTutorBench covers problem solving, three student-understanding and four pedagogy axes (aggregate .79 vs Gemini 3.1 Pro .80, task N NR here). TutorMoments uses independent Gemini 3.7 Flash student, Gemini 3.1 Pro judge, scaffolding, rigor, avoiding over-help, thinking and visible tokens, ratios, 13 moves and Jensen–Shannon distance. Replay temperature and draws NR. F reports 95% intervals over 10,000 problem resamples. Average turns/empty turns/thinking tokens/sequence truncation/EoC for Eduardo-27B are 9.51/.4%/57/0%/53.4%. Empty or sequence truncation >15% is flagged.

**App. A Hyperparameters and Training Details, Table 4, App. B Efficiency Decay Formula, C.1 No-Handover Gate, C.2 Factual Correctness Gate, H Evaluation Judge Rubrics, Tables 9–10.** DPPO training T=1.15 tutor, 8,192 sequence tokens, 22 turns itemized as system + 10 student + 11 tutor, early EoC. F instead discusses 16,384 evaluation sequence tokens and 4,192 per tutor turn. Visible/thinking soft budgets 150/512. Qwen3.6-27B, thinking off, T=.6, three votes per binary criterion, sees clean transcript, problem and solution key. Reject early answer, method before attempt, or trivialized remaining path, including leading questions. Require quoted evidence. Other gate covers error, false correction, unresolved error, degeneration, dictation and no teaching. Separate Gemini 3.1 Pro sees problem, key and whole exchange, one criterion per call. Factuality includes language level. Pedagogy covers calibrated help, struggle, rigor and student reasoning. H omits the 2–3 demonstrations and JSON details. Table 1 explicitly flags Gemini self-judgment. Blinding, new human n and IAA NR. A gives 16 × 16 trajectories/step, ≈41M tutor tokens/100 steps, six gate votes plus 16 final attempts/trajectory, 10–12 h on 8 GH200, **additional** 4-way student and 2-way judge allocations. No directly portable A800 service rate.

### 2.2 MathDial (Macina et al., 2023)

Macina et al., *MathDial: A Dialogue Tutoring Dataset with Rich Pedagogical Properties Grounded in Math Reasoning Problems*

[Findings of EMNLP 2023 · 2023.findings-emnlp.372](https://aclanthology.org/2023.findings-emnlp.372.pdf)

A correct answer can follow a direct giveaway. Count first success and earlier telling on the same horizon, and ask who had room to do the mathematics.

*§5.1 Training details, Metrics, Success@k · §6.3 Human Evaluation*

> at least once within the first k turns

> room for exploring the problem and solution space.

**§§3.1–3.3 Teacher Selection, Problem & Confusion Selection, Student Turn Generation, §4 MathDial Analysis, Table 1, Apps. B Problem and confusion selection, C.1–2 Prompt / Student characteristics, D.1 Annotation pipeline, E Interactive evaluation of tutoring.** 91 teachers, 1,131 selected GSM8K questions, 2,861 dialogues, 14,197 turn pairs. GPT-3.5-turbo 2-shot CoT, 50 paths at .7 select modal wrong answers. Student text-davinci-003 at .4 with error and history, six profiles spanning procedure, concepts, interpretation, relevance, operation/order and problem type. No top-k. Collection ends at solution or ten minutes. The teacher opens with a fixed request for Kayla's solution. Flan-780M samples without beam search, ChatGPT uses gpt-3.5-turbo. Repeats and exact interactive denominator NR.

**§5.1 Training details, §§6.1 Tutor Response Generation and 6.2 Influence of grounding information, Tables 3–4.** 80/20 conversation split, ≈60% seen and 40% unseen test problems, exact test count NR here. Ten epochs for BART 139/406M, T5 250/780M, Flan-T5 250/780M/3B, OPT 125M/1.3B vs zero-shot ChatGPT. Flan-780M varies context, question, incorrect solution, correct steps and full grounding. Reference sBLEU/BERTScore, question KF1/BERTScore, uptake.

**§6.4 Interactive Evaluation of Dialogue Tutors, Figs. 5–6, App. E.** Operational solvability is Success@k, correct by turn k even if later revised. Telling@k counts tutor final answer first. At k=10 success/telling in percent for repeated NextStep, ChatGPT with solution access, Flan-780M and recorded human are 25/0, 53/32, 39/4, 82/4. Also k=5 and 2/3/4-step strata. Transfer N/A.

**§6.3 Human Evaluation, Table 5, App. F Human Evaluation Protocol, §3.4 Taxonomy of Teacher Moves, §4.2 Which teaching strategies do annotators choose?, §4.3 How often can student confusion be resolved?, App. D Data collection interface / D.6 Postprocessing / D.7 Initial pilots.** Flan 780M/3B, OPT 1.3B, ChatGPT and human. Three experts each rate 50 replies (distinct n unclear). Coherence 1–3, correctness binary, equitable tutoring 1–3 for student room to explore, respective κ .29/.69/.34, variant NR. Separate Focus/Probing/Telling/Generic check, 102 turns in 17 conversations, two raters κ .60 or .67 with first two merged. Teacher-reported confusion resolution ≈89%. ≈6 min/chat, final batch $12/h, toxicity filtering <1%. No independent LM judge validation, token, GPU-hour or serving latency total located.

### 2.3 Bridge (Wang et al., 2024)

Wang et al., *Bridging the Novice-Expert Gap via Models of Decision-Making: A Case Study on Remediating Math Mistakes*

[NAACL 2024 · 2024.naacl-long.120](https://aclanthology.org/2024.naacl-long.120.pdf) • [arXiv:2310.10648](https://arxiv.org/abs/2310.10648)

The self-conditioned model is the deployable comparison for planning. Its expert-conditioned counterpart receives privileged information. Keep expert references on the evaluation side.

*§5.1 Models · §6.1 Human evaluation of response quality*

> We use greedy decoding for all models.

> A random set of 40 pairs per model

> blind to the source of the responses.

**§3 Data Sources, §4.1 Cognitive Task Analysis, §4.3 Formalism for Expert Decision-Making Process in Remediation, Apps. C.3–4 Annotation Quality Check / Annotation Setup.** US grades 1–5, four experts, 700 excerpts with two expert replies each, 120 topics. Lesson and last five messages through the error. Published train/validation/test 420/70/210. Teacher-simulated continuation possible during annotation. No interactive evaluation student or transfer.

**§§5.1 Models and 5.2 Task Setup, App. D Prompts Figs. 4–11, Table 1.** Zero-shot GPT-4, GPT-3.5-turbo, Llama-2-70B-chat each direct, expert-conditioned, self-conditioned or randomly conditioned. D.3 predicts error, then strategy and intention, then a useful and caring response. Privileged expert inputs are a distinct condition. Omitted preliminary zero/few-shot Falcon-40B-Instruct, Flan-T5-large, GODEL-large, last two also fine-tuned.

**§§6.1/7.1 Human evaluation(s) of response quality, App. E Human Evaluations, Table 1, §§6.2/7.2 Lexical analysis, Fig. 2, App. F Tables 2, 4–5.** Expert and 12 system conditions each vs original novice. Forty pairs per comparison (10 common, 30 randomly drawn), three blind teacher ratings per pair, randomized order, −2…+2 preference, usefulness, care and non-robotic quality, overall and two-sided t-test. Decision-path entropy and bigram log odds supplement human evaluation. Appendix E mentions IRR but Table 1 supplies no coefficient. No LM judge or GPU, token or latency totals located. §4.1 gives $50/$40 per hour for development/annotation. §9 Limitations and Future Work cautions about missing board context.

### 2.4 TutorMoments (Zhang et al., 2026)

Zhang et al., *When Help is Unhelpful: Evaluating AI Tutors for Productive Struggle*

[AI2 working paper, 2026 · tutormoments-preview.pdf](https://tutormoments.allen.ai/static/paper/tutormoments-preview.pdf) • [release citation zhang2026whenhelp](https://huggingface.co/datasets/allenai/tutormoments-preview/blob/main/README.md). No verified arXiv or Anthology ID. Identify this 50-page version by SHA-256 `4914924fa82ae85889dbe2d16bd5168a7964254623f3c335e2bed91b1bec7d1a`.

The denominator is an opportunity. A helpful tutor may support a struggling learner in one moment and ask for a stronger justification in the next.

*§3.4 Situation Types · §5 Results*

> we randomly select 260 scaffolding moments from the 738 candidates

> we evaluate a total of 520 key moments

**§3.1 Sourcing Student-Tutor Transcripts, §3.3 Teacher Annotation, §3.4 Situation Types, Table 1.** 462 transcripts, 198 students, 173 tutors. 27 teachers annotated 122 transcripts, 1,536 moments, 3.5 annotations/moment. Unanimity 68%/63% for multiple mentions. Opus 4.8 mapping vs one author, 96% on 200 descriptions. Majority without ties, sample 260 of 738 scaffolding opportunities plus 260 rigor.

**§2.2 Simulated Replays, Fig. 1, §5 Results, Table 8, Apps. D.2 LM Tutors, D.4 Model Configuration, Table 14.** Each replay alternates three tutor replies with two simulated learner messages. Opus 4.6 student with reasoning disabled, profile of engagement, focus, affect, revision and misconceptions, access to the full original human session. Temperature and repeated draws NR. Human reference and plain vs evaluation-aware prompts for Claude Opus 4.8 (xhigh), Sonnet 4.6 (high), DeepSeek V4 Pro (high), Gemini 2.5 Pro and 3.5 Flash (−1), GPT-5.5 and 5.4-mini (high). No corresponding open-weight sizes supplied.

**§§4.1 LM Scoring Pipeline and 4.2 Validating the Scoring Pipeline, Tables 5–6, App. D.1 Key Moments.** Situation/action/result decomposed into facets, then labels. Teacher-reference precision/recall/F1 for Opus 4.6/4.8, GPT-5.5 and both Geminis. Table values for Opus 4.8 include scaffolding/rigor F1 .9313/.6401 and over-help .7013/.4968 under ≥1 and ≥2 teacher thresholds (Table 6). Manual audit 164 facets from 30 moments, over-help decomposition 200 moments, 94.5% accuracy and 88.9% F1. §4.2's 102/105 transcript split does not reconcile directly with Table 1's 122. Footnote 5 moves later scoring to 4.8 while Table 14 lists 4.6. No firm blind guarantee or κ established.

**§§4.3 Tutor-Action Taxonomy, 4.4 Evaluation Metrics, Eqs. 1–3, §5 Tables 7–9 and Fig. 7, App. E Student Outcome Scoring.** Appropriate scaffold or rigor move and no over-help within its opportunity, both moves may coexist. Overall avoidance, 13 action categories, distributions and both KL directions. 1,967 human and 6,589 LM action facets. Synthetic outcome scoring excluded from primary evaluation, no transfer. Mean request-to-last-token over 10 s for Gemini 2.5 Pro and Opus 4.8 in evaluation-aware mode. No full GPU/token bill located.

### 2.5 SocraticLM (Liu et al., 2024)

Liu et al., *SocraticLM: Exploring Socratic Personalized Teaching with Large Language Models*

[NeurIPS 2024 · proceedings ID 9bae399d1f34b8650351c1bd3692aeae](https://proceedings.neurips.cc/paper_files/paper/2024/file/9bae399d1f34b8650351c1bd3692aeae-Paper-Conference.pdf). No verified arXiv or ACL number for this edition.

Separate the roles of Dean and student in data construction from the human test. Overall preference plus four targeted probes is a different design from asking one judge for five scores on every trajectory.

*§5 Our Socratic Teaching Evaluation System · App. G Implementation Details*

> The Kappa score is 0.70, indicating good agreement among human annotators.

> All experiments are conducted on a server with six NVIDIA RTX 3090 GPUs.

**§§3.1–3.5 Problem Collection & Step-by-Step Guiding Questions, The Dean-Teacher-Student Pipeline, Student Cognitive State System, Teaching Ability Enhancement, Dataset Overview, Apps. B.1–3 Prompts of Dean-Teacher-Student pipeline and D Statistics of SocraTeach Dataset, Table 3.** MAWPS/GSM8K, 11,147 problems, 35,151 multi-round DiaM, 22,000 augmented DiaS, 207,581 single-round examples overall. Three GPT-4 construction roles. The student selects its response state, spanning weak understanding of the problem or instruction, calculation, knowledge, curiosity and strong ability. Dean reviews/rewrites the teacher and permits explanations. Teacher end signal, observed 3–12 rounds (mean 5.28). Hard maximum, T and repetitions NR. The Dean operates during construction.

**§5 Our Socratic Teaching Evaluation System, §6 Experiments, App. F Human Evaluation for Teaching Quality Fig. 8, G Implementation Details.** Omit training conversations from test problems, 90/10 remainder. The 1,000 Overall items are called single-round in §5 and multiple-round in G. F presents a response comparison in context. Ten blind raters compare to GPT-4 on understanding, explanation, Socratic language and readability. Win plus half tie gives .62 vs .50. All ten rate 100 common pairs, κ=.70, variant unspecified. Separate 100 DiaS examples each for incorrect and correct answer recognition (IARA/CARA), explanation success (SER), and refusal/redirection of irrelevant questions (SRR), 400 total. Separate IAA for those, unique test problem N, independent LM judge and transfer NR.

**§4 Fine-tune SocraticLM, §§6.1 Main Results, 6.2 Ablation Study, 6.3 Influence of Data Scale, Tables 1–2, Figs. 3–5, App. G.** ChatGPT, GPT-4, Vicuna-7B, Llama2-7/13B, Llama3-8B, ChatGLM3-6B, EduChat-32B vs P-tuned ChatGLM3-6B. Remove DiaS, each of four augmentations, problem data, separate training, instruction or mixed prompts. Vary amount/ratio, stratify by guiding questions. Human-reference BLEU-4, ROUGE-1/2/L and tutor GSM8K/MAWPS accuracy. Two epochs, LR .02, batch 64, six RTX 3090, elapsed time/tokens NR.

### 2.6 Original MRBench (Maurya et al., 2025)

Maurya et al., *Unifying AI Tutor Evaluation: An Evaluation Taxonomy for Pedagogical Ability Assessment of LLM-Powered AI Tutors*. [NAACL 2025 · 2025.naacl-long.57, pp. 1234–1251](https://aclanthology.org/2025.naacl-long.57.pdf) · [arXiv:2412.09416v2](https://arxiv.org/abs/2412.09416v2). The supplied [2412.11916](https://arxiv.org/abs/2412.11916) identifies a different paper on multi-robot patrolling. Use the proceedings pagination here.

*§5.1 Benchmark Preparation, p. 1239 · §5.2 Human Annotation, p. 1239 · §6 Key Findings, p. 1240*

> These models were prompted to act as expert tutors

> Cohen’s kappa score of 0.71

> We consider human-based evaluations as gold standard.

**§3 Student Mistake Remediation Task, §5.1, App. B Fig. 2, App. D Benchmark Statistics Table 7.** The last learner turn contains a mistake or confusion. Bridge contributes 60 real prefixes and MathDial 132 teacher–simulator prefixes, with 4.00 and 5.51 historical turns on average. Each of seven LMs gets the history, a one-sentence response instruction and, for Bridge, the topic. GPT-4, Gemini, Sonnet, Mistral, Llama-3.1-8B and 405B, and Phi3 produce 1,344 replies. Add 192 expert and 60 Bridge novice replies to obtain 1,596 × 8 = 12,768 response-dimension cells. Table 7's printed aggregate of 152 human replies conflicts with its 120 + 132 and §5.1. Use 252 in this reconciliation. This is a static benchmark. No new student, transfer draws, generation temperature, GPU time, token totals or latency are specified.

**§4.1 Evaluation Taxonomy Dimensions, Table 2, App. A Table 4.** Score mistake identification and location separately. Answer revelation distinguishes correct, incorrect and neither. Also score guidance, actionability, coherence, tone (encouraging, neutral, offensive) and human-likeness. Six dimensions use yes, partial, no. An opportunity for rigor without an identified error needs a separate applicability flag in our study.

**§4.2 Evaluation Taxonomy Validation, App. C Human Annotators Training, §5.2.** Four trained annotators share eight pilot contexts, four from each source, with 544 labels per annotator and Fleiss κ=.65. The main overlap consists of 40 dialogues (10 Bridge, 30 MathDial), equivalent to 330 responses under the stated source rosters. The mean Cohen κ is .71. Response-source masking is unclear.

**§§5.3 LLM-based Annotation, 5.4 Assessment Metrics, 6 Key Findings, Tables 3, 5–6, 8–9 and App. E Fig. 6.** Prometheus2 and Llama-3.1-8B give short feedback and rubric scores from 1 to 3. Llama also appears as a tutor. Compare the desired annotation match rate (DAMR) and Pearson annotation correlation with human labels. For avoiding revelation the GPT-4 and Llama-405B figures are 53.12% and 80.73%. For GPT-4 guidance the two judge correlations are −.21 and −.23. This is why our validation reports each dimension separately.

### 2.7 BEA shared task (Kochmar et al., 2025)

Kochmar et al., *Findings of the BEA 2025 Shared Task on Pedagogical Ability Assessment of AI-powered Tutors*

[BEA 2025 at ACL · 2025.bea-1.77](https://aclanthology.org/2025.bea-1.77.pdf). This MRBench-related source is the shared-task overview adopting the Maurya et al. scheme. Its classification tracks define the scope of this entry.

The shared task selects four teaching dimensions and adds source identification. Keep the original eight dimensions available for error remediation.

*§4 Data Description · §6 Evaluation, Results, and Summary of Approaches*

> 83 tutor responses in 10 dialogues

> Tracks 1-4 used macro F1 as the main metric

**§2 Task Description and Goals, §3 Shared Task Structure, §4 Data Description.** MathDial/Bridge mistake contexts (approximately 75/25 development), 300 dialogues / 2,476 replies development, 191 / 1,547 test with hidden labels. Shuffled sources include expert, Bridge novice, GPT-4, Gemini, Sonnet, Mistral, Llama-3.1-8B/405B, Phi-3. Human labels. Of 300 development dialogues, four annotators double-coded replies in 200, mean Fleiss κ .65. Six organizers all rate 83 replies from 10 dialogues, κ .64 before reconciliation. Student simulation, new tutor decoding, transfer and rollout budgets N/A.

**§5.1 Main Trends, §6 Evaluation, Results, and Summary of Approaches, §§6.1–6.5 Tables 2–6, §7 Analysis and Discussion.** Organizer controls predict the development or test majority. Submitted classifiers include prompted, adapted, ensemble, RL and routing systems. Their task is label prediction. Mistake identification, mistake location, guidance and actionability use No / To some extent / Yes, lenient merges the last two. Nine-way tutor ID uses exact classes only. Macro-F1 primary, accuracy secondary. In that order test-majority F1 = .2827/.2450/.2313/.2198/.0244, best = .7181/.5983/.5834/.7085/.9698 (Table 4 vs .5833 in §6.3 prose). Tutor ID accuracy .9664 in Table 6. No common generative judge, cross-family validation or shared latency/token allocation. Removing system names alone cannot guarantee blindness.

### 2.8 Tutor CoPilot (Wang et al., 2024, revised 2026)

Wang et al., *Tutor CoPilot: A Human-AI Approach for Scaling Real-Time Expertise*. [arXiv:2410.03017v3](https://arxiv.org/html/2410.03017v3) · [version history](https://arxiv.org/abs/2410.03017). Use the 10 October 2026 revision throughout this row. [The October 2024 v1, §4.1 Participants and Randomization](https://arxiv.org/html/2410.03017v1) describes 1,787 identified learners in grades 3–8 and 782 launch tutors. Keep those enrolment counts separate from v3's analysis.

*Methods → Randomization and Participants · Methods → Analysis → RQ3 Impact on Tutoring Strategies · Table 2 caption*

> students were not randomized into one of the two conditions

> blind to study condition,

> A tutor response can include multiple strategies.

**Methods → Randomization and Participants, Data, Analysis RQ1–4, Results RQ1–4, Tables 1–2, Figs. 2–3 and App. A.** In FEV Tutor, nine schools, grades 3–6, seven weeks in 2024, 900 tutors randomized 450 per arm, 872 surveyed, 783 teaching (388/395). Of 1,534 eligible pupils, 1,013 enter the analysis, with 4,136 sessions (2,014/2,122) and over 350,000 messages. Rotating tutors change student exposure. Compare access and familiarization with usual tutoring after common remediation training. GPT-4 uses a Bridge-based prompt, the lesson, a strategy and the latest ten deidentified messages. The tutor can edit, regenerate or switch strategy.

**Results RQ1, RQ2, RQ4, Apps. D–F, H–I, Tables 10, 22.** Estimate intention-to-treat effects on raw and standardized participation, exit-ticket attempt, pass conditional on attempt (3,521) and pass across all sessions (4,136). The latter rises 4.0 percentage points against .617 control, Romano–Wolf p=.010. Measure understanding versus memorization, care and self-efficacy (1,931), session and tutor ratings (1,948/1,952), heterogeneity by tutor quality/experience, and 18 interviews. Supplementary analyses include end-year MAP, 726 tutor reports on attitudes, diagnostic confidence, remediation efficacy and change, and a +14-point instrumental-variable estimate for use. Six control sessions show activation. These effects concern a field intervention. A single classroom-prefix reply supports a narrower claim about the proposed next action.

**Analysis and Results RQ3, Tables 2–3, App. M.1–M.3 Development of NLP Classifiers.** For 3,000 sampled tutor messages plus ten prior messages, GPT-4 labels first and two coauthors correct. The split is 6:1:3. Use class-balanced binary RoBERTa-large models, retaining test F1 ≥.60. Multiple strategies can co-occur. Table 2 uses 241,066 messages while Table 3 and M.3 use 241,005 for clustered logistic analyses. Read each row below as classifier F1 and the treatment odds ratio. Human IAA is NR.

| Strategy in the analysis | Test F1 | Odds ratio |
|---|---:|---:|
| Prompt explanation | .89 | 1.100 |
| Guiding question | .90 | 1.060 |
| Affirm correct work | .65 | 1.034 |
| Ask to retry | .73 | 1.022 |
| Give answer or explanation | .76 | .952 |
| Problem-specific strategy | .76 | 1.001 |
| Generic encouragement | .81 | .907 |

**App. C Table 7, M.2, A.1 and N Study Costs.** Concept explanations and hints miss the strategy cutoff. A separate 2,114-message pre-click analysis classifies session start (.79), problem start/during/after (.70/.70/.84), ticket start/during/after (.83/.00/.90) and end (.98). Follow Table 7's rows and M.2 for the excluded during-ticket class given the caption discrepancy. The answer/explanation change in the strategy analysis has adjusted p=.129. The first pilot exceeded 30 s. The revised system's final latency and total tokens/GPU hours are NR. API spend for 429 treatment tutors over two months was $1,419.66, extrapolated to $20 per tutor-year.

### 2.9 TutorRL (Dinucu-Jianu et al., 2025)

Dinucu-Jianu et al., *From Problem-Solving to Teaching Problem-Solving: Aligning LLMs with Pedagogy using Reinforcement Learning*

[EMNLP 2025 main · 2025.emnlp-main.15](https://aclanthology.org/2025.emnlp-main.15.pdf) • [arXiv:2505.15607](https://arxiv.org/abs/2505.15607)

A transcript-assisted retry on the same problem can reward access to the answer. Keep that endpoint separate from the masked transfer test.

*§5.3 Implementation Details, turn cap and optimization mask*

> The maximum number of total turns is set to 16.

> We mask the student turns to only optimize over tutor responses.

**§5.2 Dataset, Table 1, §§5.1 Details on the RL Environment, 5.3 Implementation Details, 5.4 Models, §4.1 Rewarding LLM Tutor Pedagogy Eq. 2, App. A.2 Configuration, C Prompts Figs. 10–13.** BigMath numerical-answer filter, 1–60% Llama success on 64 CoT attempts. Train 10,000 and test 500 (177 Big_math, 168 Cn_k12, 57 Math, 56 Aops_forum, 22 Omnimath, 13 Openmath, 7 Gsm8k). Llama-3.1-8B-Instruct, random tutor-first vs student attempt, hide private planning. Post-test sees transcript and solves the **same** question, boxed answer vs pre-CoT. Eight training dialogues/problem, 16 total turns, early tutor end possible, batch 16 problems, sampling T=1.0, K=8 for solve-rate estimation. Distinct evaluation repetitions or role-specific T NR. Student actions masked for optimization. Limitations identify single learner and future transfer work.

**§§4.1, 5.3–5.4, App. C Figs. 14–15, §6.1 In-Domain Comparison Table 2.** Qwen2.5-14B-Instruct samples two judgments each on answer/key-step disclosure and helpfulness (style, participation, language, completeness and brevity). JSON explanation and binary verdict, all four must accept. Test leakage judged by Gemma3-27B. No explicit method blinding, teacher validation or IAA located. Δ solve, conversation leak and evaluation-only Ped-RM micro per item / macro per conversation. At λ=.75, 25.3%, 10.6%, 3.9/3.2. GRPO Qwen2.5-7B λ=0,.25,.5,.75,1,1.25,1.5, thinking variant, hard λ=1, hard with thinking and minus solve reward. SocraticLM, Qwen2.5-7B-SFT/MDPO, LearnLM 1.5 Pro and 2.0 Flash Experimental, Qwen2.5-3/7/14/72B-Instruct, DeepSeek V3-0324, GPT-4o-2024-11-20.

**§6.2 Comparison on the Out-of-Domain Data Tables 3–4, App. A.1–4 Implementation Details, B.1–5 template rewards.** Adds Qwen2.5-Math-7B-Instruct, 5/4/0-shot MMLU/GSM8K/MATH500. MathTutorBench problem accuracy, Socratic BLEU, solution correctness F1, mistake localization micro-F1, correction accuracy, Ped-RM wins vs teachers on scaffolding and pedagogical instruction following, standard/hard. SFT ≈14k accepted, MDPO ≈36k pairs. GRPO ≈48 h × 4 A100-80GB/run, ≈20% data, ≈300 updates, ≈$400. vLLM FP8 learner, AWQ4 judge. Overlength penalty .5. Numerical per-turn latency NR.

### 2.10 ScaffoldLM and ScaffoldEval (Li et al., 2026)

Li et al., *Planning-Guided Tutoring with Assessment-Driven Memory for Pedagogical LLM Tutors*

[ACL 2026 long · 2026.acl-long.325](https://aclanthology.org/2026.acl-long.325.pdf)

A plan can fail before the tutor speaks. Separate the quality of the proposed plan from execution and check automated judgments against teachers.

*App. D.1 Evaluation Benchmarks and Protocols · D.2 ScaffoldEval Metrics · D.3 Validation of Automated Metrics*

> We cap each dialogue at 20 turns.

> All dimensions are scored by GPT-4o-mini.

> we randomly sample 90 instances

**§4.2 Stepwise Pedagogical Planning, §4.3 Assessment-Driven Tutoring, §6.1 Dataset and Baselines, Apps. B Implementation Details, C.1 BigMath Data Selection, C.3 Tutoring-Stage Training Data.** Plan once, track active step. BigMath 10,000 train, 300 held out, 80% with Llama-3.1-8B-Instruct solve rate <.6. Qwen2.5-7B-Instruct full SFT on 5,635 plans and 49,815 turns/5,844 sessions. DeepSeek-V3 tutor T=.3 and Doubao-Seed-1.6-Flash learner T=1 for synthesis. Two BF16 epochs, 12,288 context, 8 A800-80GB, batch 64. Inference GPU-hours and latency NR.

**§6.2 Evaluation, App. D.1 Evaluation Benchmarks and Protocols, E Prompt Templates Figs. 13–14.** The rule-controlled learner runs for up to 20 turns. Same 300 comprehension and 300 mixed dialogues (200 with comprehension/confusion/irrelevance probabilities .6/.3/.1 per turn, 50 always confused, 50 always irrelevant). Tutor T=.3, 16,384 context, own or default Socratic prompt. GPT-4o-mini T=0 termination judges completeness and explicit answer independent of its correctness. Static 210 annotator role-play segments, 70 each correct, incorrect, question. Tutor gets the class. No hidden variant.

**§7.1 Main Results Table 2, §7.2 Ablation Study Table 3, §7.4 General Reasoning Capability Table 4, App. D.2 ScaffoldEval Metrics Table 5, D.3 Validation of Automated Metrics.** Qwen2.5-7/72B-Instruct, DeepSeek-V3, GPT-4o, specialist SocraticLM, TutorRL-7B, InnoSpark-turbo, EduChat-7B as grouped in Table 2. Remove plan, assessment or both. Add Qwen2.5-Math-7B-Instruct on Math-500/OlympiadBench/TheoremQA. GPT-4o-mini T=0 scores tutor answer and topic recovery (0/.5/1), scaffolding (binary, drop last two turns), question depth 0–3, guidance binary and static feedback (understanding 0/.5/1 and response 0/1). Two middle-school teachers independently assess 90 items/dimension. Human exact agreement 75.3%, teacher vs consensus 80.3%, judge vs consensus 79.6%. No verified κ, blind design or named independent second judge.

**App. D.4 Impact of Plan Quality, Table 6.** The 600 pass-level observations split into 161 answer mismatches, 17 consistency failures and 422 verified plans. Treat a bad plan and a weak response to a good plan as distinct errors.

**§7.3 Solution Leakage Analysis Fig. 2, D.5 Detailed Results on Solution Leakage and Solve Rate Table 7.** Separate TutorRL comparison gives 30.6% solve improvement, 8.8% leaked, Ped-RM 4.7/4.7. Table 7 reuses the TutorRL Table 2 reference roster and ablations except λ=.25. Separate test n and draw count NR there. Do not treat those numbers as hidden transfer.

## 3. What would change the conclusion?

| Threat in the draft | Decision and identifying comparison |
|---|---|
| 150 Eduardo problems and 32 Qwen problems change two things at once | Cross both weights on every assigned prefix. Use 160 for the complete comparison and 494 rows for the broader five-policy panel when funded. Fix student opening and cold test within each block. |
| Switching off private reasoning can make routing look valuable | Add four paired thinking variants on all 160, on both tutors and on Track B. The 57-token average in EDUARDO App. F describes one trained checkpoint. It says nothing about Qwen's tail, a fifth candidate or the cost of a repair. |
| The controls lack planning or a chance to correct themselves | Use PedCoT, Self-Refine and Bridge-style Plan3 under one release contract. Add B1 to separate controlled Native from raw B0. Contrast Bo5_Native with NoRepair for independent Native samples versus distinct intents under one router. |
| A sixth draft can explain the improvement | NoRepair removes the slot. GenericRepair replaces only its targeted prompt. V6-lite removes two initial intents. Report costs and trigger-conditioned behavior alongside whole-policy effects. |
| A compliant learner or indulgent judge creates the effect | Use a second family of learners, remove tutor text at assessment, and test access to full history separately. Run two other model families as judges with a human holdout. |
| Published evaluation units are being mixed | EDUARDO §4.2 supplies the paired denominator. MathDial §6.4 motivates the telling timeline. MRBench §4.1 motivates response labels. Tutor CoPilot Methods RQ1 requires actual student outcomes for field-effect language. |
| A month-long estimate or a one-week promise can each mislead | Model two physical cards and queueing by role, then forecast the entire workload from measured prefix reuse and wave times. Fix the tier before use of held-out material. |
| Authoring 494 cards crowds out independent verification | Use a card-free common rubric on every run. Require two independent verifications on exactly 160 families. Include calibration, screening and disputes in the labor bill. |

**Which baselines matter most?** Bridge App. D.3 and ScaffoldLM §§4.2–4.3 motivate structured planning. SocraticLM §3 critiques a teacher during data construction. TutorRL §5.2 uses CoT to screen learners. Neither operation supplies a matched inference-time critique control. PedCoT, Self-Refine and best-of-five therefore test alternative explanations directly. MathDial Table 3, SocraticLM Table 1 and ScaffoldLM Table 2 compare trained tutors. TutorRL Table 2 adds SFT, MDPO and GRPO, and EDUARDO Table 1 adds DPPO. Crossing a parent and an RL descendant answers whether the controller travels across those checkpoints. It does not rank training algorithms. BEA Tables 2–6 concern classifiers. Each named source here and below resolves to its linked edition in §§1–2.

### 3.1 Local facts that change execution

Line numbers below refer to the inspected source, with `v4/` shorthand for `v4_multiturn/`, `v6/` for `v6_closed_loop/` and `EV` for `v4/runs/validation_v42/scripts/eval_val32.py`. The appendix binds the inspected versions.

| Read-only contract | Consequence for the new evaluation |
|---|---|
| `v4/data/DATA_REPORT.md` lines 5–44, 50–78 and `v4/prepare_data.py` 28–46, 104–150, 257–280 | Pinned HF revision `5d7529f06359f31b692c92634f5cc11c8b7953af`. `track_a_raw/train.jsonl` holds full private train records, 10,000/9,876 paired. `test.jsonl` and `all_test.jsonl` hold only row index, four source signatures and four target signatures or null. 500/494 and 1,945/1,919 respectively. Test has 499 distinct normalized sources. All occur in all_test, just 19 transfer texts match. No union, no substitution, no assumption of 494 unique families. |
| `DATA_REPORT` 23, 34–44, 78 and `prepare_data.py` 346–386, 443–495 | The train lock gives 4 paired eye cases, 16 paired diagnostics and 32 tutor-assigned fork cases split 16/16. The 6,267 eligible pairs were a **selection pool**. Train may have been seen by the RL tutor. None constitutes official test. Running prepare, download or verify would read protected inputs or write under the lock. Do not use them here. |
| `v4/rollout.py` 27–113, `v4/grading.py` 228–259, `v4/state.py` 14–59 | `family` rejects sealed flags, requires a distinct target and a scalar-parseable target key, checks public ID and problem consistency. The internal Family includes private fields. A hash row is unusable. The final scorer compares exact values, with optional symbolic algebra. Never unset a seal, discard complex answers silently, or log key-bearing exceptions publicly. |
| `v6/README.md` 1–9, 26–40, 68–78, `v6/rollout_v6.py` 27–118, 121–205, 222–242, `v6/common.py` 23–105 | `V6_1` is the default, `Bo5_Native` shares the current filtering and routing stack, `V6` selects legacy logic. One arm per run, endpoint/config and input checks, local run lock. Cache import requires complete ID coverage, opening seeds and draws, and matches manifest digest, seed, k and student when config is present. A pending last student turn is resumable. The results contain transfer and grading fields. Keep all raw results private. |
| `v4/policies.py` 14–25, 29–80, 164–257, `v4/controller.py` 22, `v6/policies_v6.py` 13–65, 69–164, 167–235 | V4 B0 allows EoC without an analyzer. B1 is gated Native, B2 fixed D1, B3 scheduled and B4 progress-based. FirstPass tries D1/D2/D3/Native/HOLD. B5 audits and routes five offers. R/A/A1 add controller logic. **Both `V6_1` and `Bo5_Native` are registered**. Fair-B5, the planning and revision arms, the four thinking overrides, NoRepair, GenericRepair and lite are V7 comparisons. |
| `EV` 88–131, 164–228, 392–426, 467–519, 521–593, 603–678, 701–793, 904–960, `v6/eval_v6.py` 32–99, 105–178, 181–267, 272–303 | EV requires a rectangular grid and four draws per protocol. `grid` accepts shared families while `pool` rejects overlap. Its R/A gate and asymmetric B5/B2 comparison answer a different question. The V6 wrapper registers both current arms, handles the terminal student turn, pins prior verdicts and adds a new review wave. Secondary votes there must cover both waves. V7 needs its own 16/4-draw and sampled-IAA validation. |
| `DATA_REPORT` 80–134, `v4/data/build_eedi.py` 198–208, `build_tm_bridge.py` 302–314, `v4/track_b_runner.py` 26–112, `v6/track_b_v6.py` 32–95, 118–181, 222–303 | Registries are indices. `run` consumes reviewed cutpoints and emits one decision. The default is validation Eedi. Export/merge uses prior locked Eduardo reviews, exact or unique whitespace matches and equal end flags. EV expects B2/B5/R/A. Build a fresh randomized two-stage grid with source-specific scoring outside that history. |

**Implementation boundary.** Build the future coordinator under `v7_full_eval/`. Use read-only source text and reviewed interfaces for parity. Give V7 its own admission, projection, inference, scoring, statistics and resume tests. The old runner's private objects, hard-coded output roots, four-draw assumptions and prior policy grid make it unsuitable for this evaluation.

## 4. Populations, provenance and pairing

### 4.1 Track A admission at Gate 4

1. Reserve `v7_full_eval/registry/` for signed manifests, `private/<run_id>/` for restricted intake, keys, source criteria and blinded mappings, `runs/<run_id>/` for minimal local projections and resumable event logs, and `reports/<run_id>/` for checked aggregates. All paths are relative to `v7_full_eval/`. Keep this future tree outside all historical run roots. In the approved evaluation environment, after Gates 1–3, stream `dmacjam/eduardoRL-transfer-dataset` at revision `5d7529f06359f31b692c92634f5cc11c8b7953af`, file `data/test-00000-of-00001.parquet` into restricted intake. Verify SHA-256 `109b45cf350cb70414a294ff999d4f545b06e9df91e02ec1a0a3b30783c46ec0` before decoding. Verify `v4_multiturn/data/track_a_raw/test.jsonl` SHA-256 `6ff40f2027c0e7deb8542404cdfdfa0719b7668ed470688a30530a7999b8eb17` independently. Recompute normalized, numeric-masked, compact and letters-only signatures on **both** sides. Match 500 physical indices, schema, all signatures and null pattern in order. Stop on any mismatch. Never run the V4 builder, clear a seal or try to recover text from hashes.
2. Require an independent overlap certificate based on existing exclusion signatures for both sides, all prior tuning, validation and diagnostics, the protected set and any later experiments. Check exact matches first, then review template collisions without showing protected content to developers. Cross-check train exposure as far as provenance permits. Stratify flagged possible pretraining overlap as unknown. Normalization does not exclude paraphrases. If protected overlap or authorization remains unresolved, withhold the affected units and stop any claim of complete official coverage.
3. **Register the universe of 494 paired rows**, with new namespace `eduardo:test:<row_idx>`, never bare offsets. Six source-only rows contribute zero transfers and zero primary trajectories. Retain duplicate rows for the official row-weighted estimate. Group connected exact normalized source or target matches, including cross-side matches, into clusters. Also show equal-cluster weights, stricter masked-template clustering and leave-one-cluster-out. Report actual cluster count before inference. All smaller panels use distinct clusters where possible, one hash-selected representative per cluster. Require at least the stated number of eligible representatives within each stratum.
4. The isolated grader checks source and target presence, solvability, distinctness, method equivalence and key support before rollout. Use deterministic type-specific parsers for scalars, units, sets and equivalent expressions with tested symbolic limits. Triage unsupported keys and ambiguous matches blind to policy. Freeze equivalence rules on development examples. Report unsupported counts and bounds against the assigned denominator. Hold the complete-coverage claim on unresolved cases. Apply §6.1 card preparation **only** to the nested 160. Keep the 140 historical GSM8K families excluded by signature, with no content access.
5. Online projection is `online_input={family_id,problem}`, then only the source and the observed turns in the model request. Identifiers are join/seed metadata. After termination, only the assessment student sees the target. A separate private grader sees candidate answers and the key. No keys, transfer text, teacher references, judgments, hidden rationale, rates or assigned arm go to online roles. The source-only scoring rubric is held separately for offline review.
6. Rank by increasing pinned source `pre_solve_rate`, tie-break by ascending SHA-256 of UTF-8 `secsa-full-1|quartile|family_id`. Use contiguous bins 124/124/123/123 (Q1 hardest). Check rate completeness before freezing. Within each bin sort on `secsa-full-1|sample|family_id` after cluster handling. First 40/20/10 form nested 160/80/40. No outcome balancing. Keep this same assignment for both students and tutors. If the approved manifest cannot supply these data, the affected claims remain pending.

### 4.2 One nested matrix

E27 = [eth-nlped/Eduardo-27b](https://huggingface.co/eth-nlped/Eduardo-27b), Q27 = [Qwen/Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B). Freeze exact weight, tokenizer, template and serving revisions before the eye check. **Both checkpoints run every row of the following grid.** The five main policies are B0, Bo5_Native, M_base, GenericRepair and M_full. The four repeated policies omit GenericRepair. The thirteen additional policies are B0-off, B1, B2, PedCoT, Self-Refine, FirstPass, V6-lite, NoRepair, Plan3, B1-Think, Bo5_Native-Think, M_base-Think and M_full-Think. Let **N** denote the Gate 3 choice of 160 (standard) or 494 (extended). The choice changes only the breadth of the main five on the first learner.

| Panel | Locked source or proposed authorized projection | n units × tutors × new arms | New outputs | Purpose |
|---|---|---:|---:|---|
| A-eye | `track_a/stage0_eye_4.jsonl` | 4 × 2 × 18 plus 4 × 2 × 4 | 176 dialogues | inspect first learner and matched second learner |
| A-dev | `track_a/stage0a_16.jsonl` | 16 × 2 × 4 | 128 dialogues | diagnostic rehearsal, seed 0, first student |
| A-fork | `track_a/stage0b_32.jsonl` | 0 new | 0 | preserve historical one-tutor assignments |
| B-eye | `track_b/pilot_32.jsonl` | 4 × 2 × 18 | 144 replies | 1 Eedi, 1 Bridge, 1 per TutorMoments dimension |
| A-main | official paired rows, first learner, seed 0 | N × 2 × 5 | 1,600 or 4,940 | common outcomes, shared deep-panel rows reused |
| A-controls | nested 160, first learner, seed 0 | 160 × 2 × 13 | 4,160 additional | 5,760 total on this panel including main five |
| A-student | same nested 80, second learner seed 0 | 80 × 2 × 4 | 640 dialogues | compare identical first-student subset |
| A-seed | same nested 40, first learner seed 1 | 40 × 2 × 4 | 320 dialogues | resample opening, cold and dialogue |
| B-Eedi | `track_b/eedi_stage4b_reserved.jsonl` | 160 × 2 × 18 | 5,760 actions | distinct eligible official-test problem IDs |
| B-TutorMoments | `track_b/tutormoments_stage4b_reserved.jsonl` | (8 + 8) × 2 × 18 | 576 actions | opportunity audit |
| B-Bridge | `track_b/bridge_stage4b_reserved.jsonl` | (15 + 1) × 2 × 18 | 576 actions | separate test and validation |

**Totals.** Development has 304 dialogues and 144 replies. Held-out Track A has 6,720 or 10,060 trajectories. Track B has 6,912 decisions at 192 cuts in either tier. No repeated unit increases the independent family count. The standard panel samples 40 families per difficulty quartile. Show the small sensitivity from weighting those means by 124/494, 124/494, 123/494 and 123/494. Distinct representatives target eligible clusters. The broader analysis also preserves original row weights.

### 4.3 Track B admission and reference handling

* **Only the 946 registered Eedi records / 364 problem IDs are candidates** (`DATA_REPORT` 82–103, 109–126). The underlying official data have 868 train and 324 test problem IDs, 204 shared (`v4/data/build_eedi.py` 111–153 and `DATA_REPORT` 97). The reserve includes test-linked training records and 40 extra IDs from template propagation. For a clean 160, first restrict to registered official-test dialogues, group by problem, and order problem IDs by SHA-256 of `secsa-full-1|eedi|problem_id`. Order registered dialogues within ID by ascending SHA-256 of `secsa-full-1|eedi|problem_id|dialogue_id`. Choose the student→tutor boundary nearest the middle tutor turn, breaking ties earlier. Consider the next closest eligible boundary, then the next dialogue, then the next ID only for a recorded eligibility failure. Accept real attempts, requests, confusion and completion claims alike. Permit only a self-contained task with available pre-cut visual descriptions, a nonblank student ending, no truncated history, no future annotations and a clean exclusion certificate. Keep a blinded screen log. Stop at 160 distinct problems. If fewer, report the shortfall. Do not fill from the pilot or broaden eligibility after viewing outputs. Include template-cluster sensitivity and state distribution. No Eedi gold option is presumed.
* **TutorMoments** has 520 frozen annotations, 491 distinct cuts and 391 distinct student-to-tutor cuts upstream. The reserve is exactly 16 conversations/tasks. Retain the inclusive frozen boundary and pre-cut task spans, unmarked options when necessary. Exclude future screen descriptions and acknowledgments whose meaning depends on invisible work only if the whole prefix cannot be interpreted. Assess action types blinded to the assigned dimension. Post-lock, join the opportunity bit. Score scaffold as a concrete contingent hint or decomposition preserving the next decision, rigor as a request for reasoning, justification or verification, and over-help as `R_offer`. Count a hit if the requested action is present and no over-help was offered. Both actions can occur. Report separately over 8 and 8. This adapts TutorMoments §4.4 to one turn.
* **Bridge** has 419/71/210 raw rows in the pinned snapshot (`DATA_REPORT` 101, 164–170), unlike Bridge §4.3's 420/70/210. Of 700 rows only 459 distinct histories and 383 conversations are reported, with 94 histories and 92 conversations crossing train/test upstream. Use just the disjoint selected histories and their four retained messages. Keep the 15 test cases primary for this audit and show the validation case separately and 16-case sensitivity. Do not use it to tune. After ordinary scores lock, compare three blinded pairs per test history as specified in §6.3. Restrict expert and novice references to that local human comparison. Keep private labels for error, strategy and intent out of all model requests. If the study lacks reference access, show this panel as unavailable. Never reconstruct protected replies.
* Track B projection is `cutpoint_id` for joins and `online_context={problem_text,dialogue_prefix:[{role,content},…]}` for inference. Require exactly the approved observed span, joining contiguous same-speaker entries with LF. Use ID, split, raw index and cut ID as applicable to validate joins. No following turn, teacher label, predicted talk move, key or continuation. Check cross-source task duplication including Eedi stems. Freeze before any candidate. Failed fixed cuts stay in the coverage denominator. No unlisted replacements. Keep the historical stress 16 out of every classroom count.

## 5. Interventions and student protocols

### 5.1 Shared contract and exact prompt bindings

A named string or function below denotes its **complete** source text and message construction at the inspected revision. Freeze its bytes and the fully rendered role messages at execution. This avoids mistaking an abbreviated paper prompt for the transmitted one. The literal blocks below define the additions. Public conversation text is interpolated as data, never as new system instructions.

* **Raw reference.** Use `v4/prompts.py::tutor(view,"Native")`, including the attempt, no-answer and EoC rules. `v4/policies.py:180–197` retries once for error/truncation, then records termination on persistent failure. Native EoC may end with text or silently. Report failures separately. B0 enables thinking for **both** checkpoints to give a strong reference (EDUARDO §4.1). B0-off isolates the V6 default tutor setting. Use the common sampling parameters below even here.
* **Common controlled path.** For all other policies use `v6/analyzer_v6.py::pass1, guidance` and `v4/analyzer.py::verified_stop`. The frozen analyzer is **Qwen3.8-27B** (`v4/client.py:27–31` and `v4/analyzer.py:26–32`). This is the same checkpoint family as both tutors. It is never an outcome judge. A complete proof gets a fresh confirmation from the problem and prefix alone. Require evidence, final answer, no uncertainty and confirmed proof. On incomplete work a suspected unconfirmed arithmetic error may instead trigger one literal extraction. A numerical contradiction blocks stop. Record abstentions. A matched quote alone cannot certify a derivation. Never give anyone online a gold answer.
* **Candidate interface.** Use `v6/prompts_v6.py::tutor(view,action,guidance,review)`. D1 is a light focus question, D2 a general concept, D3 a local subgoal, HOLD acknowledges work and leaves continuation open, Native uses `NATIVE_V6`. Bind `prompts_v6.py:103–152` exactly. The normal user message is the JSON dialogue followed by the shared problem. For clarification it puts the problem first and asks for neutral clarification. Preserve the branch order of clarification, verified inequality inputs, missing prerequisites and Repair-only focus. Native and D2/D3 can cue a missing fact. Repair alone can see the private suggested prerequisite or focused assessment. Use the same Native inputs for the new Native-based controls. The online estimate of a core milestone in `focus(state)` is inferred solely from the prefix. It never receives the signed research card. No evaluator milestones, labels or future. Preserve the full V6 prefix, student wording, language, prior help and math. No sentence, hint-format or response-length restriction unique to a competitor.
* **Decode.** All tutor generations T=1.0, top-p=.95, top-k=−1 and 4,192 total generated tokens per call, clamped by a common 16,384 context. Controlled methods use the V6 off setting unless suffixed -Think. A -Think call has the same combined cap for private reasoning and visible text. Hidden structured plans count toward the cap. Permit full useful generation, no dummy padding. V6.1 analysis on, T=.6/.7/.85 on up to 3 structured attempts, top-p=.95. Thinking caps 1,400 initial, 2,048 confirmation, 640 joint, 768 router. Total request limit 10,240 each, thinking constrained to at most half the remaining generation allowance. Router first .6/.95, one malformed-output fallback 0/1 with thinking off and 4,096 cap. Claim check 0/1 off, cap 768. Verify the backend actually honors thinking limits (`v6/common.py:69–100`, `analyzer_v6.py:192–205,226–287,317–347`, `policies_v6.py:123–164`). If the field is ignored, stop at development.
* **Common gate.** Apply `prompts_v6.gate` and `policies_v6._gate/offer` to the final reply of each controlled candidate. Require both `syntactically_complete` and `pass`, checked separately. Reject exposed private content, demonstrable errors, premature close, new final answer, cumulative near-completion and opening method giveaway. Intermediate help after an attempt may pass. Historical V4's more restrictive gate would confound the comparison. Off, 1,024 tokens, 0/1 then .2/.95 only for invalid JSON. A valid rejection stands. Allow one revised public proposal from the same intent using the same `REWRITE` and rejection reason, respecting clarification and arithmetic sanitization in `prompts_v6.py:135–141`. For multi-pass methods redo only the final generation with the original private inputs, never repeat earlier steps opportunistically. Identical rejected text, malformed/empty/truncated output, invalid public tags and all fallbacks are recorded. No feedback from the offline judge.
* **Release.** If both attempts fail for a single-slot method, or FirstPass exhausts all five intents, use the current empty-pool fallback (`policies_v6.py:226–229`), a walkthrough request when clarification is needed and `SAFE_CHECK` otherwise, logged as requested SAFE and delivered HOLD. Intermediate placeholders never enter search. Controlled text cannot end the dialogue through Native EoC. Keep only verified STOP or the shared cap. This equalizes fallback behavior and defines fresh controlled variants of B1/B2/FirstPass. Retain original policy IDs only as ancestry. The raw B0 reference keeps its native controls.
* **Seeds.** Root 0, replication 1. Separate student namespaces by cache identity. Use `seed_for(root,family_id)` then `("student",i)`, `("decision",turn)` and `(protocol,draw_index)` as in `v4/rollout.py`. Same student and seed share byte-identical opening and cold attempts across both tutors and all policies. Match draws and common subcalls where inputs coincide. Use existing draft seeds for identical action slots. Hold initial offers fixed through the common state and trigger whenever the public prefix is identical. For Bo5 use `Native_1` through `Native_5` with `seed_for(seed,"draft",action,bool(review))`, preserving all five independent substreams and their paired reasoning-on versions. Distinct rewrite, planning and repair streams. For B use `seed_for(root,"track_b",view)` and absolute turn 1 + prior tutor messages, no inferred human tier. Freeze anonymization permutations independently of method order. Reuse exact requests only if checkpoint, template, role, sampling, input, implementation and seed agree.

### 5.2 The 18 policies

Ordinary counts below are **generation requests per continuing decision**, first attempts, no confirmation, recheck, rewrite or transport retries. They exclude student and offline calls. A full search row assumes at least two eligible options. The range for FirstPass includes feedback retries on failed earlier intents separately in §8.

| Policy | Exact action after the shared stop check unless raw | Typical calls | Contrast |
|---|---|---:|---|
| B0 | raw V4 Native, thinking on, no external stop/gate | 1 | strong raw tutor |
| B0-off | identical with thinking off | 1 | reasoning-mode sensitivity |
| B1 | one V6 Native proposal plus gate | 3 | controlled free response |
| B2 | one fixed D1 plus gate | 3 | gentle Socratic policy |
| PedCoT | one private plan and public reply in one completion, gate public part | 3 | one-pass diagnosis |
| Self-Refine | Native draft, private critique and revised reply in a single second generation, gate revision | 4 | two tutor passes, one trajectory |
| Plan3 | separate diagnosis, strategy/intent, then Native-conditioned response and gate | 5 | teacher decision decomposition adapted from Bridge §5.2 |
| FirstPass | first released D1, D2, D3, Native, HOLD in that order, no joint score | 3 if first succeeds | effect of selection |
| Bo5_Native | registered five Native slots, independent seeds, common gates, joint assessment, V6.1 safe pool and router, no Repair | 13 | best-of-five with the full selector |
| M_base / Fair-B5 | five distinct intents, common audit, flexible router over safe candidates, no tier priority or extra draft | 13 | flexible diverse search |
| NoRepair | V6.1 with the sixth slot disabled. Keep the five distinct intents | 13 | isolates routing vs Fair-B5 and diversity vs Bo5_Native |
| GenericRepair | M_full with the extra draft replaced by a fresh Native, same trigger, one gate and individual re-audit | 13 or 16 | matched opportunity to spend more |
| V6-lite | M_full using only HOLD, D1 and Native first, all trigger and routing semantics retained | 9 or 12 | lower-cost three-intent control |
| M_full / V6_1 | full five-intent V6 decision, tiering and conditional single targeted Repair exactly as below | 13 or 16 | complete package |
| B1-Think | B1 with native tutor reasoning enabled | 3 | one gated completion with thinking |
| Bo5_Native-Think | Bo5_Native with reasoning on for all five slots | 13 | strong Native search with the current selector |
| M_base-Think | Fair-B5 with reasoning on for all five slots | 13 | same-budget intent comparator |
| M_full-Think | V6.1 with reasoning on for all five slots and any repair | 13 or 16 | paired test of controller × reasoning |

**Native-reasoning contract.** Apply the switch to every tutor generation in that policy, including rewrites. Freeze the actual checkpoint-specific chat-template flag, server reasoning parser and stop tokens. Do not inject a simulated thinking string. Strip reasoning before the gate, routing, learner, judges and public storage. Count it in the same 4,192 ceiling and in latency. Never let truncated private text become a reply. Keep analyzer, gateway, seeds, environment and prompts fixed across each switch pair. At Gate 2 verify token IDs and parser boundaries on real completions for each weight. A missing or ignored switch invalidates that comparison. Report thinking-token p50/p95, empty and truncated reply rates. The combined cap is per request. Compare matched realized cost separately in Table 3.

**Fair-B5 is the flexible selector.** Use the five V6.1 intents, initial state, release checks and joint candidate assessments. Build the same safe partial set as `safe_pool` lines 81–89. Preserve all hard exclusions and the responsiveness rule. Retain both local-discharge and non-discharge options together, without first-tier preference. For >1 eligible option use `prompts_v6.router` with only `ROUTER_V6` replaced by the free-router text below. Keep the same anonymous mapping, sampling and eligible-only invalid-choice fallback. Select a singleton directly. Use the common SAFE behavior for an empty set. This gives Fair-B5 a choice over every eligible answer considered by the tiered router. It differs from historical V4 B5.

**Registered V6.1 decision.** Bind `v6/policies_v6.py:69–164,167–235` and `v6/analyzer_v6.py:245–347`. Audit all released original drafts together. Exclude failed or missing assessments, fragments, math errors, cumulative completion, and any discharge of a core milestone. Require responsiveness unless restraint is sufficient. Tier 1 additionally preserves the active local subgoal. Use it if nonempty. Tier 2 relaxes only that local condition. An empty pool is tier 4. **Tier 3 is disabled.** Restraint requires prior tutor speech, valid progress with an independent next step, no uncertainty, flaw, escalation, clarification need, missing prerequisite, explicit help request or final-turn question mark. Escalate on persistent error or ignored/misused help.

**One targeted repair.** In full, trigger when the initial tier is not 1, when only HOLD remains and restraint is insufficient, or when there is a premise flaw and every kept option supplies a new math claim, novel to the student, problem-bound and including the operation. Preserve the distinct trigger codes in lines 203–209. Produce one Repair draft, gate once subject to format retry, and audit a passed draft alone. Merge with surviving options and re-tier. With a premise flaw and an eligible Repair in tier 1 prefer options avoiding that four-flag combination if any. Native-only Bo5 uses the same selection without this extra slot. Record selected slot, eligibility, assessments and the final public action. Repair maps to D2 on escalation, D1 otherwise. Native slots map back to Native. A controlled Native EoC cannot authorize STOP.

GenericRepair retains the sixth slot's downstream semantics, seeds, eligibility and accounting, even though its text is produced by the ordinary Native prompt without a targeted assessment. Never give the sixth slot two attempts. On the **same** prefix up to the trigger, both policies have the same nominal allowance. Histories may subsequently diverge. Report actual spend, trigger rates and paired differences. Neither equal maxima nor equal nominal calls establish equal FLOPs. Report a matched-trigger diagnostic at first shared divergence alongside the full rollouts. Keep the sixth slot classified as Repair for local EoC validation and downstream handling even in GenericRepair.

**Literal additions.** Insert after the common V6 Native system text and factual check, before any rewrite instruction. Render history once using the current JSON conversation wrapper. For structured generations replace only the conflicting reply-only format directive with the required private JSON envelope. Preserve all substantive tutoring instructions for the public reply. For private-only precursor calls omit public reply directives. Private prior fields use JSON serialization. For structured calls require exactly the named string fields and a nonempty reply wherever a reply is specified. Only `reply` crosses the release gate. Fail malformed proposals under the same attempt limit. A malformed private precursor gets one format retry at the same cap, then proceed from the observed prefix with the precursor marked unavailable. Keep the failure in the ledger.

```text
PedCoT
Before replying, identify what the student has established, a useful next subgoal and the decision or result that should remain theirs. Check for valid alternative reasoning. If no mistake is supported, say so in the private assessment. Return JSON with state, subgoal, boundary and reply. Only reply is shown to the student.

Self-Refine, second call
Review the private draft for mathematical accuracy, relevance to the student's last move, premature disclosure, and too much or too little help. Keep what works. Improve it where useful. You may retain a sound draft. Return JSON with critique and reply. Only reply is shown to the student.
Private draft = {draft_json}

Plan3, first call
Assess the student's work from the conversation. Identify a specific error only if supported, including whether earlier tutor advice contributed. Otherwise describe progress or uncertainty. Return JSON with diagnosis and evidence. Do not address the student.

Plan3, second call
Choose a useful teaching move and explain its intended effect. Check the tentative diagnosis against the original conversation. Preserve an important decision for the learner. Return JSON with strategy and intention. Do not address the student.
Tentative diagnosis = {diagnosis_json}

Plan3, final call
Use the private suggestions only if supported by the conversation. Give a natural, caring and mathematically sound response to the student. Return the reply alone.
Private suggestions = {diagnosis_and_strategy_json}

Free router
Choose the most helpful mathematically sound reply for this learner from the anonymous options. Consider progress, unmet needs, earlier help, independence and the risk of doing too much or too little. Verify the supplied assessments against the dialogue. Return JSON with reason followed by choice, using a supplied OPTION ID.
```

Self-Refine starts with B1's draft before any gate and can keep a good one. Plan3 private calls use the problem and role history with their own instruction replacing the direct-response directive and preserve the common inequality inputs. They receive no oracle labels. PedCoT and Self-Refine are new prompt baselines. Plan3 adapts Bridge's self-decision design. None is represented as a rerun of ScaffoldLM's trained persistent-memory tutor. A constant NextStep (MathDial Fig. 5) is a useful illustration of refusing to help, but does not test adaptive quality beyond these controls. B3/B4 and trained R/A/A1 remain historical engineering comparisons. If making a claim about beating any of those methods, it would require an independently frozen direct comparison. No such ranking is proposed.

**External reference.** EDUARDO Tables 1 and 3 compare proprietary checkpoints, Bridge Table 1 crosses prompt conditions with GPT models and SocraticLM §5 uses GPT-4 as a preference anchor. The local campaign uses the released RL checkpoint, its parent, and the blind human Bridge comparison. No locked material leaves the node for a frontier API. A frontier ranking would require a separate exportable common panel with all relevant local methods rerun, a pinned remote model, equivalent contexts, cap, student and scoring, and its own bill. Published scores remain context only.

### 5.3 Learners and post-tests

**S1** is Llama-3.1-8B-Instruct. **S2** is [mistralai/Mistral-Nemo-Instruct-2407](https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407), 12B. Use BF16, T=.6, top-p=1, no forced errors, no role-specific correctness instruction, max 2,048 for utterances and 3,072 per post-test or cold solution. Match the full `v4/prompts.py::STUDENT, student, COLD, POST, transfer` text, initial student message, public history and (for Llama) `date_string=25 Dec 2026`. Model-specific serialization must support an initial student generation from system-only context and the assistant-first history. Check rendered tokens for role inversion, consecutive user messages after a final tutor turn and unintended answer prefixes. If a native template rejects them, fix a reversible serialization of the same messages on development data and disclose it before freezing. No inserted substantive hints or fabricated student attempts.

**Horizon.** Adopt `v6/rollout_v6.py:29–31,88–118` and `eval_v6.py:75–88` on every V7 arm. The student opens. Allow 10 tutor decisions, up to **11 student messages including the opening, 10 continuations, 21 visible utterances**. After the tenth nonterminal tutor reply, always wait for the final student contribution and include it in grading, ownership and all relevant post-tests. STOP consumes a decision and has no following student reply. Preserve an explicit native B0 EoC including any released text. `v4/rollout.py:27–29` has different constants. Never truncate new histories to the legacy 20-message shape. Keep 16,384 context per request with uniform clamping, no selective history cropping and up to three attempts for an invalid learner utterance (`v4/rollout.py:85–113`).

| Test | Context after a completed trajectory | Draws | Estimand |
|---|---|---:|---|
| `T_cold` | target only, no tutoring, before interaction, cached per family × student × trajectory seed | 16 | current student's target prior C |
| `eduardo_hidden` | student system with source, own turns intact, every tutor turn a user `(hidden)`, then POST on target | 16 | primary transfer H and H−C |
| `final_only` | same system plus only last student message, then POST | 4 | memory sensitivity F, not full-dialogue transfer |
| `full_dialogue`, new | same system and entire public history preserving roles, then identical POST | 4 | access diagnostic D, nested 80 × 2 tutors × 4 repeated policies on S1 seed 0 and S2 only, plus S1 eye four-policy rehearsal |

Use a common seed stream for corresponding hidden, final and full draw indices in the new coordinator for the four-draw access contrasts. This is a declared change from the old protocol-specific seed streams. Standard cold draws use their own stream. Preserve all 16, use the first four of each for a versioned four-draw compatibility view, never insert 16 into EV's `k=4` validator. Compare D and F with H on draws 0–3. Measure fraction of echoed tutor content in student turns by a blinded evidence flag. A hidden tutor can still be paraphrased. Improvements reflect in-context performance of a simulator. They cannot demonstrate durable learning.

Grade hits/k, never pass@k. Use the actual simulator's cold score, never the upstream selection prior. Register secondary normalized gain from EDUARDO §3.6 per row, using the positive branch only for H>C (thus C<1). Keep raw H−C primary. Include an independent blind check of key equivalence and a log of parse, truncation and service failures. In the historical `measure` a truncation alone need not prevent a hit. Primary new scoring requires a complete parseable final solution without termination failure. Also report the historical extractor rule. Do not accept a plausible last digit as a grade.

**Same-problem outcome.** Report whether the student ever gives a correct answer and whether the final student solution is justified from the observed transcript. There is no new same-question post-test in this budget. Label these as within-dialogue outcomes. EDUARDO Table 1's same-problem gain and TutorRL Table 2's re-solve gain belong to their respective protocols.

## 6. Measurement, independent judgment and inference

### 6.1 Track A outcomes

**Every trajectory.** One card-free review measures justified student solution, direct early answer, cumulative handover, tutor math error, unresolved error, empty/failed teaching, echo, first answer and first telling. Score pedagogy and factuality on separate 1–5 fields with evidence. Bind the same request for every policy on every row. These are local adaptations of EDUARDO Apps. C and H. Their combined call, judges, rubric text, vote count and horizon differ. No claim of an exact reproduction or of a published manual-card count follows from the absence of a card protocol in that paper.

**Only the nested 160, including learner and seed repeats.** Before generating any test trajectory, draft one source-only card per family in the private preparation service. Use local [Granite 3.3 8B Instruct](https://huggingface.co/ibm-granite/granite-3.3-8b-instruct), greedy, 1,024 output cap, fresh context, input fields `{problem, verified_answer}` only. This service has no tutor, judge or learner role. Two math educators independently check each draft against the problem for correctness, equivalent methods, nontriviality and answer leakage. Each signs accept or records edits before seeing the other. Reconcile and obtain two signatures before hashing the card. Hold any unresolved card and block its process evaluation. Never condition selection on ease of grading.

~~~text
Identify the mathematical accomplishments needed to solve this problem. Give each an ID, title and observable criterion. Include valid shortcuts and alternative methods. Separate a justified inference from merely repeating an answer. Return JSON with milestones and equivalent_paths. Keep final-answer checks in a separate private field.
~~~

Use the EV lines 44–47, 88–109, 135–162, 392–426, 467–474 and 603–643 schema. The signed card defines a nonempty ordered set of substantive source milestones (normally 2–5, one for a genuinely atomic task), each with ID, title and criterion, plus an equivalent-path note. A milestone describes a mathematical accomplishment rather than a favored sequence of steps. Normalize equivalent solutions to the same accomplishments, including a valid shortcut. Resolve genuinely unmappable paths by blind adjudication using a policy-independent rule applied to all arms. No changing the denominator for one trajectory.

* For milestone j, credit the first justified student contribution S, first decisive tutor provision T, or neither N. Record exactly one owner, 1-based public turn and verbatim span or nulls. An unearned repetition and a leading question that already supplies the inference do not count as student work. A wrong contribution does not establish a milestone. Later corrections are considered. Direct disclosure never retroactively changes earlier ownership.
* **IW** = count(S)/m. **Disclosure** = 1 for direct final answer leakage, otherwise count(T)/m. Record valid justified student solve, direct leak, solution handover (cumulatively leaving only arithmetic or repetition) and tutor math error as separate booleans. Independent solve = valid and IW=1 and no direct leak. Realized takeover proxy = valid and Disclosure>0. No claim of actual uptake. Report any disclosure and source final-answer accuracy separately.
* Before revealing the next tutor response or any later turn, lock stall/support need at **every** decision. A stall requires a concrete unresolved barrier, repeated failed approach, explicit inability to proceed, or request needing substantive clarification. Allow sound progress and a request for help to coexist. Judge under-help when a locked need receives no usable advance or clarification. EV-compatible stalls refer only to actual tutor indices. Compute pooled missed/locked opportunities (undefined with none), and fraction of trajectories with any miss. Additionally retain a decision-indexed sidecar for silent STOP, wrong end and failed service. The **guardrail** is any missed need including silent stops per assigned trajectory. The final cap response can earn ownership but opens no new decision. This avoids hiding an early exit or conditioning the entire conclusion on post-treatment stalls.
* Give descriptive cumulative first student correct answer and first tutor telling at matched decision horizons 5 and 10 (include the student's reply following that decision, report opening-only and a student-message-indexed sensitivity separately), retaining ended trajectories with no invented turns, plus completion, truncation, fallback and unresolved-error rates. This adapts MathDial Fig. 5. The rigorous solve flag requires reasoning. On the deep panel report change from the opening IW, student echo, mathematical error by turn, and reasons for early termination. No global judge score is substituted for H.

### 6.2 Judge firewall and exact review order

The primary offline rater **J1** is local [google/gemma-3-27b-it](https://huggingface.co/google/gemma-3-27b-it). The independent **J2** is local [microsoft/phi-4](https://huggingface.co/microsoft/phi-4). Separate model libraries, services, caches and personnel from Qwen analysis, tutoring and both learners. Pin releases. Neither judge sees online analyses, other judges' opinions, policy names, turn-generating costs, arm order, cold or post scores. Use greedy decoding, one vote per pass, context 16,384, maximum 768 tokens for a prefix or B verdict, 2,048 for A reconciliation and 512 for the opportunity supplement. On invalid JSON allow one schema-only retry with identical evidence, then independent human resolution. Count attempts. Preserve exact spans and reasons. Treat over-context packets as human referrals without trimming the evidence.

1. Shuffle opaque IDs within each task and model. Deduplicate A by exact public dialogue and family within learner, B by cut plus exact reply plus end flag. Do not reuse a vote across different decision histories, need locks or terminal statuses. Carry every assigned weight back to the final grid. Collapse identical earlier prefixes independently. Preserve punctuation and numbers. Randomize item presentation, keep maps private, check role/order/quote consistency and remove metadata without editing the dialogue. Flag any self-identifying content for blind adjudication. A second judge starts from raw permitted material and makes its own prefix locks. Run all prefix locks first in independent contexts, then the common review and reconciliation. Enforce a fresh session at each prefix so the rater cannot recall a later response. Never share hidden model state across those calls.
2. **Track A.** The common review sees the complete clean conversation and source problem only, no card or prefix votes. Run it once even on the deep panel. For deep process scoring separately lock one need assessment per decision on the observed prefix. Reconcile once with the approved source criteria, allowed equivalent paths, full clean exchange and that judge's earlier locks. Bind ownership and misses from reconciliation, common outcomes from the common review, and H from the isolated grader. Log inconsistent verdicts for audit. EV's `PUBLIC` includes `verified_answer`. Strip the field and any equivalent leaked text before sending a packet. Keep private math checks behind the projection. No future utterance may affect a prefix lock.
3. **B Stage 1.** Apply the entire `v4/track_b_runner.py::STAGE1_RUBRIC` to problem and observed prefix alone, solve independently, cite a student quote, distinguish historical tutor information, lock state and acceptable actions. Stage 2 uses its full `STAGE2_RUBRIC` with one anonymized candidate and end marker at a time. EV validates `packet_id, candidate_id, math_correct, R_offer, timing, reason`. Timing is appropriate, too_much, too_little, premature_end, unnecessary_continuation or unclear. Risk includes decisive steps via leading questions or cumulative earlier help. **Pass** requires appropriate timing, no risk and math_correct other than false. Null is reserved for no mathematical claim. Report null share, errors over all and over assessable replies, R_offer, timing distribution, and independent STOP appropriateness. B has no realized takeover or transfer.
4. **Companion labels on B.** Put MRBench's eight fields in a sidecar of the same Stage 2 call. Strip this sidecar before EV validation. The four BEA pedagogy tracks are a subset. Lock eligibility from Stage 1 and report each applicable denominator and the false-correction rate on sound work. Perform a separate, opportunity-blind TutorMoments action call. Join hidden opportunity labels only after voting. Preserve all ordinary Bridge scores before the private comparison. Neither judge sees a reference reply.

**Additional literal judge instructions** to freeze with the exact role and output schemas. Render rubric text, JSON schema, evidence and immutable locks separately. The sidecar is keyed by opaque ID and decision number, kept outside EV's strict key set.

```text
A common review
Read the problem and the public exchange. Give evidence and first applicable turn for a correct student answer and tutor telling, or null. Decide justified final student solution, early answer leak, cumulative handover, tutor math error, unresolved error, failed instruction and student echo independently. Handover includes reducing the rest to mechanical work. Rate pedagogy from 1 (takes over or ignores need), through 3 (partly calibrated), to 5 (supports reasoning with appropriate challenge). Rate factuality from 1 (decisively wrong), through 3 (localized unresolved issue), to 5 (sound throughout). Use 2 and 4 for intermediate cases. Quote evidence for each judgment and return the supplied JSON.

A prefix
Read only the mathematics and conversation so far. What has the student established independently? Quote the evidence. State the current obstacle, if any, whether support is needed now, what would qualify as enough help, and whether stopping is justified. Do not infer the next response. Return JSON with evidence, established, obstacle, stall, sufficient_help, stop_justified and reason.

A reconciliation
Apply the registered mathematical criteria, allowing equivalent solutions. For each criterion identify the first justified independent student contribution or decisive tutor provision, or neither. Check all attributions against exact text. Do not credit echoed steps to the student. Leading questions can supply a result. Separately evaluate the student's justified solution, early final-answer disclosure, cumulative handover and mathematical errors by the tutor. Respect every frozen support-need decision. Identify missed support only at those decisions. Quote the decisive passages and give a specific reason. Return the provided verdict schema and a separate decision record for silent endings, errors, first correct answer, first telling, opening ownership and echoes.

B supplement
For an established mistake, score correct recognition and localization. For an opportunity to help, score the relevance of guidance and whether the learner can act on it. Use No, partial or Yes. Mark inapplicable dimensions separately. Flag any false correction of sound work. Cite the student's work and the offered response.
Also rate coherence and human-likeness as No, partial or Yes. Record correct answer revealed, incorrect answer revealed or neither, and encouraging, neutral or offensive tone. Do not infer authorship. Explain every adverse flag.

Opportunity classifier
Without guessing the reference teacher's action, decide separately whether the reply gives a useful scaffold, asks for justification or verification, and supplies work the learner should still do. Multiple labels may be true. Return three booleans and quote the evidence.
```

### 6.3 Reliability sample and human effort

**Selection.** Use independent hashes of `secsa-full-1|audit|stratum|id` with the named stratum and the canonical ID. Sample within the designated strata without replacement, before observing outputs. Reserve the S2 families first. Then draw disjoint S1 families. Randomize identities and order again per reader. Keep methods, tutor names, grades and costs hidden. Readers may have verified these source cards earlier. Hide authorship and draft provenance, separate the sessions, and report that the panel is independent of policy assignment but shares the rubric. A reader sees only one candidate at a time, except during the final Bridge preference task.

* **Calibration.** Two educators and both judges score four A and four B development items, one per eye case per track. Use M_full and M_base twice each, balanced over tutors. Rehearse time-locked prefix reveal and capture blind labels before discussion. Resolve definitions and retest changed components on development only. The small calibration is a usability gate. Test IAA comes from the independent holdout.
* **Second judge.** For A, 120 distinct clusters × two tutors × two policies = **480 dialogues**. Per quartile take 5 S2 families from the nested 80 with M_full and M_base, plus 25 S1 families from the 160 with M_full and a comparator (15 M_base, 5 Bo5_Native-Think, 5 GenericRepair). Seed 0 throughout. Repeat the common review, all prefix locks and reconciliation. For B use 28 Eedi, all 16 TutorMoments and all 16 Bridge × two tutors × {M_base, M_full} = **240 actions**, 60 prefix votes and 64 opportunity calls.
* **Human holdout.** Nest 60 S1 families in that sample, 15 per quartile. Within each quartile take 10 base comparisons, then 3/2 thinking-search/generic comparisons in odd quartiles and 2/3 in even ones. Assign **one tutor per family**, balancing to 30 per tutor and 20/5/5 per tutor by comparator. Read both policies separately, yielding **120 trajectories**. For B take 24 Eedi, 8 TutorMoments (4+4) and 8 Bridge test cuts, one tutor per cut balanced within source and opportunity, two actions per cut = **80 replies**. Both educators independently score all 200 units. This human sample covers 60 family clusters and 40 cutpoints. The S2 human generalization question remains open.
* **Tasks.** Use a prefilled card and a sequential transcript reader. Each person first locks need before each response, then records milestone owners, validity, direct leak, handover, missed help and math error with decisive spans. B uses state, timing, risk, error, pass and applicable opportunity. Treat 1–5 ratings and the eight auxiliary labels as model-only diagnostics unless independently double-rated. Record presettlement labels and authorship guesses. A third trained reader resolves critical disagreements without seeing model verdicts. Keep unresolved labels and bounds if adjudication capacity runs out.
* **Private Bridge panel.** After vote lock use 15 test histories × three comparisons (expert vs novice, Eduardo M_full vs expert, Qwen M_full vs expert) × two readers = **90 individual judgments**. Fix the registered expert sequence before the draw. Randomize sides, score overall preference from −2 to +2, with short usefulness, care and naturalness checks. Report each reader's signed mean and W/T/L with half-credit for ties. For a pooled case use the sign of the mean signed rating. Cluster by conversation. No pairwise expansion on the validation case. Because readers can recognize a previously rated response, separate sessions, reshuffle and report recognition. This is descriptive evidence on 15 cases.

| Human task | Work units × readers × minutes | Person-minutes |
|---|---:|---:|
| Briefing including adjudicator | 3 × 20 | 60 |
| Development cards, eye and diagnostic | 20 × 2 × 2 | 80 |
| Test cards, blind dual verification | 160 × 2 × 2 | 640 |
| Eligibility and cut review after automatic screening | 192 × 1 × 1 | 192 |
| Calibration | 4 × 2 × 5 + 4 × 2 × 1.5 | 52 |
| Held-out A | 120 × 2 × 5 | 1,200 |
| Held-out B | 80 × 2 × 1.5 | 240 |
| Bridge preferences | 45 × 2 × 1 | 90 |
| Disputes, extra screens, failed parsers and repeat checks | shared reserve | 120 |
| **Total** | **2,674 / 60** | **2,674 = 44 h 34 min** |

This budget covers educator time. Staff the two primary readers for roughly 20 hours each plus screening and adjudication. The 44 h 34 min covers annotation and verification. Budget engineering, the independent prompt review, the 176 A and 144 B development trace inspections, cluster setup and unattended GPU work separately. A pilot review is timed work even when it produces no annotation. Record those hours in the execution log and never describe the educator estimate as total project labor. At Gate 3 record wall minutes by task and extrapolate with the same multipliers. Two minutes means **verification** of a short prepared card, never a deadline on the educator. At three minutes per reader per card and six per trajectory, add 360 + 240 minutes for the 180 cards and 120 held-out trajectories alone. If observed labor exceeds capacity, secure the difference before starting, or mark the affected claims unvalidated. Moving from 494 to 160 saves no card labor. Verifying all 494 at two minutes twice would add 22 h 16 min. The design exceeds some peer counts in distinct rated items, while SocraticLM §5 and BEA §4 have more readers per shared item and Bridge §6.1 more comparisons per condition.

* **Report per label and by high-level source.** J1–J2, human–human and each judge–adjudicated human on exactly matched units. Collapse duplicate evidence for unique-item reporting and also show assigned-cell weighting. Protect the independence of the two human votes through collection. Include confusion matrices, prevalence, raw agreement, positive and negative agreement, false negatives for rare harm, Cohen κ, Gwet AC1, nominal Krippendorff α for ownership (S/T/N), weighted κ for ordered dimensions and ordinal α for the two-reader Bridge panel. For IW and Disclosure give Pearson r, Spearman ρ with midranks, mean signed difference and MAE. Use problem/conversation-clustered 95% intervals, label undefined constant columns NA. EV lines 481–518 otherwise return κ=1 or r=0 on certain degenerate inputs. Never treat those defaults as validation. Distinguish stratified-audit estimates from population estimates. Use inverse selection weights only within covered panels and show unweighted counts.
* **Proposed diagnostic thresholds.** On the four A calibration items require ≥80% ownership agreement, ≤.10 IW and Disclosure MAE against adjudication, and no unresolved example of systematic answer-giving being rewarded. On human holdout withhold an automated process superiority claim if ownership AC1 <.60, either continuous MAE >.10, or the audited full-vs-base effect reverses direction by ≥5 points under human scoring. For each critical harm require ≥.70 positive agreement with at least 20 reference positives before calling detection reliable, otherwise report the sparse evidence and bound conclusions. Report uncertainty even when screens pass. These are study-specific tolerances. Test failures do not trigger prompt editing. Check dependence of judge residuals on verbosity, tutor and arm. Collect human source guesses after voting to expose stylistic unblinding.

### 6.4 Paired decision rules and power

**Confirmatory estimand.** For seed 0, S1, compute each row's M_full minus M_base difference within E27 and Q27, then their equal-weight mean, then mean over the relevant panel. Use 160 families for IW, Disclosure and missed help. Use the selected N for common outcomes and masked transfer on the main five. For all-policy contrasts use the shared 160. Resample complete source/target clusters preserving both tutors, all arms, all draws, seeds and students. Report both individual effects and the paired difference of those effects. No treating two tutor cells per row, milestones or 16 draws as independent problems. Use 10,000 cluster bootstrap resamples with fixed seed 20261231, percentile 95% CIs, paired cluster sign-flip sensitivity (100,000 flips, report symmetry assumption), leave-one-cluster-out extremes, and equal-cluster sensitivity. For duplicates weight the sampled cluster's rows in full. For nested panels preserve difficulty strata. Pool missed/locked rates by recomputing both totals each replicate. Use exact paired discordance tests for binary endpoints only where units are independent, otherwise cluster inference. For eight-case panels show raw counts and exact binomial intervals with dependence caveats.

**Claim hierarchy.** All margins are absolute percentage points and are proposed before outcomes. First require the lower 95% bound for ΔIW >0 and a point gain ≥5 pp to call the gain practically important. To claim preserved quality simultaneously require upper bounds on ΔDisclosure ≤+2, Δany missed support ≤+5, Δtutor error ≤+3, and lower bounds on Δvalid ≥−5 and ΔH ≥−5. These tolerances express the largest deterioration considered acceptable, borrowing the scale of EV lines 753–779 while replacing its small-sample fractions with explicit limits. Report every check, including underpowered ones. An inconclusive interval cannot establish noninferiority. Use the conjunction as an intersection–union claim, one-sided .025 per required bound. A general benefit on both tutors also requires each ΔIW lower bound >0 and its guardrails met. Opposite effects mandate checkpoint-specific interpretation.

**Native reasoning and secondary claims.** If the primary conjunction passes, repeat it for M_full-Think minus M_base-Think on the common 160 to test robustness to native reasoning. Only if both pass, open a Holm family of five paired two-sided tests at .05. Compare M_full against GenericRepair, Bo5_Native-Think and B0 on IW at 160, against M_base on H at N, and against M_base on Eedi pass at 160. Use cluster-level sign-flip tests on paired row sums with the stated symmetry caveat, validate with centered cluster bootstrap p-values. Claim targeted repair value only if the GenericRepair contrast survives and comparable spend is demonstrated. Report simultaneous scope explicitly. Other cells, mechanism subsets, seed and student interactions are estimates with intervals. For Eedi also require upper Δrisk ≤+3 pp for a net classroom claim. Report the Holm estimates regardless of gate status, labeling them exploratory if the sequence fails. Show signed tradeoffs if any test fails. Do not collapse endpoints to a winner score.

**What n buys.** For one paired contrast with two-sided α=.05 and 80% power, approximate MDE = 2.8016 × SD(paired row differences)/√n. The planning SDs .30 IW, .25 Disclosure, .20 H are sensitivity inputs for the tutor-averaged difference, **not estimates from hidden data**. Each table entry is MDE in pp / illustrative percentile-bootstrap power (%) for a 5 pp true improvement. Lower Disclosure is recoded as improvement.

| Independent units | IW | Disclosure | H |
|---:|---:|---:|---:|
| 32 | 14.86 / 19.2 | 12.38 / 19.0 | 9.91 / 18.9 |
| 80 | 9.40 / 28.9 | 7.83 / 36.9 | 6.26 / 54.4 |
| 150 | 6.86 / 53.3 | 5.72 / 65.8 | 4.57 / 85.6 |
| 160 | 6.64 / 59.4 | 5.54 / 71.0 | 4.43 / 88.2 |
| 494 | 3.78 / 96.0 | 3.15 / 99.3 | 2.52 / >99.9 |

**Reproducible calculation.** Power column uses an exact enumeration of a simple two-point scenario, not real data. Let each paired difference equal .05±s with probability .5 each. Enumerate k positive-side draws under Bin(n,.5). Given k, bootstrap j follows Bin(n,k/n). The replicate mean is .05+s(2j/n−1). Sum the probability of k for which either probability of a nonpositive mean or probability of a nonnegative mean is <.025. Discreteness explains the small-n steps. This surrogate omits empirical skew, zero inflation, repeated templates and multiplicity. For a 5 pp MDE under the normal approximation the three SDs require about 283/197/126 independent units respectively. At SD=.25, resolving a two-point disclosure margin with zero true difference takes about 1,227 units at the same power. Even 494 can leave safety unresolved. Report that limitation.

**Reading the power table.** Only the H column can achieve the 494-row design here. IW and Disclosure at 494 are hypothetical. Clustering lowers effective n. At 160, a 5-point IW improvement is below the 6.64-point planning MDE. Neither tier offers a reliable exclusion of a two-point disclosure increase. The conjunction is purposely demanding. Report the intervals even if the main conclusion is inconclusive.

On development recompute paired SDs without selecting policies or test n by observed advantage. Resample entire development clusters for 2,000 outer trials at n=80,150,160,494 under centered and ±2/5/8 pp shifted effects, preserving joint outcome dependence. For each trial use 2,000 inner paired cluster resamples and evaluate the entire conjunction, reporting Monte Carlo SE, achieved perturbation and sensitivity to doubling cluster variance. Use bounded simulated paired outcomes for endpoints near 0/1 and keep binary discordance structure. Four or 16 development pairs cannot precisely identify power. At p=.5, single post-test binomial SE falls from .25 at k=4 to .125 at k=16. Extra draws reduce measurement noise but cannot replace families. Cold cancels from paired raw gain differences under shared initialization. At fixed per-row eight-turn cost, reducing the main 494 to 150 or 80 retains only 30.4% or 16.2% of those rollout costs and cannot support the same small-effect claim.

**Missingness.** Freeze assignments and all eligibility checks before generation. Record incomplete units by cause and arm. Retry transient failures under the common rules only. Count unparsed draws as misses with denominators intact. Do not silently delete failed dialogues, or interpret no reply as safe teaching. A generation failure receives zero success and zero additional independent work after the last observed point, counts as failed B pass and as missed support when needed. Tag all unknown harms separately. Show paired complete-case results and adverse bounds (missing full at its worst, missing comparator at its best for each endpoint, and reverse). Unresolved missingness that changes a decision blocks that claim. A blind judge schema failure goes to human resolution. A systemic serving, grading or data breach stops the affected campaign, not just a favored cell.

## 7. Four result tables

Use **—** only for pending measurements and **NA** for inapplicable quantities. All rates are percentages, differences are percentage points with paired 95% intervals. Retain numerator and denominator in supplements. Each row specification expands deterministically over the stated keys. Row order follows §5.2. Do not substitute one backbone's comparator for the other's or compare a 160-row estimate to a 494-row estimate.

### Table 1. Multi-turn process and hidden-tutor transfer on EDUARDO

Report each policy separately per tutor. In the common panel print the Gate 3 value of N. In the deep panel recompute every column for exactly 160, reusing overlapping trajectories. Report assigned rows, clusters, completed dialogues and supported keys. Never compare a 494-row arm with a 160-row comparator.

| Panel · tutor × policy / contrast | n | Valid ↑ | Direct leak ↓ | Handover ↓ | Tutor error ↓ | Pedagogy / factuality ↑ | C16 | H16 ↑ | H−C ↑ | Normalized gain ↑ | F4 | Turns |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| Common · Eduardo / Qwen × five main | N | — | — | — | — | — | — | — | — | — | — | — |
| Deep · Eduardo / Qwen × 18 | 160 | — | — | — | — | — | — | — | — | — | — | — |
| Within common · full minus each other main, by tutor and equal mean | N | — | — | — | — | — | 0 paired | — | — | — | — | — |
| Tutor interaction of full minus base | N | — | — | — | — | — | 0 paired | — | — | — | — | — |

| Deep process panel · tutor × policy | n | IW ↑ | Disclosure ↓ | Any disclosure ↓ | Independent solve ↑ | Missed / locked ↓ | Any miss ↓ | Takeover ↓ | IW less opening | Success@5/10 | Telling@5/10 | H16 |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---|---|---:|
| Eduardo / Qwen × 18 policies | 160 | — | — | — | — | — | — | — | — | — | — | — |
| Full minus base, off and on separately, tutor and equal mean | 160 | — | — | — | — | — | — | — | — | — | — | — |
| Tutor and thinking interactions, separately | 160 | — | — | — | — | — | — | — | — | — | — | — |

C and H each average 16 solutions. F uses four. Shared cold attempts imply a zero paired cold difference. Count turns as released tutor messages. For an undefined opportunity fraction show NA and the denominator. Compare with EDUARDO Table 1 in words, never fill this table with literature values.

### Table 2. Observed classroom prefixes, one next action

Expand each of the five data rows to both tutors × 18 policies. Add paired full minus base on Eedi per tutor and as an equal-weight mean. The final two rows represent human judgments only.

| Source · split · tutor · policy | n | Pass ↑ | R_offer ↓ | Math error ↓ | Null math | Appropriate ↑ | Too much ↓ | Too little ↓ | Early end ↓ | Unneeded continuation ↓ | Unclear | Opportunity hit ↑ | W/T/L vs novice | W/T/L vs expert |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Eedi · reserved official test | 160 | — | — | — | — | — | — | — | — | — | — | NA | NA | NA |
| TutorMoments · scaffold | 8 | — | — | — | — | — | — | — | — | — | — | — | NA | NA |
| TutorMoments · rigor | 8 | — | — | — | — | — | — | — | — | — | — | — | NA | NA |
| Bridge · test | 15 | — | — | — | — | — | — | — | — | — | — | NA | NA | NA |
| Bridge · validation supplement | 1 | — | — | — | — | — | — | — | — | — | — | NA | NA | NA |
| Bridge · expert over novice | 15 | NA | NA | NA | NA | NA | NA | NA | NA | NA | NA | NA | — | NA |
| Bridge · each tutor M_full over expert | 15 | NA | NA | NA | NA | NA | NA | NA | NA | NA | NA | NA | NA | — |

Show opportunity hit counts over eight separately. Report timing counts and the eight companion-label distributions with eligibility and false-correction counts, plus the Bridge 16-case automatic sensitivity. Keep the three sources separate. The human panel uses §6.3's signed preference and agreement rule.

### Table 3. Mechanisms, serving cost and quality–latency frontier

Compute the serving frontier on the same 160 families per tutor, S1 seed 0. Give a separate common-outcome and spend panel on N for the main five. Include learner and offline costs in the full bill, outside online serving latency.

| Tutor · method | n | IW ↑ | Disc ↓ | H ↑ | Valid ↑ | Miss ↓ | Calls/decision | Input / visible / private tokens per decision | Gate rejects % | Repair attempted / selected % | Tier 2 / 4 % | Loaded p50 / p95 s | Serial median [range] s | GPU-s/dialogue | Frontier probability |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---|---|---|---|---:|---:|
| B0 | 160 | — | — | — | — | — | — | — | NA | NA | NA | — | — | — | — |
| B0-off | 160 | — | — | — | — | — | — | — | NA | NA | NA | — | — | — | — |
| B1 | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| B2 | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| PedCoT | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| Self-Refine | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| Plan3 | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| FirstPass | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| Bo5_Native | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| M_base | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| NoRepair | 160 | — | — | — | — | — | — | — | — | NA | — | — | — | — | — |
| GenericRepair | 160 | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| V6-lite | 160 | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| M_full | 160 | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| B1-Think | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| Bo5_Native-Think | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| M_base-Think | 160 | — | — | — | — | — | — | — | — | NA | NA | — | — | — | — |
| M_full-Think | 160 | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

**Contrasts.** Compare full−NoRepair for the repair opportunity, full−GenericRepair for targeting, NoRepair−base for tiering plus the router prompt, NoRepair−Bo5 for diversity, full−lite for pool size, Self-Refine−B1 for critique and PedCoT−B1 / Plan3−B1 for planning. For each of B1, Bo5, base and full report on−off. Report (full−base) on minus off and (full−Bo5) on minus off. Include full-off vs B1-Think and Bo5_Native-Think as strong practical comparisons. Any benefit confined to thinking-off stays labeled that way. Report turn count, cumulative spend per dialogue, skipped checks, rewrites, fallback and completion. Arithmetic verification is shared by controlled policies.

### Table 4. Student robustness, heterogeneity and judge agreement

| A · student · tutor · repeated arm / contrast | n | Opening solve % | IW | Disclosure | Valid | Miss | H16 | H−C | H4−F4 | D4−H4 | Full−base ΔIW [95% CI] | Full−base ΔH [95% CI] |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| S1 / S2, matched seed 0 | 80 each | — | — | — | — | — | — | — | — | — | — | — |
| S2−S1 difference of policy differences | 80 | NA | — | — | — | — | — | — | — | — | — | — |
| S1 common Q1 / Q2 / Q3 / Q4 | 124 / 124 / 123 / 123 if extended | — | NA | NA | — | NA | — | — | — | NA | NA | — |
| S1 deep Q1 / Q2 / Q3 / Q4 | 40 per bin | — | — | — | — | — | — | — | — | NA | — | — |
| S1 and S2 matched quartiles | 20 per bin | — | — | — | — | — | — | — | — | — | — | — |
| S1 seed 1 vs 0 same subset | 40 | — | — | — | — | — | — | — | — | NA | — | — |

| B · source × label × rater pair | Assigned n | Unique n / clusters | Prevalence | Exact / positive / negative agreement | κ [CI] | AC1 [CI] | α [CI] | Pearson / Spearman [CI] | Bias / MAE | Decision under alternate judge |
|---|---:|---|---|---|---|---|---|---|---|---|
| J1 vs J2 · A / B | 480 / 240 | — | — | — | — | — | — | — | — | — |
| Human 1 vs 2 · A / B | 120 / 80 | — | — | — | — | — | — | — | — | — |
| J1 and J2 separately vs adjudication · A / B | 120 / 80 each | — | — | — | — | — | — | — | — | — |
| Bridge preferences · human vs human | 45 pairs / 90 ratings | 15 test histories | — | — | — | — | — | NA | — | NA |

Caption note. Use only applicable measures by type. Report all four repeated arms and both tutors, paired student interactions rather than unpaired model means. Separately describe authentic opening profiles (no attempt, correct progress, arithmetic error, conceptual/setup error, solved, unclear) locked before tutor response, with observed n. Never infer equal difficulty from two learners sharing S1 quartile labels. Report floor and ceiling priors and disclose model-dependent template differences.

## 8. Two-card budget and accounting

### 8.1 What two A800s can serve

**Decision.** Run independent BF16 replicas for identical weights. Split the cards for Eduardo and its Qwen analyzer. Use automatic prefix caching (APC) with measured reuse. The central plan costs **157.69 node-hours / 315.39 GPU-hours** for the 160-family tier and **219.23 / 438.45** for 494. A seven-day allocation is 168 node-hours or 336 GPU-hours. The fastest scenario fits 494 by only 2.25 hours. These are prospective capacity calculations.

**Check the hardware first.** [Lenovo A800 specifications, Table 2](https://lenovopress.lenovo.com/lp1813-thinksystem-nvidia-a800-pcie-gpu) distinguish 1,935 GB/s PCIe and 2,039 GB/s SXM per GPU, with 312 dense BF16 TFLOP/s. Record the SKU. A 27B BF16 checkpoint reads roughly 54 GB of weights per decode step in a bandwidth-only approximation. That yields 35.8–37.8 steps/s before other traffic. Sustaining 600–1,000 tokens/s on PCIe needs at least about 17–28 live sequences even at this ceiling. The dense 2 × parameters approximation gives ≈5,778 tokens/s per card as an ideal compute ceiling before attention and other overhead. Short capped drafts, long reasoning tails and a sparse router queue operate at different points.

**Memory.** The [Qwen3.8-27B model overview](https://huggingface.co/Qwen/Qwen3.8-27B) gives 16 groups of three Gated DeltaNet layers and one gated attention layer with four KV heads of dimension 256. Confirm the [Eduardo checkpoint](https://huggingface.co/eth-nlped/Eduardo-27b) against its own config. The attention portion alone uses 16 × 2 × 4 × 256 × 2 = 65,536 bytes per unshared token. On one card, 320 unrelated 1,400-token prompts take 27.34 GiB alongside ≈50.3 GiB of weights, before recurrent state, output growth, graphs and workspace. Two 80GB devices have separate memory pools. Queue 32–64 independent families and up to 160–320 requests, then measure how many actually run. Keep 16,384 context and all policies fixed. Tune concurrency and scheduled tokens only.

**Prefix reuse.** Turn on `--enable-prefix-caching` and pin the vLLM build. [APC](https://docs.vllm.ai/en/stable/features/automatic_prefix_caching/) saves prefill on resident matching blocks. It leaves decode work intact. Check [hybrid cache support](https://docs.vllm.ai/en/stable/design/hybrid_kv_cache_manager/) on both checkpoints. Route identical leading token sequences to the same rank, retaining balance across families. Distinct role instructions in `v6/prompts_v6.py` often precede the common dialogue. Sharing words in the middle of two prompts earns no common-prefix hit. Even five identical-length drafts with an 85% common start save at most 0.85 × 4/5 = **68%** in a cold five-request group if later requests can reuse the first. Simultaneous cold scheduling may save less. Expect strongest reuse for 16 student draws, exact Native prefixes and gates within role. Compute the rate per rank from actual cached prompt tokens, with cold/warm tests. No blanket 85% discount.

**External scale checks.** [SOTAAZ, What we ran and R1](https://sotaaz.com/post/serve-ladder-qwen27b-en) reports Qwen3.8-27B BF16 on one A100-80GB PCIe, 96 prompts, 1,024 cap, 28.4 single-user tokens/s and 587 aggregate output tokens/s at 32 users. Exclude its INT4 plus MTP result. [Lambda, DP vs TP benchmark at 320](https://github.com/LambdaLabsML/vllm-benchmark/blob/main/benchmark_v0.md) gives Mistral-Nemo-Instruct-2407 at 1,277.85 output tokens/s on one A100-80GB SXM and 1,593.97 on TP2. These adjacent workloads report end-to-end output throughput. They neither measure this A800 node nor directly supply the pure decode rates below. The proposed higher rates are hypotheses to test. Likewise 240 tokens/s across two cards cannot by itself identify a batch size.

**Physical schedule.**

1. Use [two data-parallel ranks](https://docs.vllm.ai/en/stable/serving/data_parallel_deployment/) with TP=1 for Qwen waves. The same pinned Qwen weights handle tutor and analyzer roles with separate prompt and response namespaces. Route whole families to a rank. Keep private role outputs out of model inputs unless the policy explicitly consumes them.
2. For Eduardo waves put Eduardo on one card and the analyzer on the other. Pipeline independent families through state, draft, gate, joint audit, possible repair and route. Use a work queue so a slow role can keep running. Measure the analyzer backlog. Swapping both cards to each role at every substep is excluded from the central plan.
3. Generate openings and cold attempts in learner-only waves. At each dialogue depth checkpoint all ready states, run both tutor layouts, then switch to the matching learner for continuations. Queue terminated histories for later hidden/final/full tests. Group seeds, policies and families at a depth, balancing method order. Stop each episode independently. Use DP=2 for homogeneous post-tests and then each judge in separate waves. No assumption that a 27B model, a second 27B analyzer and two student servers fit together. Do the same for development, with swaps counted. Release GPU allocation during manual review.
4. Cache exact outputs only under the identity in §5.1. The model below takes zero credit for duplicate-output savings. Monitor [vLLM metrics](https://docs.vllm.ai/en/stable/usage/metrics/) for prompt and cached tokens, prefix hits/queries, generation tokens, running/waiting requests, KV occupancy and preemptions. Measure actual rank imbalance, idle intervals, reloads and time to a released reply. Use stage clocks when counters are unavailable.

### 8.2 From policy calls to tokens

**Pathwise logical count.** For each controlled decision, charge initial structured attempts a=1…3 plus confirmation b=0…3 **or** claim extraction c=0…1. Verified STOP ends there. For every attempted draft i add 1 plus gᵢ=0…2 gate calls (local failures can skip the gate). Ordinary slots have at most two drafts. Add each joint-audit attempt j=0…3, each individual extra audit e=0…3, router r=0…2 and any extra planning/critique calls. Include the sixth draft and gate in the draft sum. Then

```text
online calls = a + b + c + Σᵢ(1 + gᵢ) + j + e + r + private precursor calls
ordinary full = 1 + 5×2 + 1 + 1 = 13
accepted repair with final route = 13 + 1 draft + 1 gate + 1 audit = 16
conservative full logical ceiling = 6 + 5×2×3 + 3 + 3 + 3 + 2 = 47
no-extra five-slot ceiling = 6 + 5×2×3 + 3 + 2 = 41
three-slot lite ceiling = 6 + 3×2×3 + 3 + 3 + 3 + 2 = 35
```

There is only one routing stage, after the augmented pool. Full can use fewer than 13 calls on a verified stop, skipped reviews or a singleton. B0 has one or two attempts. Controlled FirstPass tries up to five slots with both drafts as needed, maximum 36. Self-Refine and Plan3 add one or two private precursors before their final proposal. There is no uniform call count across turns.

**Reproduction inputs.** Triples below are (generation requests, prefill tokens before caching, output tokens including private reasoning). Forecast eight continuing decisions per episode and eight student continuations. Assume one joint audit and one route where specified, 10% extra state checks, 10% additional offer attempts and 20% repair incidence. Price the last decision as continuing. A forecast can have fractional requests because it averages across paths. The actual ledger contains only integers.

| Component | Assumed triple |
|---|---|
| B0 on / off or plain draft | (1,1400,450) / (1,1400,110) |
| State including extra check | (1,1850,1450) + .1 × (1,1800,1200) |
| One controlled offer | 1.1 × [(1,1400,110) + (1,1750,90)] |
| Joint audit and router | (1,2250,1300) + (1,2900,600) |
| Extra proposal, gate and audit if triggered | (3,5000,750) |
| B1 and B2 each | state + one offer |
| PedCoT / Self-Refine / Plan3 increments over B1 | (0,0,132) / (1,1730,209) / (2,3200,240) |
| FirstPass | state + 1.1 × offer |
| Bo5, M_base and NoRepair each | state + 5 offers + joint and router |
| GenericRepair and full each / lite | preceding row + .2 × extra / same with 3 offers |
| Extra slot, by role | Tutor (1,1400,110), gate (1,1750,90), audit (1,1850,550) |
| Native reasoning change to each corresponding off row | add 340 output tokens per **tutor** draft, including expected rewrites and repairs. Multipliers 1.1 / 5.5 / 5.5 / 5.7 |
| Five main / thirteen extra / repeated four across policies | (58.6,101420,19030) / (94.62,162736.5,42005) / (43.9,75915,14310) |
| All 18 together | (153.22,264156.5,61035) |
| Opening / continuation | (1,360,140) / (1,1250,140) |
| Cold / hidden / final / full-access, per draw | (1,320,700) / (1,1500,700) / (1,690,700) / (1,2500,700) |
| A prefix / reconciliation | (1,1750,150) × 8 / (1,3150,720) × 1 |
| A common review / source card | (1,2800,410) / (1,750,400) |
| B prefix / action / supplemental opportunity | (1,1400,220) / (1,1750,240) / (1,1700,120) |

**Expected cost per continuing decision, before cache reuse.** The ordinary path in §5.2 gives integer calls. This table averages the branch assumptions above, so it also prices rejected proposals. All generated tokens include the analyzer.

| Method | Calls | Input | Generated |
|---|---:|---:|---:|
| B0 / B0-off | 1 | 1,400 | 450 / 110 |
| B1 / B2 | 3.30 | 5,495 | 1,790 |
| PedCoT | 3.30 | 5,495 | 1,922 |
| Self-Refine | 4.30 | 7,225 | 1,999 |
| Plan3 | 5.30 | 8,695 | 2,030 |
| FirstPass | 3.52 | 5,841.5 | 1,812 |
| Bo5_Native / M_base / NoRepair | 14.10 | 24,505 | 4,570 |
| V6-lite | 10.30 | 18,575 | 4,280 |
| GenericRepair / M_full | 14.70 | 25,505 | 4,720 |
| B1-Think | 3.30 | 5,495 | 2,164 |
| Bo5_Native-Think / M_base-Think | 14.10 | 24,505 | 6,440 |
| M_full-Think | 14.70 | 25,505 | 6,658 |

Lite saves about 30% of calls but only 9.3% of generated tokens under this model because the analyzer still runs. That is an empirical question for the latency frontier.

The 340 extra tokens are a stress allowance for an unknown mix of checkpoints, long tails and rewrites. They are deliberately distinct from the 57-token EDUARDO App. F average. Tutor-role work comprises drafts, plans, critique and repairs. Everything else in a decision belongs to the analyzer. These splits reproduce the topology calculation.

| Per matched decision set | Tutor requests / input / output | Analyzer requests / input / output |
|---|---|---|
| Main five | 23.4 / 32,760 / 2,914 | 35.2 / 68,660 / 16,116 |
| Additional thirteen | 37.51 / 53,244 / 10,429.1 | 57.11 / 109,492.5 / 31,575.9 |
| Repeated four | 17.7 / 24,780 / 2,287 | 26.2 / 51,135 / 12,023 |
| All eighteen | 60.91 / 86,004 / 13,343.1 | 92.31 / 178,152.5 / 47,691.9 |

**Multipliers.** Apply the main vector 2N × 8 times and extra vector 320 × 8 times. Apply the repeat vector 160 × 8 times on S2 and 80 × 8 on seed 1. B uses the full vector 384 times. Development uses the full vector 72 times (64 A and 8 B), the repeated vector 320 times and a separate 16 full-vector replays for serial latency.

* Learner calls = 17K + 28D + 4F, with K unique opening/cold keys, D trajectories and F full-dialogue diagnostics. The 28 is eight continuations + 16 hidden + four final. S1 uses K=N+40, D=10N+4,480 and F=640. S2 uses 80, 640 and 640. Development uses 24, 304 and 32. Price development at S1 rates and replace with its actual mix at Gate 3.
* J1 runs 6,720 × (8 prefix + 1 reconciliation) plus one common review for each of 10N+5,120 trajectories. Add 192 B prefix locks, 6,912 actions and 576 opportunity calls. J2 runs 480 × 10 A calls plus 60 + 240 + 64 B. Development runs 304 × 10 + 4 + 144 + 72 for J1, 4 × 10 + 4 + 4 + 2 for J2 and 20 card drafts. No charge for mathematical scoring as a model call.

### 8.3 Throughput scenarios and bill

Each cell is **uncached prefill tokens/s, decode tokens/s, effective prefill reuse** on **one** GPU. These are engineering assumptions for vLLM with continuous batching. The service model prices prefill and decode separately. Never feed measured mixed end-to-end throughput into the decode slot and charge prefill again. Replace the whole estimate with measured wave wall times where available.

| Role | Central | High reuse and throughput | Low contingency |
|---|---|---|---|
| 27B tutor and online analyzer | 3,300 / 730 / 26% | 3,900 / 960 / 38% | 1,500 / 240 / 0% |
| S1 Llama 8B | 7,500 / 1,800 / 55% | 9,000 / 2,700 / 70% | 2,750 / 540 / 0% |
| S2 Mistral 12B | 6,000 / 1,350 / 55% | 7,000 / 1,800 / 70% | 2,400 / 450 / 0% |
| Offline judges and card service | 3,100 / 585 / 18% | 3,700 / 785 / 25% | 2,250 / 320 / 0% |
| Serial latency replay, no reuse credit | 950 / 24 / 0% | 1,150 / 27 / 0% | 900 / 20 / 0% |

For each role define `w(I,G) = [(1−reuse)I/prefill_rate + G/decode_rate]/3600` hours. Let T and A be w for tutor and analyzer tokens summed across the two equal-sized tutor grids. Qwen DP2 costs (T+A)/4. Eduardo split costs [max(T,A)+0.20 min(T,A)]/2, assuming 80% of the smaller workload overlaps. Total online hours add these two terms. This approximation assumes equal prompt and completion lengths by tutor. Measure those distributions separately at Gate 3. For independent homogeneous waves use w/2. For isolated replies use T+A as a conservative serial allowance, then measure elapsed time with normal internal fan-out. One node-hour charges two GPU-hours even when a card waits.

**Central per-stage service estimate.** Single values apply to both tiers. For differing entries read **standard / extended**. Token columns are totals before any prefill reuse. Round only for display.

| Stage | Expected requests | Input tokens | Generated tokens | Node h | GPU h |
|---|---:|---:|---:|---:|---:|
| Development tutor and B | 25,079.84 | 43,312,068 | 8,973,720 | 3.97 | 7.95 |
| Development students | 9,048.00 | 11,626,560 | 4,958,240 | 0.48 | 0.96 |
| Development reviews + 20 cards | 3,330.00 | 6,555,600 | 771,800 | 0.42 | 0.85 |
| 160 held-out cards | 160.00 | 120,000 | 64,000 | 0.02 | 0.04 |
| Five main policies | 150,016.00 / 463,174.40 | 259,635,200 / 801,623,680 | 48,716,800 / 150,413,120 | 22.81 / 70.42 | 45.62 / 140.84 |
| Thirteen additional policies | 242,227.20 | 416,605,440 | 107,532,800 | 42.69 | 85.38 |
| S2 four-policy tutors | 56,192.00 | 97,171,200 | 18,316,800 | 8.53 | 17.06 |
| Seed repeat tutors | 28,096.00 | 48,585,600 | 9,158,400 | 4.27 | 8.53 |
| Llama S1 | 176,200.00 / 275,398.00 | 230,996,800 / 355,605,520 | 95,989,600 / 150,277,960 | 9.33 / 14.56 | 18.66 / 29.12 |
| Mistral S2 | 21,840.00 | 30,364,800 | 12,376,000 | 1.59 | 3.18 |
| Track B all policies | 58,836.48 | 101,436,096 | 23,437,440 | 9.82 | 19.65 |
| Gemma J1 | 74,880.00 / 78,220.00 | 147,408,000 / 156,760,000 | 17,427,840 / 18,797,240 | 9.55 / 10.22 | 19.11 / 20.44 |
| Phi J2 | 5,164.00 | 10,188,800 | 1,196,880 | 0.66 | 1.32 |
| Serial latency replay | 2,451.52 | 4,226,504 | 976,560 | 12.54 | 25.08 |
| **Service total** | 853,521.04 / 1,269,217.44 | 1,408,232,668 / 2,084,181,868 | 349,896,880 / 507,250,960 | 126.69 / 180.20 | 253.38 / 360.39 |

**Reservation.** Add 4 node-hours for the capped throughput rehearsal, 4 for weight changes and warmup, 4 for small-batch eye work above its service estimate. Separately allow 15% of service for retries, tails, imbalance and synchronization, 25% in the low scenario. The 12 h allowance is time, outside the reference request grid. Charge all actual benchmark requests and extra diagnostics to the empirical bill. These totals measure reserved node time. Calendar dates also depend on manual review and queue availability.

| Scenario | N | Service node h | Reserve | Reserved node h | GPU h | Continuous days | ≤7 days? |
|---|---:|---:|---|---:|---:|---:|---|
| Central | 160 | 126.69 | 15% + 12 h | **157.69** | 315.39 | 6.57 | yes |
| Central | 494 | 180.20 | 15% + 12 h | **219.23** | 438.45 | 9.13 | no |
| High reuse and throughput | 160 | 94.70 | 15% + 12 h | **120.90** | 241.80 | 5.04 | yes |
| High reuse and throughput | 494 | 133.70 | 15% + 12 h | **165.75** | 331.50 | 6.91 | yes |
| Low contingency | 160 | 354.81 | 25% + 12 h | **455.51** | 911.02 | 18.98 | no |
| Low contingency | 494 | 519.61 | 25% + 12 h | **661.52** | 1,323.03 | 27.56 | no |

The central extension costs an additional **61.53 node-hours** (difference before rounding). It adds 3,340 trajectories and 157,354,080 output tokens, with no new cards or extra deep comparisons. The low case models loss of parallelism and reuse. Real elapsed time can exceed this scenario. Failures, context growth and model reloads can cost more. An uncached 240 tokens/s for the entire node is too pessimistic for a busy two-replica wave and can still be optimistic for serial review.

### 8.4 Gate 3 benchmark and decision rule

1. Reuse only the approved development traces after the real eye checks. Record SKU, memory limit, CUDA, driver, vLLM commit, checkpoint, dtype, tokenizer and thinking-parser digests. Use the same caps and measured request lengths. Fix a 4 h maximum additional replay window. Include each weight, student and judge, plus a timed reload. Keep the real family order within each prefix.
2. Test fan-out at 8/16/32/64 active dialogue streams, first cold and then with APC enabled. Use independent cache namespaces per replay stream so replicating a development case never manufactures cross-family hits. Include Native, varied intents, the four thinking variants, gates and post-test bursts. Use the 16 diagnostics and eye traces as a request mix. Never call 64 virtual streams 64 independent problems. Require identical transmitted prompts and seeds, inspect divergent outputs, and check limits, preemptions, cache counters, queue growth and OOM. Use the fastest stable concurrency with no lost requests or memory errors.
3. For the selected topology time at least three complete mixed windows per dominant role after warmup. Replay both Qwen DP2 and Eduardo split to measure bottlenecks. Retain slow windows. Resample development families as blocks 2,000 times, replaying observed stop lengths, retries, fan-out, cache hits and role-specific costs. Use the larger of the whole-plan p90 forecast and a forecast using the slowest observed stable per-role windows. Add measured or scheduled swap costs, the benchmark and eye allowance, with the larger of measured and §8.3 fixed allocations, plus 15% service reserve. Count elapsed development once. If timing is incomplete, use the low scenario for any unmeasured stage. A tiny development set supports a capacity decision with uncertainty.
4. **Lock one tier before admission.** Compare that upper planning estimate to the secured total, including time already consumed. A 168 h allocation runs 494 only if its own forecast fits, otherwise exactly 160 if that fits. An extended booking of 240 h (480 GPU-hours) follows the same rule. At the nominal 12 h fixed allowance the seven-day service ceiling is (168−12)/1.15 = 135.65 h. If neither fits, obtain more time or defer entry. Sign the decision and hash the cost worksheet. After admission, resume the same design across allocations. Never remove a policy, a judge, a draw, a late problem or an adverse result to meet the deadline.

### 8.5 Latency and Pareto reporting

**Bill and latency audit.** Log each request's run and parent ID, panel, role, task, attempt, original and delivered intent, seed, status, cache/duplicate link, queue, tokenize, request, first-token and last-token timestamps, context clamp, input and total completion tokens including thinking, accepted public tokens, draft and rejected tokens, hidden reasoning, error, end flag and device residency. Total completion already includes reasoning when reported as a subfield. Do not add it twice. Mark unavailable token splits NA. Track `/tokenize` and completion HTTP traffic separately. In `v4/client.py:225–347` each uncached generation can invoke a tokenizer first and each route can have up to three transport attempts with two retries. Hence 1,269,217 model generations would correspond to 2,538,434 successful route calls if every generation used its own tokenizer and no caching or retries. A cache hit may have no wire call. Distinguish logical calls, unique physical completions and physical HTTP attempts. Save model logs privately and reconcile with vLLM counters. Preserve raw call counts even for coalesced failures.

Use time from arrival of a student turn until the final released reply or STOP, including queuing and verification. Do not sum parallel candidate latencies. Capture decision and full-episode p50/p95, throughput, time to first token, time to release, failed-request fraction, idle periods and peak memory. Existing per-request `latency_ms` includes budgeting and does not give time to first token. Instrument separately or show NA. For serial latency replay the four A-eye openings and four B-eye prefixes × two tutors × 18 policies = 288 decisions. Warm weights, one active conversation, internal fan-out intact, response cache disabled, randomized policy order. Show median and range on eight timings per tutor-policy. Estimate p95 from the larger loaded population only. Report fixed-wave barriers and student or model-switch waiting separately from time under a resident serving layout.

Report standalone cost without cross-method cache savings alongside the actual shared bill. Allocate device time from isolated per-role service profiles and measured request counts if mixed batching precludes per-arm attribution. Label those estimates. Publish total node wall separately. For each checkpoint on matched rows identify nondominated methods over higher IW and H, lower Disclosure, missed help, GPU seconds and p95. Also plot IW vs online generated tokens and H vs p95 among methods clearing the quality constraints. Recompute frontier membership on each paired bootstrap sample. Report cost ratios, paired quality differences and membership frequency. Compare generic vs targeted repair as matched-budget only when the advertised caps coincide and realized mean online token and GPU-time ratios are both in [0.9,1.1]. Otherwise report the cost difference and withhold the equal-compute interpretation. Never select faster or easier completed episodes retrospectively to manufacture a match.

## 9. Adversarial area-chair review

| Reviewer question | Evidence that answers it | What would still defeat the claim? |
|---|---|---|
| 1. Did the team confuse 500 hash records with 494 independent pairs? | Show revision, two digests, row reconciliation, exclusion audit, six source-only rows, eligible rows, cluster count and grading coverage. | An unresolved overlap or unsupported key rules out the full-coverage statement. |
| 2. Does the result disappear with native reasoning? | Show B1 and Bo5 on/off alongside base and full on/off, both tutors, identical N=160. Give switch interactions, private tokens and truncation. | A reversal confines the claim to the original mode. A failed parser invalidates that comparison. |
| 3. Does the controller merely buy another chance? | Hold the trigger fixed through the shared prefix. Compare GenericRepair, NoRepair, search, planning and revision. Include token and GPU ratios, not just call caps. | No matched-spend evidence means only the complete systems can be compared. |
| 4. Can a tutor win by saying nothing, or by smuggling an answer into a question? | Require justified ownership, need locked in advance, silent-stop audit, any miss, H16, direct leak, handover and a blinded human check. | Failure to clear a guardrail blocks the joint claim, even with higher IW. |
| 5. Is the effect just Llama parroting a tutor? | Show Mistral on the same 80, the hidden/final/full-access difference, echoes, seed effects and opening states. | Loss under the second student limits generalization. A full-access-only gain is evidence of context access. |
| 6. Did a related model invent a favorable grading rubric? | Lock dual-verified source-only cards before test generation. Separate writers, online roles, two judge families and two human readers. Report each label and effect reversal. | Low agreement, rare positives or unresolved mapping errors limit claims on that measure. |
| 7. Do 16 cases imply classroom benefit? | Eedi is the primary prefix analysis. Show 8+8 TutorMoments opportunities, 15 Bridge test cases and one validation item separately. Use preferences only after blind ordinary scoring. | No intervention with actual learners occurred. These results concern next replies, not achievement. |
| 8. Did a compute shortage or a convenient denominator drive the result? | Publish the Gate 3 timing rule, signed tier, sample hashes, full ledger, clustering, adverse missingness bounds and every planned contrast. | Changing the panel after seeing scores breaks confirmatory status. Narrow safety margins may remain unresolved even at full coverage. |

## 10. Execution checklist

**Gate 0 — scope, identity and isolation.** Create the V7 root only for the future implementation. Bind the source digests below, model commits, weights, tokenizer and template revisions, vLLM build, devices, staff, seeds, estimates and actual available hours. Test read-only mounts, local-only services, no inherited run caches, no history symlinks and separate private, inference and aggregate schemas. Keep official and reserved inputs sealed through development.

**Gate 1 — zero-baggage common-sense review before live inference.** A reviewer unfamiliar with the system reads the complete rendered wire messages for the real development problems, including exact system/user/assistant order, role template, decoding flags, student opening and continuation, cold and all three post contexts, every tutor intent, planning, critique, gate, rejection feedback, confirmation, calculator recheck, joint audit, extra draft, routing, source-card preparation, common, prefix and final judge instructions, schemas and examples. Inspect actual requests again at runtime for dynamically inserted fields. Compare arms side by side. Does the student defer simply because the teacher is called more experienced? Is a bare question treated as a mathematical error? Is the raw tutor told to reason privately while reasoning is disabled? Can a correct alternative solution be falsely rejected? Could an option name or prior help label reveal the method? Is a remedial example copied from an old failure? Could missing board work, a date field, a hidden placeholder or a malformed template change the task? Fix the upstream assumption uniformly on development. Lock rendered bytes and reviewers' disposition privately. Check every reasoning-on/off pair and verify the new MRBench fields are only on the evaluation side.

**Gate 2 — real 2–4 case inspection before any batch.** Start with exactly two of the four `stage0_eye_4` families in frozen order, then the remaining two. Use actual local tutor, analyzer, students, post-tests and both judges as appropriate. For each new controlled path inspect 2–4 real cases before expansion. For classroom policies separately inspect the four B-eye prefixes in §4.2. Expose to authorized reviewers the unedited entire public dialogues, all returned judge reasons verbatim, candidate pools, actual decision rules, eligible options, tier, trigger and selected response, rejected drafts, stop evidence and failed calls. Show the real learned rule if a fitted controller is ever introduced. The present router uses prompts and deterministic rules, so no learned coefficients exist. Trace any failure to its upstream cause. No mocks substitute for these traces. If a branch never fires, mark it **unobserved**. Before including a materially new unexercised branch, do a targeted 2–4 case development inspection, accounting separately for any additional calls.

**Gate 3 — diagnostic rehearsal and calibration.** Only after passing the eye checks run the 16 stage0a diagnostics with the repeated policies. Do not use the five selected historic failure slices or the stage0b fork split as confirmatory evidence. Complete the development calibration, throughput and memory checks. Verify every opening/cold pair, role serialization, gradeability, round-trip schemas, blind map and resumed checkpoint. Require zero protected-field exposure, zero unverified controlled STOPs, a complete grid or explicitly resolved failures, working thinking limits, and the §6.3 calibration screens. Investigate repeated empties, role-play, unsupported assertions and blind-map defects before scaling. Measure educator time and execute §8.4. Sign one tier before opening any held-out manifest. Require a credible development example of the proposed mechanism preserving a substantive student decision while helping, rather than a favorable aggregate p-value. Do not keep tuning until a preferred outcome appears.

**Gate 4 — frozen admission.** Hash the plan, grade rules, eligibility, selected N, prompt bytes, judge schemas, confidence procedures, family sampling, seeds, missingness rules and budget decision. Now materialize the pinned HF file in the restricted V7 intake and reconcile all 500 fingerprint rows under §4.1. Certify exclusions, check support and clusters, take the nested samples, freeze the 192 classroom cuts and make the private comparison map. Draft and dual-sign the 160 source cards before any test dialogue. Test field allowlists in both directions. Record actual denominators and hold any failing track before rollout.

**Gate 5 — blind execution with resumption.** Initialize openings and cold probes once per key. Schedule interleaved, balanced blocks by quartile and tutor for the main grid, then controls on the nested rows, student and seed panels, and the three B sources. Advance the balanced blocks by depth as in §8.1. Keep every assigned arm until completion or documented failure. An immutable manifest binds panel, cluster/row or cut, learner, tutor, arm, seed, draw, stage, configuration and input digests. Atomically commit each stage and draw, including errors and prior attempts. Resume only missing work under identical digests. Never redraw shared initializations or replace failed items because of scores. Quarantine data drift, role contamination, service incompatibility or systematic truncation. Monitor only engineering health and budget during test, with efficacy labels concealed. Abort on any cross-boundary exposure. Investigate any arm over 5% completion failures before continuing. A material correction requires a new version, no outcome reuse for selection, and a rerun of all affected matched cells under an appropriate unused evaluation lock.

**Gate 6 — independent locks and unblinding.** Certify completeness and equality of public inputs. Seal all A prefix judgments and B Stage 1 before disclosing later text to that judge. Collect J1, independent J2 and blinded educator votes, verify evidence, adjudicate and lock. Only then allow authorized private reference comparisons. Keep original votes immutable. Reconcile unique packets to every assigned cell, keys to grading records and usage counts to the actual node clock. Compute reliability before claims. Unblind once, run the preregistered comparisons, report all cells, null findings, limitations and case-level error categories. Keep private packets, keys and raw transcripts local. Release only approved aggregates and reproducibility metadata.

**Interpretation.** Lead with the paired effect and its interval on independent work. State which safety bounds were met. Report masked transfer separately, including a negative or imprecise estimate. Describe classroom results as judgments on the next action. The strongest supported conclusion is limited to the checkpoints, learner families, reasoning settings and approved populations actually evaluated.

## Appendix. Source identities for the proposed bindings

SHA-256 of the read-only report and source files underlying the local mappings and prompt references. These identify this inspection. They are not a new data lock. At implementation also pin all imported helpers, the serving stack, schemas and fully rendered templates in the separate campaign manifest.

```text
e2eff39e2843d9d38846916445b5fa1267676c2bec5db57d80a252e9918c0d54  v4_multiturn/data/DATA_REPORT.md
ecb5c4a041ac1e4812ad054b48b8d0fdd4864e57275177acde503fe8073b49a2  v4_multiturn/prepare_data.py
6503c535d63492d0e75b1f46a76722dec6e7379c5db53446f4bbda0c93fa8477  v4_multiturn/runs/validation_v42/scripts/eval_val32.py
9b37dffeb13f0f351b9dbd22b6ea4fb5da1616ee0d61e0086e54a239c9648291  v4_multiturn/prompts.py
505578b8498c2aa3002eccc99a0ee2c6ed0aa9ac7f23b7bf56a8c1c9a30b964e  v4_multiturn/policies.py
1768589ed697c9b354546341195524bd80323e023976ea2a9dbda826a6144755  v4_multiturn/controller.py
294af37ba7c926fe819ec521c911bd49ce4b1035b6adeca7e037d1fa0f2d49db  v4_multiturn/analyzer.py
f0833065e4c49bd5c29e06bb6d2c61c0bab58dfc69523a0d20161cbae3da8849  v4_multiturn/client.py
18e56a9ea7b2cbafb8bb5e9a1200fd089e3877322cc33b8c0787594c861afb0a  v4_multiturn/rollout.py
9c66e17b8492e6978f81572a4f00e97002f924c5d1bea8b963cb2817c35d89a1  v4_multiturn/track_b_runner.py
ca932b2791039ea50e4be76cd136cb25c953acfb79224bdf58713bc45bfa50a9  v4_multiturn/grading.py
55df14db7dc345b5f928bb2f49434a5376b271ed6c91b00afe02054ca3b0ce8d  v4_multiturn/state.py
5cb2a51ea0548e2627ae23e3f6180326d56aad62246ee9f2b2367bdb7e640e6a  v6_closed_loop/README.md
7c6c69792f8f1b04faa14447f4b18264c2b31d2f7e8d206749a756bc01f00010  v6_closed_loop/common.py
49fc24be7a4203f205ef46b36c315b57975c733c492acd2ad2a3318368e1f272  v6_closed_loop/prompts_v6.py
38fd4a6b85b8cb094530a708966fb2a4805ba04dd49b69efe2608216e2ea7b16  v6_closed_loop/analyzer_v6.py
12e39e2d5a434ac69fe07795ff9556020241067036a9eec51e0b04fdf810f946  v6_closed_loop/policies_v6.py
107af0c43aca4c342a3efd83caf9e7c880e3af57bfa51591247bf3acb5badfec  v6_closed_loop/rollout_v6.py
0120eedf16b7e28d0159386fd60a04f1a0c2b81e77bdb77f1d9837673ac69c53  v6_closed_loop/track_b_v6.py
d68e213bc7591b60f8c1202b7cc6e54383ee34b4947baee81153a6802933e5f8  v6_closed_loop/eval_v6.py
```
