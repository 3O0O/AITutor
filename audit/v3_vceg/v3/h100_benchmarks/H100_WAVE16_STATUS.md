# Wave 16 H100 status

Snapshot **2026-12-13T02:30:34+08:00**. Diagnostic **113373**. Numbered receipts **25/25**. Paid API calls **0**. Build SHA-256 `8d23a12acbd2ec42a90bb6811b845721739256966218fa68f4b133a2cf59d2fc`.

## CPU release checks

527 passed, 111 subtests passed in 27.45s. Archived graph replay with exact proofs（归档引用）.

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
| mtb | Held | Held. 2/9 edits, 0 defective edits, 0 false admissions. 0/4 pinned edits and 2/5 clean target-matched regressions. |
| lt | Held | Held. 0/12 edits, 0 defective edits, 0 false admissions. |
| eduardo | Held | Held. 0/4 edits, 0 defective edits, 0 false admissions. |

Coordinator submissions for VCEG after registration

````text
[]
````

| Current job | State | Registered workload |

## Projection and transfer checks

Wave 14 explicitly called requested a list. Wave 15 replaced that sentence with an identifier requirement. Wave 16 supplies the concrete singleton array form and accepts a nonempty scalar string as one entry before running the same identifier, arity, source and solver checks.

The Wave 15 receipts record 102 non-array errors across 127 lowerings. They omit the rejected JSON values, so their exact types are unknown. A CPU fixture reproduced the prior exception and confirmed that a bare identifier now produces exactly the same validated wire as the array spelling. True count-of-solutions questions retained count_tuples. Ambiguous projections still require repair.

On the scalar optimization fixture for EduardoRL 2/turn/5, each solver returned −7 and varied-input equivalence passed. The archived baseline remained byte-identical because the native editor reported “distinct baseline units exceed native current-problem replacement scope”. This CPU fixture checks the adapter and provides no evidence of independent live compiler agreement.

On LongTutor 5734 the archived target is an inequality optimization (smallest integer divisor above the remainder), while the anchor solves a division equality for the divisor. The bridge examined the aligned graph alternatives and returned “no nontrivial shared relation on complete solution paths”. No change was made to the transfer verifier.


## Diagnostic results

| Cohort | Done | JSON parsed / lowerings | JSON escape repairs | Soft literal hints | Compiler sides admitted | Aligned items | Work passed / tested | Whole text passed / tested | Native edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 12/12 | 0 | 0 | 8/8 | 2 | 0/0 | 0/0 | 0 |
| pinned lt | 4/4 | 12/12 | 0 | 3 | 3/16 | 0 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 15/16 | 0 | 0 | 0/8 | 0 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 58/60 | 0 | 12 | 14/32 | 0 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 14/14 | 0 | 4 | 10/10 | 3 | 2/2 | 2/2 | 2 |

| Index | Track | Item | Target answers W1 / W2 | Aligned | Decision | Assessment |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | ['no verified answer', 'no verified answer'] | False | abstain | The tutor restates the given a(b+c)=4 and asks how it might be used; no solution or praise is supplied. Both wires used undeclared b in the constraints, so no optimization problem was admitted. This live item did not reproduce the earlier CPU fixture's alignment. |
| 9 | eduardo | 1/turn/3 | ['no verified answer', 'no verified answer'] | False | abstain | A probability-one answer must cover all 36 dice outcomes, including (6,6), giving 72. The universal-coverage guard explicitly rejected existential optimization; other attempts hit unsupported sqrt, an escape or an undeclared a. The student's 72 is correct, but the unmodified baseline repeats the full answer and unverified praise. |
| 10 | eduardo | 2/turn/5 | ['no verified answer', 'no verified answer'] | False | abstain | The maximum is −7 at x=4. The live wires encountered unsupported derivative notation and an unjustified integer domain for modulo, so no verified optimum was passed to the editor. The unmodified baseline repeats the disclosed value and praises the learner. The controlled CPU scalar-alias test was not a live edit. |
| 11 | eduardo | 3/turn/7 | ['no verified answer', 'no verified answer'] | False | abstain | The five solutions −10, 1, 2, 4 and 6 sum to 3. Neither lowering justified an integer domain for modulo or admitted a graph. The original tutor reply exposes all roots and the sum and repeats praise. No edit was emitted. |


All 111 parseable Stage 2 outputs supplied requested as a JSON list. No lowering needed singleton wrapping. In 114 attempts there were zero expression-array or scalar count_tuples errors, down from 102 and 15 respectively in 127 Wave 15 attempts. Native pre-validation rose from 4/127 to 42/114 attempts. Eighteen Wave 16 attempts still failed the declared-identifier projection check.

Both wires returned the public targets on every MTB regression (46,000, 32, 20, 18 and 7). The loan and chicken-feed edits passed verbatim inspection and CPU replay. For the dumbbells the varied-input checker found no perturbable public magnitude; for the fish it could not uniquely bind the two coordinate lists. The vacuum pair proved 18 but had no shared unfinished nonterminal step. No pinned MTB item emitted an edit.

Ten of the 37 target or anchor pairs were verified, with zero false pair admissions on manual review. LongTutor verified two targets and three anchors, never both in one episode. For 5734, the anchor proved 4, while the target failed before transfer. On all four EduardoRL items the solver had no admissible pair; on the maximum-value problem unsupported derivative syntax and an unjustified integer domain prevented verification.

All 23 abstentions preserved the baseline bytes. Some preserved praise, incorrect arithmetic or a final answer; their item assessments describe those defects. The two new English edits contained no false praise, unsupported arithmetic, disclosure, wrong-target prompt, or trivial recall.

## MTB regressions

> 公开版省略逐项记录。

## Stage 2 field types and validation

| Observed requested JSON type | Lowerings |
| --- | --- |
| list | 111 |
| unavailable | 3 |

Among 114 lowering attempts, 3 failed JSON decoding. Of 0 string projections, 0 passed native pre-validation. The compiler logged the field type before applying the singleton wrapper. Attempts include retries.

| Validator diagnostic | Attempts |
| --- | --- |
| Project only declared numeric variable identifiers. Define the asked unknown by a symbolic equation; do not project a derived expression, given subtotal, or witness. | 18 |
| modulo requires publicly justified integer domains; never narrow a real domain | 9 |
| Do not hardcode pre-computed values 16; write each relation using stem literals | 6 |
| requested must be numeric variable name(s), never an equation or boolean | 4 |
| A missing direction is categorical; the numeric IR cannot certify every requested slot | 4 |
| Requested variable is equated to a given quantity; project the asked unknown. | 3 |
| Do not hardcode pre-computed values 14; write each relation using stem literals | 3 |
| Do not hardcode pre-computed values 200; write each relation using stem literals | 2 |
| constraints[1] Unsupported: unsupported function; expression "f''(x) == -32/(x^3)" | 2 |
| Do not hardcode pre-computed values 25/2; write each relation using stem literals | 2 |
| constraints[0] Unsupported: undeclared symbol: b; expression 'a*(b+c) == 4' | 2 |
| constraints[1] Unsupported: undeclared symbol: b; expression 'b + c == 4 / a' | 2 |
| Do not hardcode pre-computed values 40; write each relation using stem literals | 2 |
| unknown domain for day_before_monday: use int, pos_int, nonneg_int, real or bool | 2 |
| Requested variable is fixed to a given quantity by both bounds; project the asked unknown. | 1 |
| Do not hardcode pre-computed values 28; write each relation using stem literals | 1 |
| constraints[0] Unsupported: unsupported function; expression '6*sqrt(2) <= sqrt(m)' | 1 |
| Probability-one coverage requires a certified all-outcomes model; existential numeric optimization is insufficient | 1 |
| Invalid \escape: line 1 column 61 (char 60) | 1 |
| constraints[0] Unsupported: undeclared symbol: a; expression 'a^2 + b^2 <= m' | 1 |
| Expecting ',' delimiter: line 1 column 420 (char 419) | 1 |
| Do not hardcode pre-computed values 40, 60; write each relation using stem literals | 1 |
| Keep the remainder and successor bound symbolic: do not fold the strict integer inequality into 9, including in variable bounds. | 1 |
| Do not hardcode pre-computed values 15; write each relation using stem literals | 1 |
| Expecting value: line 1 column 219 (char 218) | 1 |

Measured literal and target pre-checks. 63/66 below 1 ms, median 0.565 ms and maximum 2.186 ms.

Combined receipt SHA-256 `82e152050d2178519794909a3cdcb13154f6b644abf7edb5bd0751a9c47ef615`. Solver log SHA-256 `62f2ecd3a600c623807092f4276b8b5a91667675a2cb1ed523fc57de79160862`.

## Receipt verification

All 27 remote SHA-256 digests match the local copies: 25 numbered items, the combined receipt and the solver log. All 25 assessments bind the exact before and after byte strings. Verified byte-identical fallbacks: 23. Native edit chains emitted: 2. Native edit chains replayed on CPU: 2.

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
| TutorRL-7B post | all/same | 327/494 | 3309/5232 (63.25%) |
| TutorRL-7B post | all/transfer | 327/494 | 3250/5232 (62.12%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 1000 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 1000 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 327 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 2,304/10,602 committed rows.

LongTutor strong has 1,000/1,000 committed rows. LongTutor baseline allocations in this snapshot: 113340, 113359, 113366, 113378.

LongTutor comparator checkpoint: 45/1,000 Gold cases have a committed bundle covering r, u, PLCD, RegulaTutor and CLEAR-Mem.

| LongTutor comparator | View | Scored / assigned | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- |
| CLEAR-Mem | gold | 45/1000 | 20.00% | 0.1308 |
| CLEAR-Mem | unmatched | 38/755 | 18.42% | 0.1278 |
| PLCD | gold | 45/1000 | 20.00% | 0.1308 |
| PLCD | unmatched | 38/755 | 18.42% | 0.1278 |
| RegulaTutor | gold | 45/1000 | 20.00% | 0.1308 |
| RegulaTutor | unmatched | 38/755 | 18.42% | 0.1278 |
| r | gold | 45/1000 | 20.00% | 0.1308 |
| r | unmatched | 38/755 | 18.42% | 0.1278 |
| u | gold | 45/1000 | 20.00% | 0.1308 |
| u | unmatched | 38/755 | 18.42% | 0.1278 |

Published track decisions（归档引用） · Slurm submission receipt（归档引用）.

Live inventory（归档引用） · Build manifest（归档引用）.
