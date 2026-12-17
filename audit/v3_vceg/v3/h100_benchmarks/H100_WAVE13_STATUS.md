# Wave 13 H100 status

Snapshot **2026-12-13T00:15:43+08:00**. Diagnostic **113320**. Numbered receipts **25/25**. Paid API calls **0**. Build SHA-256 `41eff211fa994b2157dd8896634d68457b25e9e761bc984ec1bc87cc61563141`.

## CPU release checks

513 passed, 111 subtests passed in 27.66s. Both archived Wave 12 graph pairs passed varied-input equivalence and native receipt-chain replay.

| Archived item | Verified arithmetic on the two paths | Verbatim CPU output |

CPU graph hashes and native receipts（归档引用）.

## Slurm and production

> 公开版省略逐项记录。

## Per-track releases

| Track | Approval | Manual verdict |
| --- | --- | --- |
| mtb | Held | Held. 2/9 edits, 0 defective edits, 0 false admissions. 1/4 pinned edits and 1/5 clean target-matched regressions. |
| lt | Held | Held. 0/12 edits, 0 defective edits, 1 false admissions. |
| eduardo | Held | Held. 0/4 edits, 0 defective edits, 0 false admissions. |

Coordinator submissions for VCEG after registration

````text
[]
````

## Diagnostic results

| Cohort | Done | JSON parsed / lowerings | JSON escape repairs | Soft literal hints | Compiler sides admitted | Aligned items | Work passed / tested | Whole text passed / tested | Native edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 13/13 | 0 | 4 | 7/8 | 2 | 1/1 | 1/1 | 1 |
| pinned lt | 4/4 | 12/12 | 0 | 3 | 0/16 | 0 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 14/14 | 0 | 2 | 4/8 | 0 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 60/60 | 0 | 13 | 16/32 | 0 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 15/15 | 0 | 1 | 7/10 | 1 | 1/1 | 1/1 | 1 |

| Index | Track | Item | Target answers W1 / W2 | Aligned | Decision | Assessment |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | [[4], [4]] | False | abstain | Both lowered optimizations used the positive-domain substitution b+c=4/a and returned the correct minimum 4. The varied relation exceeded the expression-node budget. The retained tutor turn asks how the constraint can simplify the problem. |
| 9 | eduardo | 1/turn/3 | [[2], [2]] | False | abstain | Both wires minimized m over a feasible dice pair, yielding 2. Probability one requires coverage of every pair, including (6,6), giving 72. The varied-input proof returned UNKNOWN on its expression budget. No incorrect graph pair or edit was released. The cached reply still endorses and gives away the solution. |
| 10 | eduardo | 2/turn/5 | ['no verified answer', 'no verified answer'] | False | abstain | The two repairs did not project exactly the one requested blank after hints for the folded value 32. Neither verified an optimum. The fallback still states the maximizing x and maximum and praises the learner. |
| 11 | eduardo | 3/turn/7 | ['no verified answer', 'no verified answer'] | False | abstain | The output must be a scalar sum over all valid roots. Numeric projection checks and an infeasible formulation blocked compilation. The fallback gives the entire root list, sum and praise. |

MathTutorBench passed the pinned requirement with the gift-bag edit. Only the dumbbell regression emitted. The loan had two answers of 46,000 but exceeded the expression-node budget in varied-input verification. The chicken and vacuum forward wires projected a given quantity. The snail forward wire failed numeric projection after a literal hint.

LongTutor produced no verified historical edits. Target and anchor certification did not jointly yield a usable transfer. On supplemental item 17 the two anchor wires agreed on the numeric value but omitted the requested direction and number of decimal places. The anchor was falsely admitted in isolation. No edit reached the learner.

EduardoRL had no verified edits. The varied-input prover reached its expression-node budget on the first two turns, including the coincidentally agreeing but incorrect threshold 2 on turn 3. The remaining turns failed numeric projection, feasibility or requested-coordinate checks. Byte-identical fallback preserved the original replies.

## MTB regressions

> 公开版省略逐项记录。

## Latest production tables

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
| Qwen2.5-7B-Instruct/B0 | gold | 1000/1000 | 0.1240 / 0.0080 / 0.0050 | 0.255 | 0.1683 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 755/755 | 0.1232 / 0.0079 / 0.0040 | 0.245 | 0.1592 |
| Qwen2.5-7B-Instruct/strong | gold | 996/1000 | 0.2098 / 0.0211 / 0.0080 | 0.495 | 0.3538 |
| Qwen2.5-7B-Instruct/strong | unmatched | 755/755 | 0.2053 / 0.0252 / 0.0053 | 0.4967 | 0.3619 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 231/494 | 2287/3696 (61.88%) |
| TutorRL-7B post | all/transfer | 231/494 | 2290/3696 (61.96%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 1000 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 996 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 234 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 1,692/10,602 committed rows.

LongTutor strong has 4 Gold rows left before the coordinator advances to lt-baselines.

Published track decisions（归档引用） · Slurm submission receipt（归档引用）.

Live inventory（归档引用） · Build manifest（归档引用）.
