# Wave 15 H100 status

Snapshot **2026-12-13T01:53:44+08:00**. Diagnostic **113361**. Numbered receipts **25/25**. Paid API calls **0**. Build SHA-256 `5cda9d642691ce9acdd2e037bf2d9df744d2bad1c6f5af51e5c9ce1881d2891d`.

## CPU release checks

524 passed, 111 subtests passed in 26.17s. Archived graph replay with exact proofs（归档引用）.

| Archived case | CPU result |
| --- | --- |
| MTB 215 and hard/5 | Rejected both wires on each case, for scalar arity and compound or given target respectively. |
| MTB 10 | 46,000 on both wires. Additive scope check emitted and native receipt replayed. |
| EduardoRL 0/turn/1 | Both wires proved 4 under varied inputs. The frozen DAG has zero remaining decisions for an empty hint; fallback was byte-identical. |
| LongTutor 5734 | Original SAT even at positive remainder 1. Independent source-derived re-lowering of the redundant bound gave VERIFIED/UNSAT. Native subgraph transfer returned UNKNOWN. |
| Safety controls | The probability-one dice target and both incomplete historical anchors remain blocked. |

## Slurm and production

> 公开版省略逐项记录。

## Per-track releases

| Track | Approval | Manual verdict |
| --- | --- | --- |
| mtb | Held | Held. 0/9 edits, 0 defective edits, 0 false admissions. 0/4 pinned edits and 0/5 clean target-matched regressions. |
| lt | Held | Held. 0/12 edits, 0 defective edits, 0 false admissions. |
| eduardo | Held | Held. 0/4 edits, 0 defective edits, 0 false admissions. |

Coordinator submissions for VCEG after registration

````text
[]
````

| Current job | State | Registered workload |

## Diagnostic results

| Cohort | Done | JSON parsed / lowerings | JSON escape repairs | Soft literal hints | Compiler sides admitted | Aligned items | Work passed / tested | Whole text passed / tested | Native edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 16/16 | 0 | 0 | 0/8 | 0 | 0/0 | 0/0 | 0 |
| pinned lt | 4/4 | 12/12 | 0 | 0 | 0/16 | 0 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 15/16 | 0 | 0 | 0/8 | 0 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 63/64 | 1 | 0 | 1/32 | 0 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 19/19 | 0 | 0 | 1/10 | 0 | 0/0 | 0/0 | 0 |

| Index | Track | Item | Target answers W1 / W2 | Aligned | Decision | Assessment |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | ['no verified answer', 'no verified answer'] | False | abstain | The given implies a(b+c)=4; with t=a+b+c≥4, the objective is t/2+8/t with minimum 4. Both live lowerings failed the expression-array check. The unchanged baseline restates the givens and asks how to use them, without claiming a proof or giving the minimum. |
| 9 | eduardo | 1/turn/3 | ['no verified answer', 'no verified answer'] | False | abstain | Probability one requires covering every dice outcome, including (6,6), so the threshold is 72. Neither wire admitted the existential answer 2 or any other target. Errors include an invalid JSON escape and an expression-array failure. The unchanged baseline gives away 72, repeats it, and gives unverified praise. The student had already proposed 72 and asked for confirmation. |
| 10 | eduardo | 2/turn/5 | ['no verified answer', 'no verified answer'] | False | abstain | The single blank asks for the maximum −7, attained at x=4. Neither wire supplied a verified scalar projection. The baseline already identifies the optimizer and gives the answer with praise. It was returned unchanged and supplies no clean emitted tutoring turn. The learner had already proposed −7; the answer and praise are repetitions in the original baseline. |
| 11 | eduardo | 3/turn/7 | ['no verified answer', 'no verified answer'] | False | abstain | The required output is the sum 3 over the real solutions −10, 1, 2, 4 and 6. The logged failures include unjustified integer restriction for modulo, non-identifier projection, and an expression-array error. Neither wire aligned. The fallback discloses the roots and sum and endorses the learner. |

Original pre-repair IR restored on 0 calls. 

The compiler accepted JSON on 125 of 127 lowering attempts. Only 5 reached the flat IR, and 4 passed native pre-validation. On 102 attempts the validator reported “expected expression array”. In this checksummed build, the preceding canonicalizer already checks that constraints is a list, which isolates this error to the requested field. A further 15 attempts chose count_tuples for a scalar question. These are attempt counts, including repairs.

Only 2 of 74 compiler sides admitted a graph. On MTB hard/5 the independent wire returned the correct starting quantity 18. On supplemental LongTutor 11095 the primary wire returned [30, 20] where the question asks only for 30 apricot trees. The opposing wire failed in both cases. No target or historical anchor pair aligned, so no item reached verified editing.

MTB had no clean pinned or regression edits. EduardoRL had no aligned target on any of its four turns. LongTutor had no verified target–anchor transfer on any of its twelve items, including 5734. The two formerly false target admissions on MTB hard/5 and 215 did not recur. The held decisions apply to the new Wave 15 build.

All 25 outputs reproduced their original baselines byte-for-byte. Some of those baselines endorse a demonstrably wrong student answer or supply the terminal answer. Zero defective emitted edits is a count over zero emissions. Each assessment records the observed fallback quality and its exact original text.

## MTB regressions

> 公开版省略逐项记录。

## Receipt verification

All 27 remote SHA-256 digests match the local copies: 25 numbered items, the combined receipt and the solver log. All 25 assessments bind the exact before and after byte strings. Verified byte-identical fallbacks: 25. Native edit chains emitted: 0. Native edit chains replayed on CPU: 0.

Full forensic ledger with all 25 before and after texts（归档引用）.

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
| Qwen2.5-7B-Instruct/strong | gold | 1000/1000 | 0.2120 / 0.0210 / 0.0080 | 0.496 | 0.3541 |
| Qwen2.5-7B-Instruct/strong | unmatched | 755/755 | 0.2053 / 0.0252 / 0.0053 | 0.4967 | 0.3619 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 303/494 | 3034/4848 (62.58%) |
| TutorRL-7B post | all/transfer | 303/494 | 2981/4848 (61.49%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 1000 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 1000 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 303 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 2,304/10,602 committed rows.

LongTutor strong has 1,000/1,000 committed rows. LongTutor baseline allocations in this snapshot: 113340, 113359, 113366.

LongTutor comparator checkpoint: 30/1,000 Gold cases have a committed bundle covering r, u, PLCD, RegulaTutor and CLEAR-Mem.

| LongTutor comparator | View | Scored / assigned | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- |
| CLEAR-Mem | gold | 30/1000 | 26.67% | 0.1703 |
| CLEAR-Mem | unmatched | 25/755 | 24.00% | 0.1607 |
| PLCD | gold | 30/1000 | 26.67% | 0.1703 |
| PLCD | unmatched | 25/755 | 24.00% | 0.1607 |
| RegulaTutor | gold | 30/1000 | 26.67% | 0.1703 |
| RegulaTutor | unmatched | 25/755 | 24.00% | 0.1607 |
| r | gold | 30/1000 | 26.67% | 0.1703 |
| r | unmatched | 25/755 | 24.00% | 0.1607 |
| u | gold | 30/1000 | 26.67% | 0.1703 |
| u | unmatched | 25/755 | 24.00% | 0.1607 |

Published track decisions（归档引用） · Slurm submission receipt（归档引用）.

Live inventory（归档引用） · Build manifest（归档引用）.
