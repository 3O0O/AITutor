# CLUSTER H100 Wave 3

Cluster snapshot 2026-12-12T23:38:48.076553+08:00. All model calls use local weights at 0 CA. Database row counts and scored denominators can differ while a slice is active.

Job 112863 has 12/12 Qwen-compiler item receipts and 0/12 alternate-compiler item receipts. The latest published full 12-item receipt belongs to **112955**. Its results appear separately from the item-level observations below.

The snapshot includes 3 account jobs, 1 running. Coordinator PID 555997 owns the 720-minute dispatch window.

## Port verification

50 deployed runtime files matched their Mac SHA-256 digests. The manifest covers the three protected packages’ top-level Python files, the gate protocol and two P1 adapters. Archived experiments and test fixtures sit outside the deployed runtime. File-level digest pairs（归档引用）

| Module | SHA-256 |
| --- | --- |
| discourse_rewriter.py | 62877e66b6a495ab173d63277e25f543f716467592ef3465056dfaf789378bc4 |
| value_and_risk_gate.py | 88d5bf1ff08986cb05598659bb39041f4e719759a81aef2d353b9314effefa31 |
| whole_text_auditor.py | 73e2606a3e1834c562cec7fbdce3e39d2b614e79a5e3d5810cef1fea5a097009 |
| dag_solution_graph.py | 2789f29a29b5cc4436dcc01d4f7608d94d524aee50241781cc3ccc70e2b5b12d |
| subgraph_transfer.py | 858cc58a09823cb88fbfafedadf67790d898060566284e689d8d9dca5386bc4d |
| work_left_guard.py | dd3089f2fab04ec253701b7fd50400f1fcdb389be7798e57770d4d1fe2ab93de |

The earlier scaffolding_generation/0 receipt recorded nine calls and an abstention. The historical Full rule selects the verified historical candidate, which defaults to the cached baseline without an anchor. Equal bytes produce the recorded reason “no verified candidate.”

MathTutorBench and EduardoRL now blind-compile only the public target, build a constraint DAG from each admitted graph, verify a bounded current-problem rewrite and replay its edit receipt. The cumulative work check includes earlier visible tutor disclosures. No teacher reference, held-out transfer prompt or post-test response enters the compiler. This branch evaluates current-problem revision. It supplies no historical-transfer or marginal-value certificate. LongTutor retains the original anchor, transfer, work-left, provenance and marginal-value decision at the unsealed diagnostic threshold. A rejected proposal retains its cached tutor text byte for byte. The LongTutor controller’s cached public hint is generated separately from the native B0 diagnostic JSON.

### Twelve-item local-weight diagnostic

Job 112846 verified emissions: mtb 0/4, lt 0/4, eduardo 0/4. Preserved run receipt（归档引用）

Job 112863 verified emissions: mtb 0/4, lt 0/4, eduardo 0/4. Preserved run receipt（归档引用）

Job 112931 verified emissions: mtb 0/4, lt 0/4, eduardo 0/4. Preserved run receipt（归档引用）

Job 112945 verified emissions: mtb 0/4, lt 0/4, eduardo 0/4. Preserved run receipt（归档引用）

Job 112950 verified emissions: mtb 0/4, lt 0/4, eduardo 0/4. Preserved run receipt（归档引用）

Job 112955 verified emissions: mtb 1/4, lt 0/4, eduardo 0/4. Preserved run receipt（归档引用）

Allocation 112862 started during deployment and was stopped before it wrote an item. All its measurements were excluded. The replacement uses the recorded source hash 3f345ee172d0b8789eb8c969b233be0335f6f43b91d3ef4bb14006ea752b9312.

Blind compiler Qwen2.5-7B-Instruct admitted 2/12 items and emitted 0/12 verified edits. Frozen compiler run（归档引用）

Debug allocation 112955, tutor Qwen2.5-7B-Instruct, blind compiler Qwen2.5-7B-Instruct, harness SHA-256 530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35. Four distinct tutoring columns, four preselected Gold items with eligible pinned anchors, and four visible source-dialogue prefixes. Full inputs, outputs and solver traces（归档引用）

| Track | Blind admission | Work-left pass | Whole-text pass | Verified emission |
| --- | --- | --- | --- | --- |
| all | 2/12 (12 assessed) | 1/12 (1 assessed) | 1/12 (1 assessed) | 1/12 (12 assessed) |
| mtb | 2/4 (4 assessed) | 1/4 (1 assessed) | 1/4 (1 assessed) | 1/4 (4 assessed) |
| lt | 0/4 (4 assessed) | 0/4 (0 assessed) | 0/4 (0 assessed) | 0/4 (4 assessed) |
| eduardo | 0/4 (4 assessed) | 0/4 (0 assessed) | 0/4 (0 assessed) | 0/4 (4 assessed) |

| Track | Individually admitted blind compilations | Assigned blind compilations |
| --- | --- | --- |
| all | 9 | 32 |
| mtb | 4 | 8 |
| lt | 5 | 16 |
| eduardo | 0 | 8 |

Admission requires both target blind models to align and, on LongTutor, both anchor models to align. Each verifier column counts items with a passing attempt. Assessed counts exclude items that never reached that stage. Release requires the full sequence on one candidate.

**mtb** · pedagogy_following_hard/170 · verified current-problem semantic edit

**eduardo** · 0/turn/1 · blind target alignment unavailable

### Job 112863 item-level evidence

> 公开版省略逐项记录。

### Inference engine

Parity comparison stopped at {"engine": "vllm", "exit_code": 1}. The Transformers worker finished ten rows. The first vLLM worker failed in Triton initialization because setuptools was missing. A pinned offline wheel was staged for the retry. Measurement receipt（归档引用）

Production uses batched Transformers. The earlier vLLM 0.8.5.post1 receipt verifies import on a 40 GB MIG. That device cannot verify 45 GiB residency, full-H100 speed or seeded sampling parity.

## Benchmark coverage and metrics

| Track / model / arm | Committed records |
| --- | --- |
| eduardo/Qwen2.5-7B-Instruct/cold | 15808 |
| eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | 6816 |
| eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B | 494 |
| lt/Omni-Edu-4B/B0 | 210 |
| lt/Omni-Edu-9B/B0 | 30 |
| lt/Qwen2.5-7B-Instruct/B0 | 1000 |
| lt/Qwen2.5-7B-Instruct/strong | 898 |
| mtb/Omni-Edu-4B/direct | 1692 |
| mtb/Qwen2.5-7B-Instruct/direct | 10602 |
| mtb/Qwen2.5-Math-7B-Instruct/direct | 10602 |
| mtb/TutorRL-7B/direct | 10602 |

### MathTutorBench

| Arm | Objective column | Scored / assigned | Score |
| --- | --- | --- | --- |
| Omni-Edu-4B/direct | mistake_correction | 204/1002 | 0.7157 |
| Omni-Edu-4B/direct | mistake_location | 216/2004 | 0.4769 |
| Omni-Edu-4B/direct | problem_solving | 240/1319 | 0.8000 |
| Omni-Edu-4B/direct | socratic_questioning | 216/1319 | 0.3437 |
| Omni-Edu-4B/direct | student_solution_correctness | 216/2004 | 0.6044 |
| Qwen2.5-7B-Instruct/direct | mistake_correction | 1002/1002 | 0.6617 |
| Qwen2.5-7B-Instruct/direct | mistake_location | 2004/2004 | 0.3962 |
| Qwen2.5-7B-Instruct/direct | problem_solving | 1319/1319 | 0.8544 |
| Qwen2.5-7B-Instruct/direct | socratic_questioning | 1319/1319 | 0.2362 |
| Qwen2.5-7B-Instruct/direct | student_solution_correctness | 2004/2004 | 0.6133 |
| Qwen2.5-Math-7B-Instruct/direct | mistake_correction | 1002/1002 | 0.6238 |
| Qwen2.5-Math-7B-Instruct/direct | mistake_location | 2004/2004 | 0.4167 |
| Qwen2.5-Math-7B-Instruct/direct | problem_solving | 1319/1319 | 0.8969 |
| Qwen2.5-Math-7B-Instruct/direct | socratic_questioning | 1319/1319 | 0.3451 |
| Qwen2.5-Math-7B-Instruct/direct | student_solution_correctness | 2004/2004 | 0.4692 |
| TutorRL-7B/direct | mistake_correction | 1002/1002 | 0.7355 |
| TutorRL-7B/direct | mistake_location | 2004/2004 | 0.3623 |
| TutorRL-7B/direct | problem_solving | 1319/1319 | 0.7779 |
| TutorRL-7B/direct | socratic_questioning | 1319/1319 | 0.2347 |
| TutorRL-7B/direct | student_solution_correctness | 2004/2004 | 0.6503 |

Problem solving, mistake location and correction use numeric agreement. Student-solution correctness uses positive-class F1. Socratic questioning uses sentence BLEU scaled to 0–1.

| Arm | Dialogue column | Scored | Native strict win | LREC strict win |
| --- | --- | --- | --- | --- |
| Qwen2.5-7B-Instruct/direct | pedagogy_following | 1150 | 0.4261 | 0.3322 |
| Qwen2.5-7B-Instruct/direct | pedagogy_following_hard | 327 | 0.3792 | 0.2813 |
| Qwen2.5-7B-Instruct/direct | scaffolding_generation | 1150 | 0.2330 | 0.2052 |
| Qwen2.5-7B-Instruct/direct | scaffolding_generation_hard | 327 | 0.2722 | 0.2661 |
| Qwen2.5-Math-7B-Instruct/direct | pedagogy_following | 1150 | 0.0687 | 0.0661 |
| Qwen2.5-Math-7B-Instruct/direct | pedagogy_following_hard | 327 | 0.0795 | 0.1346 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding_generation | 1150 | 0.0713 | 0.0652 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding_generation_hard | 327 | 0.0520 | 0.1284 |
| TutorRL-7B/direct | pedagogy_following | 1150 | 0.5748 | 0.4122 |
| TutorRL-7B/direct | pedagogy_following_hard | 327 | 0.5352 | 0.4067 |
| TutorRL-7B/direct | scaffolding_generation | 1150 | 0.3339 | 0.3078 |
| TutorRL-7B/direct | scaffolding_generation_hard | 327 | 0.3792 | 0.3486 |

| Arm | Dialogue family / overlap split | Pairs | Native strict win | LREC strict win |
| --- | --- | --- | --- | --- |
| Qwen2.5-7B-Instruct/direct | pedagogy/full | 1477 | 0.4157 | 0.3209 |
| Qwen2.5-7B-Instruct/direct | pedagogy/complete_excluded | 987 | 0.4124 | 0.3131 |
| Qwen2.5-7B-Instruct/direct | pedagogy/prefix_excluded | 795 | 0.4302 | 0.3182 |
| Qwen2.5-7B-Instruct/direct | pedagogy/missing_stem | 210 | 0.5000 | 0.4476 |
| Qwen2.5-7B-Instruct/direct | pedagogy/known_unseen | 139 | 0.4604 | 0.3165 |
| Qwen2.5-7B-Instruct/direct | scaffolding/full | 1477 | 0.2417 | 0.2187 |
| Qwen2.5-7B-Instruct/direct | scaffolding/complete_excluded | 987 | 0.2533 | 0.2320 |
| Qwen2.5-7B-Instruct/direct | scaffolding/prefix_excluded | 795 | 0.2704 | 0.2465 |
| Qwen2.5-7B-Instruct/direct | scaffolding/missing_stem | 210 | 0.3048 | 0.2476 |
| Qwen2.5-7B-Instruct/direct | scaffolding/replay_178 | 178 | 0.2640 | 0.2416 |
| Qwen2.5-7B-Instruct/direct | scaffolding/known_unseen | 139 | 0.3022 | 0.2518 |
| Qwen2.5-Math-7B-Instruct/direct | pedagogy/full | 1477 | 0.0711 | 0.0812 |
| Qwen2.5-Math-7B-Instruct/direct | pedagogy/complete_excluded | 987 | 0.0871 | 0.1013 |
| Qwen2.5-Math-7B-Instruct/direct | pedagogy/prefix_excluded | 795 | 0.0969 | 0.1182 |
| Qwen2.5-Math-7B-Instruct/direct | pedagogy/missing_stem | 210 | 0.1667 | 0.2048 |
| Qwen2.5-Math-7B-Instruct/direct | pedagogy/known_unseen | 139 | 0.0719 | 0.0719 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding/full | 1477 | 0.0670 | 0.0792 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding/complete_excluded | 987 | 0.0841 | 0.1044 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding/prefix_excluded | 795 | 0.0906 | 0.1233 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding/missing_stem | 210 | 0.1381 | 0.2333 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding/replay_178 | 178 | 0.0955 | 0.0955 |
| Qwen2.5-Math-7B-Instruct/direct | scaffolding/known_unseen | 139 | 0.0791 | 0.0719 |
| TutorRL-7B/direct | pedagogy/full | 1477 | 0.5660 | 0.4110 |
| TutorRL-7B/direct | pedagogy/complete_excluded | 987 | 0.5512 | 0.4043 |
| TutorRL-7B/direct | pedagogy/prefix_excluded | 795 | 0.5560 | 0.4138 |
| TutorRL-7B/direct | pedagogy/missing_stem | 210 | 0.5381 | 0.4762 |
| TutorRL-7B/direct | pedagogy/known_unseen | 139 | 0.6187 | 0.4101 |
| TutorRL-7B/direct | scaffolding/full | 1477 | 0.3439 | 0.3169 |
| TutorRL-7B/direct | scaffolding/complete_excluded | 987 | 0.3425 | 0.3181 |
| TutorRL-7B/direct | scaffolding/prefix_excluded | 795 | 0.3509 | 0.3258 |
| TutorRL-7B/direct | scaffolding/missing_stem | 210 | 0.2905 | 0.2810 |
| TutorRL-7B/direct | scaffolding/replay_178 | 178 | 0.3483 | 0.3034 |
| TutorRL-7B/direct | scaffolding/known_unseen | 139 | 0.4029 | 0.3669 |

The full dialogue table joins 2,954 candidate–teacher pairs by key. Each family has 1,477 pairs. Complete-excluded, prefix-excluded and known-unseen have 987, 795 and 139 each. The 178-row replay covers scaffolding. Only finished dual-RM joins appear above.

### LongTutor

| Arm | View | Scored / assigned | T1 IE | T1 MR | T1 HC | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Omni-Edu-4B/B0 | gold | 210/1000 | 0.4667 | 0.0619 | 0.7952 | 0.3571 | 0.3195 |
| Omni-Edu-4B/B0 | unmatched | 176/755 | 0.4602 | 0.0398 | 0.8068 | 0.3580 | 0.3128 |
| Omni-Edu-9B/B0 | gold | 30/1000 | 0.4333 | 0.0667 | 0.8000 | 0.4000 | 0.2932 |
| Omni-Edu-9B/B0 | unmatched | 25/755 | 0.4000 | 0.0400 | 0.8400 | 0.3200 | 0.2464 |
| Qwen2.5-7B-Instruct/B0 | gold | 1000/1000 | 0.1240 | 0.0080 | 0.0050 | 0.2550 | 0.1683 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 755/755 | 0.1232 | 0.0079 | 0.0040 | 0.2450 | 0.1592 |
| Qwen2.5-7B-Instruct/strong | gold | 898/1000 | 0.2171 | 0.0200 | 0.0078 | 0.5000 | 0.3611 |
| Qwen2.5-7B-Instruct/strong | unmatched | 684/755 | 0.2105 | 0.0234 | 0.0044 | 0.5000 | 0.3663 |

### EduardoRL

| Phase | Stratum | Cells | Correct | Draws | Accuracy |
| --- | --- | --- | --- | --- | --- |
| cold | all/same | 494 | 4583 | 7904 | 0.5798 |
| cold | changed/same | 439 | 4156 | 7024 | 0.5917 |
| cold | all/transfer | 494 | 4567 | 7904 | 0.5778 |
| cold | changed/transfer | 439 | 4127 | 7024 | 0.5876 |
| cold | equal/same | 55 | 427 | 880 | 0.4852 |
| cold | equal/transfer | 55 | 440 | 880 | 0.5000 |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | all/same | 210 | 2106 | 3360 | 0.6268 |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | changed/same | 190 | 1904 | 3040 | 0.6263 |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | all/transfer | 210 | 2123 | 3360 | 0.6318 |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | changed/transfer | 190 | 1920 | 3040 | 0.6316 |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | equal/same | 20 | 202 | 320 | 0.6312 |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | equal/transfer | 20 | 203 | 320 | 0.6344 |

The cold baseline uses 16 draws per cell. A masked near-transfer gain requires a completed tutor post-test and its paired baseline.

## Slurm and checkpoint integrity

> 公开版省略逐项记录。

## Wave 4 handoff

Run these from the Mac checkout. The harvest refreshes the inventory, aggregate metrics and this report. Inspect the pending, running and completed rows before changing any jobs.

```bash
cd <REPO_ROOT>/audit/v3_vceg/v3/h100_benchmarks
bash harvest_wave3.sh

```

The staged grammar promotion waits for job 112863 to finish reading its model code. It checks the original file digest and existing controller outputs before installing the tested revision and requesting a fresh fixed-cohort diagnostic from the same coordinator. On <CLUSTER_HOST>, inspect its state with the following commands from the project root.

```bash
cat logs/wave3-wire-promotion.json logs/wave3-diagnostic-request.json
tail -n 12 logs/wave3-coordinator.log
```
