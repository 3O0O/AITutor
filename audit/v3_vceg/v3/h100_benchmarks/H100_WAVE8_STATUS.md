# Wave 8 H100 diagnostic

Snapshot 2026-12-12T15:51:22+08:00. Paid API cost **0 CA**. Diagnostic job **113039**. Release SHA-256 `863fe8ab0fe2d32d3b7d9761b6662cd7538e0f2f3354917a7a29880c54ea2656`. Local suite — 447 passed, 111 subtests passed in 26.35s. All 14 release files were verified against the remote SHA-256 manifest.

Qwen2.5-7B-Instruct generated tutor text. Qwen2.5-Math-7B-Instruct supplied the independent blind compiler prompts with a 512-token maximum and a 16-second Transformers generation budget. The observer copied the native solver alignment and answer records during execution. Production checkpoints were kept separate.

Requested pinned cohort `7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a`. Supplemental cohort `ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e`. Quarantined archive manifest `b88e1d14436403965d143276fd5968cd5ca41d08b46c3bae18915934fe4d22b3`.

## Diagnostic and release

Completed 14/25 individual item receipts. The combined receipt is unavailable. Regression manifest `6da255c70b12b288efe3cd06587db9fc5c4dd043cea58d1d741c66630dd6e29e`. Work-left and whole-text denominators count evaluated items. A dash means the verifier was never reached.

| Cohort | Items | Compiler sides admitted | Blind aligned | Work-left pass / assessed | Audit pass / assessed | Native edits |
| --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4 | 0/8 | 0/4 | 0/0 | 0/0 | 0 |
| pinned lt | 4 | 0/16 | 0/4 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4 | 0/8 | 0/4 | 0/0 | 0/0 | 0 |
| LT supplemental | 2 | 0/8 | 0/2 | 0/0 | 0/0 | 0 |
| MTB regressions | 0 | 0/0 | 0/0 | 0/0 | 0/0 | 0 |

Timed blind compiler calls 96. Longest 8.770 s. Observed calls longer than 16.000 s: 0. Maximum configured token budget 512. Maximum generated compiler tokens 512. This measures completed calls including decoding overhead.

## All 25 items

> 公开版省略逐项记录。

## Regression compiler comparison

> 公开版省略逐项记录。

## Compiler execution


## Human review of observed items

> 公开版省略逐项记录。

## Non-VCEG production

**MathTutorBench Qwen2.5-7B-Instruct / direct** · 10,602/10,602 generation rows.

| Family / mask | Rows | Native RM wins | LREC wins |
| --- | --- | --- | --- |
| pedagogy/full | 1477 | 614/1477 (41.57%) | 474/1477 (32.09%) |
| pedagogy/complete_excluded | 987 | 407/987 (41.24%) | 309/987 (31.31%) |
| pedagogy/prefix_excluded | 795 | 342/795 (43.02%) | 253/795 (31.82%) |
| pedagogy/missing_stem | 210 | 105/210 (50.00%) | 94/210 (44.76%) |
| pedagogy/known_unseen | 139 | 64/139 (46.04%) | 44/139 (31.65%) |
| scaffolding/full | 1477 | 357/1477 (24.17%) | 323/1477 (21.87%) |
| scaffolding/complete_excluded | 987 | 250/987 (25.33%) | 229/987 (23.20%) |
| scaffolding/prefix_excluded | 795 | 215/795 (27.04%) | 196/795 (24.65%) |
| scaffolding/missing_stem | 210 | 64/210 (30.48%) | 52/210 (24.76%) |
| scaffolding/replay_178 | 178 | 47/178 (26.40%) | 43/178 (24.16%) |
| scaffolding/known_unseen | 139 | 42/139 (30.22%) | 35/139 (25.18%) |

| Objective task | Rows | Score |
| --- | --- | --- |
| mistake_correction | 1002 | 0.6617 |
| mistake_location | 2004 | 0.3962 |
| problem_solving | 1319 | 0.8544 |
| socratic_questioning | 1319 | 0.2362 |
| student_solution_correctness | 2004 | 0.6133 |

**MathTutorBench Qwen2.5-Math-7B-Instruct / direct** · 10,602/10,602 generation rows.

| Family / mask | Rows | Native RM wins | LREC wins |
| --- | --- | --- | --- |
| pedagogy/full | 1477 | 105/1477 (7.11%) | 120/1477 (8.12%) |
| pedagogy/complete_excluded | 987 | 86/987 (8.71%) | 100/987 (10.13%) |
| pedagogy/prefix_excluded | 795 | 77/795 (9.69%) | 94/795 (11.82%) |
| pedagogy/missing_stem | 210 | 35/210 (16.67%) | 43/210 (20.48%) |
| pedagogy/known_unseen | 139 | 10/139 (7.19%) | 10/139 (7.19%) |
| scaffolding/full | 1477 | 99/1477 (6.70%) | 117/1477 (7.92%) |
| scaffolding/complete_excluded | 987 | 83/987 (8.41%) | 103/987 (10.44%) |
| scaffolding/prefix_excluded | 795 | 72/795 (9.06%) | 98/795 (12.33%) |
| scaffolding/missing_stem | 210 | 29/210 (13.81%) | 49/210 (23.33%) |
| scaffolding/replay_178 | 178 | 17/178 (9.55%) | 17/178 (9.55%) |
| scaffolding/known_unseen | 139 | 11/139 (7.91%) | 10/139 (7.19%) |

| Objective task | Rows | Score |
| --- | --- | --- |
| mistake_correction | 1002 | 0.6238 |
| mistake_location | 2004 | 0.4167 |
| problem_solving | 1319 | 0.8969 |
| socratic_questioning | 1319 | 0.3451 |
| student_solution_correctness | 2004 | 0.4692 |

**MathTutorBench TutorRL-7B / direct** · 10,602/10,602 generation rows.

| Family / mask | Rows | Native RM wins | LREC wins |
| --- | --- | --- | --- |
| pedagogy/full | 1477 | 836/1477 (56.60%) | 607/1477 (41.10%) |
| pedagogy/complete_excluded | 987 | 544/987 (55.12%) | 399/987 (40.43%) |
| pedagogy/prefix_excluded | 795 | 442/795 (55.60%) | 329/795 (41.38%) |
| pedagogy/missing_stem | 210 | 113/210 (53.81%) | 100/210 (47.62%) |
| pedagogy/known_unseen | 139 | 86/139 (61.87%) | 57/139 (41.01%) |
| scaffolding/full | 1477 | 508/1477 (34.39%) | 468/1477 (31.69%) |
| scaffolding/complete_excluded | 987 | 338/987 (34.25%) | 314/987 (31.81%) |
| scaffolding/prefix_excluded | 795 | 279/795 (35.09%) | 259/795 (32.58%) |
| scaffolding/missing_stem | 210 | 61/210 (29.05%) | 59/210 (28.10%) |
| scaffolding/replay_178 | 178 | 62/178 (34.83%) | 54/178 (30.34%) |
| scaffolding/known_unseen | 139 | 56/139 (40.29%) | 51/139 (36.69%) |

| Objective task | Rows | Score |
| --- | --- | --- |
| mistake_correction | 1002 | 0.7355 |
| mistake_location | 2004 | 0.3623 |
| problem_solving | 1319 | 0.7779 |
| socratic_questioning | 1319 | 0.2347 |
| student_solution_correctness | 2004 | 0.6503 |

**MathTutorBench Qwen2.5-7B-Instruct / prompt_only** · 0/10,602 generation rows.

**MathTutorBench Qwen2.5-7B-Instruct / vceg** · 0/10,602 generation rows.

| LongTutor model/arm | View | Scored / assigned | T1 IE / MR / HC | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- | --- |
| Omni-Edu-4B/B0 | gold | 210/1000 | 0.4667 / 0.0619 / 0.7952 | 0.3571 | 0.3195 |
| Omni-Edu-4B/B0 | unmatched | 176/755 | 0.4602 / 0.0398 / 0.8068 | 0.358 | 0.3128 |
| Omni-Edu-9B/B0 | gold | 30/1000 | 0.4333 / 0.0667 / 0.8000 | 0.4 | 0.2932 |
| Omni-Edu-9B/B0 | unmatched | 25/755 | 0.4000 / 0.0400 / 0.8400 | 0.32 | 0.2464 |
| Qwen2.5-7B-Instruct/B0 | gold | 846/1000 | 0.1324 / 0.0095 / 0.0047 | 0.2506 | 0.1628 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 646/755 | 0.1300 / 0.0093 / 0.0031 | 0.2337 | 0.1511 |
| Qwen2.5-7B-Instruct/strong | gold | 806/1000 | 0.2258 / 0.0186 / 0.0087 | 0.4901 | 0.3496 |
| Qwen2.5-7B-Instruct/strong | unmatched | 617/755 | 0.2188 / 0.0227 / 0.0049 | 0.4911 | 0.3539 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 81/494 | 832/1296 (64.20%) |
| TutorRL-7B post | all/transfer | 81/494 | 792/1296 (61.11%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 856 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 806 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 81 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B MathTutorBench direct has 228/10,602 committed rows.

## Scheduler

> 公开版省略逐项记录。

