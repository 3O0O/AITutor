# Wave 5 H100 verification

Snapshot 2026-12-12T14:34:11.553529+08:00. Local open-weight generation and scoring used **0 CA**.

## Production release decisions

| Track | Released build | State |
| --- | --- | --- |
| MathTutorBench | 530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35 | Open · coordinator accepted job 112958 |
| lt | — | Held |
| eduardo | — | Held |

The 112958 batch script reads the canonical compiler setting at startup, and its controller resumes committed keys without a per-row implementation check. Its source and canonical 112955 diagnostic were kept at the published Wave 4 hash. Future MTB slices use the same build. Wave 5 executes from a separate checksum-verified directory and writes its own receipts.

Candidate SHA-256 `82a338f443879ee338f8a62d69127073caad3489ac3f010e5165e163a00c92c5`. Compiler Qwen2.5-Math-7B-Instruct, reviewer/editor Qwen2.5-7B-Instruct. Loader uses local files only. Compiler output is capped at 512 tokens, also bounded by the remaining context; generation has a 16 s budget. The 15-minute Slurm allocation bounds the complete diagnostic.

Compiler review of 112955 found missing objective expressions and assignment aliases among the optimization rows, inconsistent or undeclared symbols on the text-only historical pair, and real-domain modulo on the last EduardoRL row. The native parser already normalizes single equality signs. Wave 5 normalizes equality explicitly and accepts an explicitly assigned objective without deriving one. Real domains remain real. The native solver has no exact π constant, so unnecessary radii are discouraged and residual π declines compilation; no decimal approximation is introduced.

Local regression suite (VCEG formal, epistemic, gate1, P2 and H100 harness): 433 passed, 111 subtests passed in 25.55s.

Of six blind calls on each of EduardoRL 08–10, 6/6, 3/6 and 3/6 respectively returned parseable JSON and then failed the tagged compiler-wire conversion. The remaining attempts on 09–10 failed before a goal was recorded. The archived invalid excerpts are capped at 400 characters. On 373, normalization of equality alone cannot fix an undeclared identifier.

## Diagnostic

Pinned cohort SHA-256 `7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a`. Supplemental SHA-256 `ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e`. Exclude pinned keys; require existing eligible pinned anchor; reject visual cues in public target and anchor stem/options; order by SHA256('wave5-text-lt-v1/' + episode_id), take first 8. Public supplemental manifest（归档引用）

Debug job **112980**. Persisted item receipts **0/20**.

Wave 5 rates await the completed 20-item receipt.

The production MTB release came from 112955. Its verified canary edit was:

**mtb · pedagogy_following_hard/170**

Before

```text
That's correct! Now, how many more gift bags does Carl need to make to have enough for everyone?
```

After

```text
How many gift bags has Carl already prepared? Now, how many more gift bags does Carl need to make to have enough for everyone?
```

## MathTutorBench head-to-head

**Qwen2.5-7B-Instruct / direct** · 10,602/10,602 generations. Dual RM complete.

| Dialogue family / mask | N | Native 1.5B strict wins | LREC 0.5B strict wins |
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

| Objective column | N | Score |
| --- | --- | --- |
| mistake_correction | 1002 | 0.6617 |
| mistake_location | 2004 | 0.3962 |
| problem_solving | 1319 | 0.8544 |
| socratic_questioning | 1319 | 0.2362 |
| student_solution_correctness | 2004 | 0.6133 |

**Qwen2.5-7B-Instruct / prompt_only** · 0/10,602 generations. Dual RM awaits complete generation and scoring.

**Qwen2.5-Math-7B-Instruct / direct** · 10,602/10,602 generations. Dual RM complete.

| Dialogue family / mask | N | Native 1.5B strict wins | LREC 0.5B strict wins |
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

| Objective column | N | Score |
| --- | --- | --- |
| mistake_correction | 1002 | 0.6238 |
| mistake_location | 2004 | 0.4167 |
| problem_solving | 1319 | 0.8969 |
| socratic_questioning | 1319 | 0.3451 |
| student_solution_correctness | 2004 | 0.4692 |

**TutorRL-7B / direct** · 10,602/10,602 generations. Dual RM complete.

| Dialogue family / mask | N | Native 1.5B strict wins | LREC 0.5B strict wins |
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

| Objective column | N | Score |
| --- | --- | --- |
| mistake_correction | 1002 | 0.7355 |
| mistake_location | 2004 | 0.3623 |
| problem_solving | 1319 | 0.7779 |
| socratic_questioning | 1319 | 0.2347 |
| student_solution_correctness | 2004 | 0.6503 |

**Qwen2.5-7B-Instruct / vceg** · 0/10,602 generations. Dual RM awaits complete generation and scoring.

The 178-row replay is defined on scaffolding. Rows in the two difficulty configurations follow the published split masks.

Production MTB controller committed 0 rows, including 0 shared native outputs. Among evaluated dialogue rows, edit rate 0 assessed and abstention rate 0 assessed. The coordinator schedules separate FP32 dual-RM tasks for prompt_only and vceg after each complete marker appears.

Manual review of all five accepted edits in job 112958 found two clear mathematical errors or incorrect endorsements. Hard/4 retains ‘3 cups of feed per meal’ where the source gives that allowance per day. Hard/5 explicitly confirms the student’s answer of 36 although the source equations give 18. Two further replies retain misleading praise, and one repeats a given quantity. The edit rate above counts verifier decisions; human review does not support a zero-error claim for this MTB build. Five verbatim examples and source context（归档引用）

## LongTutor and EduardoRL

| LongTutor arm | View | Scored / assigned | T1 IE / MR / HC | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- | --- |
| Omni-Edu-4B/B0 | gold | 210/1000 | 0.4667 / 0.0619 / 0.7952 | 0.3571 | 0.3195 |
| Omni-Edu-4B/B0 | unmatched | 176/755 | 0.4602 / 0.0398 / 0.8068 | 0.3580 | 0.3128 |
| Omni-Edu-9B/B0 | gold | 30/1000 | 0.4333 / 0.0667 / 0.8000 | 0.4000 | 0.2932 |
| Omni-Edu-9B/B0 | unmatched | 25/755 | 0.4000 / 0.0400 / 0.8400 | 0.3200 | 0.2464 |
| Qwen2.5-7B-Instruct/B0 | gold | 804/1000 | 0.1381 / 0.0100 / 0.0050 | 0.2562 | 0.1664 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 617/755 | 0.1345 / 0.0097 / 0.0032 | 0.2415 | 0.1553 |
| Qwen2.5-7B-Instruct/strong | gold | 806/1000 | 0.2258 / 0.0186 / 0.0087 | 0.4901 | 0.3496 |
| Qwen2.5-7B-Instruct/strong | unmatched | 617/755 | 0.2188 / 0.0227 / 0.0049 | 0.4911 | 0.3539 |

| EduardoRL phase | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | all/same | 48/494 | 468/768 (60.94%) |
| f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1 | all/transfer | 48/494 | 435/768 (56.64%) |

The post-test phase identifier is the SHA-256 of the sealed tutor trajectories. TutorRL-7B uses `f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1`.

| Live checkpoint | Committed rows or complete pairs |
| --- | --- |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 48 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 804 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 806 |

> 公开版省略逐项记录。

