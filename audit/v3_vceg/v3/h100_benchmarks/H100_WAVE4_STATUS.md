# Wave 4 H100 verification


Track-specific VCEG release decisions: mtb **open**, lt **held**, eduardo **held**.

## Diagnostic and production release

The fixed cohort has four items per track. Compiler **Qwen2.5-7B-Instruct**. Receipt hash `530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35`. Deployed hash `530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35`.

Deployment SHA-256 comparison covered 55 local scripts and templates. Mismatches: []. Per-file remote hashes（归档引用）

The ordered public inputs, dialogue prefixes and pinned anchors match job 112863. Cohort SHA-256 `7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a`.

| Track | Assigned | Compiler sides admitted / assigned | Blind alignment | Work-left passed / assessed | Whole-text passed / assessed | Verified edits |
| --- | --- | --- | --- | --- | --- | --- |
| mtb | 4 | 4/8 | 2 | 1/1 | 1/1 | 1 |
| lt | 4 | 5/16 | 0 | 0/0 | 0/0 | 0 |
| eduardo | 4 | 0/8 | 0 | 0/0 | 0/0 | 0 |

Work and whole-text columns count items on which a verifier ran. An edit requires every release check on the final text. A declined edit preserves every byte of the cached baseline.

| Track | Item | Target / anchor alignment | Final decision | First failing check or last diagnostic |
| --- | --- | --- | --- | --- |
| eduardo | 0/turn/1 | False / None | abstain | invalid model JSON object |
| eduardo | 1/turn/3 | False / None | abstain | invalid model JSON object |
| eduardo | 2/turn/5 | False / None | abstain | invalid model JSON object |
| eduardo | 3/turn/7 | False / None | abstain | solver UNKNOWN: Unsupported: mod requires integer arguments |

## Investigation of job 112863

> 公开版省略逐项记录。

## Completed and partial benchmarks

TutorRL-7B MathTutorBench dialogue rows. Rates use strict candidate-over-teacher wins.

| Family / split | Rows | Native 1.5B wins | LREC 0.5B wins |
| --- | --- | --- | --- |
| pedagogy/full | 1477 | 836 (56.60%) | 607 (41.10%) |
| pedagogy/complete_excluded | 987 | 544 (55.12%) | 399 (40.43%) |
| pedagogy/prefix_excluded | 795 | 442 (55.60%) | 329 (41.38%) |
| pedagogy/missing_stem | 210 | 113 (53.81%) | 100 (47.62%) |
| pedagogy/known_unseen | 139 | 86 (61.87%) | 57 (41.01%) |
| scaffolding/full | 1477 | 508 (34.39%) | 468 (31.69%) |
| scaffolding/complete_excluded | 987 | 338 (34.25%) | 314 (31.81%) |
| scaffolding/prefix_excluded | 795 | 279 (35.09%) | 259 (32.58%) |
| scaffolding/missing_stem | 210 | 61 (29.05%) | 59 (28.10%) |
| scaffolding/replay_178 | 178 | 62 (34.83%) | 54 (30.34%) |
| scaffolding/known_unseen | 139 | 56 (40.29%) | 51 (36.69%) |

| TutorRL-7B objective column | Rows | Score |
| --- | --- | --- |
| mistake_correction | 1002 | 0.7355 |
| mistake_location | 2004 | 0.3623 |
| problem_solving | 1319 | 0.7779 |
| socratic_questioning | 1319 | 0.2347 |
| student_solution_correctness | 2004 | 0.6503 |

| LongTutor model / arm | View | Scored / assigned | T1 IE / MR / HC | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- | --- |
| Omni-Edu-4B/B0 | gold | 210/1000 | 0.4667 / 0.0619 / 0.7952 | 0.3571 | 0.3195 |
| Omni-Edu-4B/B0 | unmatched | 176/755 | 0.4602 / 0.0398 / 0.8068 | 0.3580 | 0.3128 |
| Omni-Edu-9B/B0 | gold | 30/1000 | 0.4333 / 0.0667 / 0.8000 | 0.4000 | 0.2932 |
| Omni-Edu-9B/B0 | unmatched | 25/755 | 0.4000 / 0.0400 / 0.8400 | 0.3200 | 0.2464 |
| Qwen2.5-7B-Instruct/B0 | gold | 780/1000 | 0.1397 / 0.0103 / 0.0051 | 0.2577 | 0.1678 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 600/755 | 0.1367 / 0.0100 / 0.0033 | 0.2433 | 0.1568 |
| Qwen2.5-7B-Instruct/strong | gold | 806/1000 | 0.2258 / 0.0186 / 0.0087 | 0.4901 | 0.3496 |
| Qwen2.5-7B-Instruct/strong | unmatched | 617/755 | 0.2188 / 0.0227 / 0.0049 | 0.4911 | 0.3539 |

Rows above use the latest scored files. The checkpoint can contain later generations. The unmatched view has 755 assigned rows.

| Live checkpoint | Committed |
| --- | --- |
| eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 39 |
| eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |
| lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 780 |
| lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 806 |

| EduardoRL phase | View | Scored pairs | Correct / draws | Accuracy |
| --- | --- | --- | --- | --- |
| cold | all/same | 494 | 4583/7904 | 57.98% |
| cold | all/transfer | 494 | 4567/7904 | 57.78% |
| TutorRL-7B post | all/same | 39 | 426/624 | 68.27% |
| TutorRL-7B post | all/transfer | 39 | 381/624 | 61.06% |

## Slurm and Wave 5 handoff

> 公开版省略逐项记录。

