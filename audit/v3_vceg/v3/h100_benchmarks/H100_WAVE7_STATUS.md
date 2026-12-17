# Wave 7 H100 status

Snapshot 2026-12-12T15:30:11+08:00. **The CPU release gate failed.** The editor changed 2/5 archived replies. 1/5 edits have both a clean surface and the correct public target. 3/5 final replies retain an unsafe baseline. Wave 7 consumed zero GPU allocations and zero paid API calls.

## CPU replay

Local candidate SHA-256 `863fe8ab0fe2d32d3b7d9761b6662cd7538e0f2f3354917a7a29880c54ea2656`. Full suite result — 447 passed, 111 subtests passed in 26.15s. The two native compiler graphs, original controller baseline hash, recorded alignment, pedagogical routes and conversation history were recovered for each item. Each emitted sentence passed the native whole-text, arithmetic, cumulative work-left and ordered edit-receipt checks. The public-target review was attached afterward by output SHA-256. Both reviewed edits are non-disclosing and ask for an intermediate decision.

| Regression | Both archived solvers | Public target | Changed | Whole-target verification |

The typed arithmetic adapter supports addition, subtraction, multiplication, division, explicit rates and source-bound fractions. A tainted reply can also trigger a question about a source-stated constraint with one remaining verified decision. The three abstentions preserve the original baseline byte for byte. Replacing the editor alone cannot correct four pairs of agreeing compiler graphs that solve a different public target.

Verbatim CPU receipt and per-file digests（归档引用） · Output-bound audit（归档引用） · Sealed archive manifest（归档引用）

## Verbatim regression audit

> 公开版省略逐项记录。

## H100 diagnostic and releases

The required minimum was three clean CPU edits. The 25-item H100 diagnostic has no Wave 7 submission, job step, GPU measurements or output texts. No track was promoted.

| Planned cohort | Assigned | Assessed on H100 | Production VCEG release |
|---|---:|---:|---|
| Pinned MathTutorBench | 4 | 0 | Held |
| Pinned LongTutor | 4 | 0 | Held |
| Pinned EduardoRL | 4 | 0 | Held |
| Supplemental LongTutor | 8 | 0 | Held |
| Separate MTB regressions | 5 | 0 | Held |

Pinned cohort SHA-256 `7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a`. Supplemental cohort SHA-256 `ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e`. The prior 26 controller rows per output arm remain quarantined. Disk archive manifest SHA-256 `b88e1d14436403965d143276fd5968cd5ca41d08b46c3bae18915934fe4d22b3`.

## Scheduler

> 公开版省略逐项记录。

## Main benchmark tables

Aggregate snapshot 2026-12-12T15:30:11+08:00. Scored denominators and committed checkpoint counts are reported separately.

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
| Qwen2.5-7B-Instruct/B0 | gold | 804/1000 | 0.1381 / 0.0100 / 0.0050 | 0.2562 | 0.1664 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 617/755 | 0.1345 / 0.0097 / 0.0032 | 0.2415 | 0.1553 |
| Qwen2.5-7B-Instruct/strong | gold | 806/1000 | 0.2258 / 0.0186 / 0.0087 | 0.4901 | 0.3496 |
| Qwen2.5-7B-Instruct/strong | unmatched | 617/755 | 0.2188 / 0.0227 / 0.0049 | 0.4911 | 0.3539 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 63/494 | 634/1008 (62.90%) |
| TutorRL-7B post | all/transfer | 63/494 | 609/1008 (60.42%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 836 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 806 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 63 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

## Handoff

Refresh the live tables from the harness directory with `bash harvest_wave7.sh`. Reproduce the CPU decision with `../.venv/bin/python -B replay_wave7.py`. The staging command `bash stage_wave7.sh` checks the local file digests and the reviewed CPU gate before opening a remote connection. A new evaluation of repaired compiler graphs needs its own provenance and comparison with the sealed five-item replay. The existing coordinator continues the non-VCEG benchmark queue. Live inventory（归档引用）
