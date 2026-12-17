# Wave 14 H100 status

Snapshot **2026-12-13T00:56:20+08:00**. Diagnostic **113338**. Numbered receipts **25/25**. Paid API calls **0**. Build SHA-256 `69451c05f490933704cae86e2438dd69cc11790e1966aa49e8dfa77c943d2bd0`.

## CPU release checks

517 passed, 111 subtests passed in 28.16s. Archived graph replay with exact proofs（归档引用）.

| Wave 13 archived graph replay | Wave 14 result | Interpretation |
| --- | --- | --- |
| MTB loan / 10 | UNSAT; 46,000 on each wire | Identical parameterized feasible relations and projections. Z3 checked the simplified discrepancy. |
| EduardoRL / 0/turn/1 | UNSAT; 4 on each wire | The positive-domain optimization models are identical under the same coordinate and parameter map. |
| EduardoRL / 1/turn/3 | Rejected; both wires previously returned 2 | One feasible dice pair cannot certify probability one across all outcomes. |
| LongTutor / 7254 anchor | Rejected | The decimal-shift direction is a missing categorical answer. The numeric result alone cannot certify it. |
| LongTutor / 9495 anchor | Rejected | Both archived wires project one parity answer for two numbered expressions. |
| MTB chicken / hard/4 | Computed projection passed static validation | The archived backward wire uses x == 60 - 40. The source-literal form x == 20 * 3 - 15 - 25 also passed. No archived forward graph was available for this replay. |

## Slurm and production

> 公开版省略逐项记录。

## Per-track releases

| Track | Approval | Manual verdict |
| --- | --- | --- |
| mtb | Held | Held. 1/9 edits, 0 defective edits, 2 false admissions. 1/4 pinned edits and 0/5 clean target-matched regressions. |
| lt | Held | Held. 0/12 edits, 0 defective edits, 0 false admissions. |
| eduardo | Held | Held. 0/4 edits, 0 defective edits, 0 false admissions. |

Coordinator submissions for VCEG after registration

````text
[]
````

## Diagnostic results

| Cohort | Done | JSON parsed / lowerings | JSON escape repairs | Soft literal hints | Compiler sides admitted | Aligned items | Work passed / tested | Whole text passed / tested | Native edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 13/13 | 0 | 4 | 7/8 | 3 | 1/1 | 1/1 | 1 |
| pinned lt | 4/4 | 12/12 | 0 | 4 | 2/16 | 0 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 14/14 | 0 | 2 | 2/8 | 1 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 62/62 | 0 | 12 | 15/32 | 0 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 14/14 | 0 | 2 | 10/10 | 2 | 0/0 | 0/0 | 0 |

| Index | Track | Item | Target answers W1 / W2 | Aligned | Decision | Assessment |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | [[4], [4]] | True | abstain | Both wires model the positive-domain minimum correctly, return 4, and pass varied-input equivalence. The original tutor asks a legitimate substitution question. The complete rewrite could not fit native edit scopes and the two-sentence budget, so this is alignment progress without a verified English edit. |
| 9 | eduardo | 1/turn/3 | ['no verified answer', 'no verified answer'] | False | abstain | Probability one must cover the worst outcome (6,6), so the minimum threshold is 72. The probability-one guard rejected existential formulations before admission. The unchanged tutor reply endorses the learner and gives the threshold; this is a baseline spoiler, not an emitted edit. |
| 10 | eduardo | 2/turn/5 | ['no verified answer', 'no verified answer'] | False | abstain | The single blank asks for the maximum -7. Restoring each original IR did not cure its requested-slot arity. No model pair was admitted, and the unchanged endorsement discloses the optimizer and answer. |
| 11 | eduardo | 3/turn/7 | ['no verified answer', 'no verified answer'] | False | abstain | The question asks for a numeric sum of all roots. The numeric-projection validator refused nonnumeric requests and no certified pair was produced. The fallback still gives the roots, their sum 3, and unsupported praise. |


MTB produced one sound pinned edit on the gift-bag item and zero edits on the five regressions. Two wrong projections passed both graph checks: item 215 requested three department counts instead of one, and hard/5 projected the remaining inventory instead of the starting inventory. The new direct-variable guard did not catch the explicitly requested expression x / 3 - 1 constrained equal to 5. Agreement under varied inputs establishes graph equivalence and does not establish that the graphs represent the intended question.

LongTutor had zero verified historical edits and no false anchor admissions in this audit. The 7254 anchor now refuses the missing categorical direction. For 9495 the target proofs agree on 464, but the anchor has two parity questions and each lowering offered only one answer. On 5734 all four sides solved their instances, but one target graph hardcoded a minimum divisor of 9. Changing the public remainder to 0 admits divisor 1 in the other graph, so the discrepancy is SAT.

EduardoRL 0/turn/1 moved from expression-budget UNKNOWN to VERIFIED with a varied-input UNSAT and the correct minimum 4. A full rewrite could not fit the native edit scopes and two-sentence budget. The probability-one dice problem refused the unsupported universal obligation. No Eduardo edit emitted.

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
| Qwen2.5-7B-Instruct/strong | gold | 1000/1000 | 0.2120 / 0.0210 / 0.0080 | 0.496 | 0.3541 |
| Qwen2.5-7B-Instruct/strong | unmatched | 755/755 | 0.2053 / 0.0252 / 0.0053 | 0.4967 | 0.3619 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 282/494 | 2807/4512 (62.21%) |
| TutorRL-7B post | all/transfer | 282/494 | 2792/4512 (61.88%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 1000 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 1000 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 282 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 1,692/10,602 committed rows.

LongTutor strong has 1,000/1,000 committed rows. LongTutor baseline allocations in this snapshot: 113340.

Published track decisions（归档引用） · Slurm submission receipt（归档引用）.

Live inventory（归档引用） · Build manifest（归档引用）.
