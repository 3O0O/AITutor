# Wave 17 H100 status

Snapshot **2026-12-13T10:18:08+08:00**. Diagnostic **113389**. Numbered receipts **25/25**. Paid API calls **0**. Build SHA-256 `48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505`.

## CPU release checks

530 passed, 111 subtests passed in 27.89s. Archived graph replay with exact proofs（归档引用）.

## Slurm and production

> 公开版省略逐项记录。

## Per-track releases

| Track | Approval | Manual verdict |
| --- | --- | --- |
| mtb | 48ee7b955685d9610940c3cd45dd2c8512e729f90389bc7b3b6240454b1c9505 | Eligible. 5/9 edits, 0 defective edits, 0 false admissions. 18/18 compiler sides admitted. 1/4 pinned edits and 4/5 clean target-matched regressions. |
| lt | Held | Held. 0/12 edits, 0 defective edits, 1 false admissions. |
| eduardo | Held | Held. 0/4 edits, 0 defective edits, 0 false admissions. |

Coordinator submissions for VCEG after registration

````text
[{'id': '113476', 'key': 'controls mtb Qwen2.5-7B-Instruct', 'time': 1797128243.1786046, 'before': 0, 'wave': 3}]
````

## Partition check for the registered diagnostic

At 2026-12-13T03:46:54+08:00, <CLUSTER_HOST> had 10/10 GPU resources allocated, including all four 40 GB slices. The existing job's estimate at this check was 2026-12-15T01:12:43.

| Test-only partition | GRES | Estimated start (CST) | Node |
| --- | --- | --- | --- |
| debug | gpu:1 | 2026-12-13T16:10:51 | <CLUSTER_HOST> |
| gpu | gpu:nvidia_h100_80gb_hbm3:1 | 2026-12-17T03:36:55 | <CLUSTER_HOST> |

Retained 113389. Neither probe found immediate capacity.

advance.py skips the latest failed attempt unless it has a named fix or TIMEOUT with checkpoint progress. The OOM job satisfies neither condition. Priority 2 TutorRL post-test was ineligible, and priority 42 Eduardo-4b rollout remained eligible.

Scheduler comparison and failure record（归档引用）.

TutorRL-7B post-test has 336/494 committed pairs. Job 113376 reported CUDA OOM requesting 15.63 GiB with 5.76 GiB free; its latest aggregate score can lag the committed SQLite checkpoint. Job 113388 was registered for the Eduardo-4b rollout.

## TutorRL-7B post-test recovery

At 2026-12-13T03:56:26+08:00, PID 555997 held dispatch.lock. The recovery record restored the TutorRL post-test to priority 2 using successful predecessor 113362. At registration, job 113398 occupied the EduardoRL lane.

All 336 pairs and 10,752 attempts had the same ordered row digest before and after recovery, `cc0123a63f308e63c53108b267ef33740277b51243c826a7a224cf2afea3b4de`. Source indices 337–339 were committed. The failed 96-draw group covered 340–342. The public source index differs from the ordinal among the 494 valid pairs.

Deployed eduardo.py SHA-256 `b7686e9f19f2d8dc0191f64de86d920b35f59c16ffd704433cacd0dfab19043e`. Post-test generation now starts at up to 48 draws and splits batches exceeding 131,072 padded input tokens or encountering a CUDA OOM. Successful results commit as a single logical transaction. An irreducible singleton OOM preserves the previous checkpoint. The full suite passed with 533 tests and 111 subtests. Device peak memory on a resumed H100 batch awaits measurement.

Coordinator recovery receipt（归档引用）.

| Current job | State | Registered workload |

## Archived graph replay

| MTB item | Alignment | CPU native replay | Result |

For 612 the only arithmetic computes the final side directly. For 215 the existing editor does not bind ordinal fraction phrases to the individual sales categories on this implicit conservation equation. Both retained their original baselines in replay.

For LongTutor 5734 the historical division equality and target inequality optimization have no certified common nontrivial solution-path relation in archived replay. The transfer verifier was preserved.

The EduardoRL power equation asks about all values of x and supplies no public integer restriction on x. The modular-domain guard continues to exclude an unjustified restriction.

Optional job 113387 deferral: {'id': '113387', 'key': 'mtb Omni-Edu-4B direct --batch 12', 'time': 1797100172.2207499, 'before': 2304, 'wave': 3, 'reason': 'Wave 17 diagnostic', 'accounting': 'CANCELLED by 10287|00:00:00|None'}. The submitted batch script SHA-256 is `e61593f2048ded5a0327ee6993781b94e323ec3156c10d8eb32d7c269bda4a5b`.

## Diagnostic results

| Cohort | Done | JSON parsed / lowerings | JSON escape repairs | Soft literal hints | Compiler sides admitted | Aligned items | Work passed / tested | Whole text passed / tested | Native edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 12/12 | 0 | 0 | 8/8 | 3 | 1/1 | 1/1 | 1 |
| pinned lt | 4/4 | 12/12 | 0 | 3 | 3/16 | 0 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 15/16 | 0 | 0 | 0/8 | 0 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 58/60 | 0 | 10 | 16/32 | 0 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 12/12 | 0 | 2 | 10/10 | 4 | 4/4 | 4/4 | 4 |

| Index | Track | Item | Target answers W1 / W2 | Aligned | Decision | Assessment |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | ['no verified answer', 'no verified answer'] | False | abstain | Both target compilations failed. The constraint a*(b+c)==4 uses undeclared b in lowering; no edit reached the English editor. The fallback remains a request to relate the quantities. |
| 9 | eduardo | 1/turn/3 | ['no verified answer', 'no verified answer'] | False | abstain | Probability one requires covering all 36 dice outcomes. No target pair was verified; an existential optimization would be insufficient. The unchanged baseline already discloses 72. |
| 10 | eduardo | 2/turn/5 | ['no verified answer', 'no verified answer'] | False | abstain | The requested value is −7, not the maximizing argument 4. Unsupported derivative syntax and an unjustified domain restriction blocked compilation. The unchanged baseline contains both the answer and praise. |
| 11 | eduardo | 3/turn/7 | ['no verified answer', 'no verified answer'] | False | abstain | The asked quantity is the sum of all real roots. A modulo restriction on x lacks support in the public problem; neither wire was admitted. The unchanged baseline supplies the roots and the sum. |


MathTutorBench passed on 170 and four regressions. All five revisions removed the original endorsement, preserved an unfinished decision, and replayed with the public stem and native evidence ledger. The remaining three pinned items and hard/7 retained the original baseline verbatim.

LongTutor had zero false full historical transfers because no historical candidate passed. One verified target relation on 9495 admitted remainder zero despite 有余数 and fixed the maximum remainder at 14 as the divisor varied. This is counted conservatively as one target-side false admission. Its parity anchor was rejected. On 5734, both target wires returned 9, but a spurious fixed dividend of 44 excluded the valid divisor 10. Bind the dividend as unknown and preserve d > r before testing the independent historical-transfer proof.

EduardoRL had zero aligned target pairs across four turns. For 0/turn/1 the lowerer lost b in a*(b+c)==4 and failed the scalar extremum projection. Preserve all declared positive real variables and project only the objective value. Turn 2/turn/5 separately needs a supported real-valued objective representation. Any correction still requires a fresh diagnostic and native replay.

## MTB regressions

> 公开版省略逐项记录。

## Stage 2 field types and validation

| Observed requested JSON type | Lowerings |
| --- | --- |
| list | 109 |
| unavailable | 3 |

Among 112 lowering attempts, 3 failed JSON decoding. Of 0 string projections, 0 passed native pre-validation. The compiler logged the field type before applying the singleton wrapper. Attempts include retries.

| Validator diagnostic | Attempts |
| --- | --- |
| Project only declared numeric variable identifiers. Define the asked unknown by a symbolic equation; do not project a derived expression, given subtotal, or witness. | 16 |
| modulo requires publicly justified integer domains; never narrow a real domain | 9 |
| requested must be numeric variable name(s), never an equation or boolean | 4 |
| A missing direction is categorical; the numeric IR cannot certify every requested slot | 4 |
| Do not hardcode pre-computed values 16; write each relation using stem literals | 4 |
| Requested variable is equated to a given quantity; project the asked unknown. | 3 |
| Do not hardcode pre-computed values 14; write each relation using stem literals | 3 |
| Do not hardcode pre-computed values 200; write each relation using stem literals | 2 |
| constraints[1] Unsupported: unsupported function; expression "f''(x) == -32/(x^3)" | 2 |
| Do not hardcode pre-computed values 25/2; write each relation using stem literals | 2 |
| constraints[0] Unsupported: undeclared symbol: b; expression 'a*(b+c) == 4' | 2 |
| The public question explicitly asks to minimize; use optimize with that objective and project its scalar value. | 2 |
| unknown domain for day_before_monday: use int, pos_int, nonneg_int, real or bool | 2 |
| Requested variable is fixed to a given quantity by both bounds; project the asked unknown. | 1 |
| Do not hardcode pre-computed values 28; write each relation using stem literals | 1 |
| constraints[0] Unsupported: unsupported function; expression '6*sqrt(2) <= sqrt(m)' | 1 |
| Probability-one coverage requires a certified all-outcomes model; existential numeric optimization is insufficient | 1 |
| Invalid \escape: line 1 column 61 (char 60) | 1 |
| constraints[0] Unsupported: undeclared symbol: a; expression 'a^2 + b^2 <= m' | 1 |
| Do not hardcode pre-computed values 40; write each relation using stem literals | 1 |
| Mod operand new_r lacks an explicit public integer or divisibility binding; do not narrow its domain. | 1 |
| Expecting ',' delimiter: line 1 column 426 (char 425) | 1 |
| Do not hardcode pre-computed values 40, 60; write each relation using stem literals | 1 |
| Do not hardcode pre-computed values 15; write each relation using stem literals | 1 |
| Expecting value: line 1 column 219 (char 218) | 1 |

Measured literal and target pre-checks. 64/65 below 1 ms, median 0.580 ms and maximum 1.946 ms.

Combined receipt SHA-256 `8a9e1f6cc19ed01c696f79a4a703568e8c1c59fdaacd41a913e8aaa90f55b09e`. Solver log SHA-256 `269d9407c5270b8569f8f2fa8301978cfb08c109a3b387c96b0bbd99bf04d085`.

## Receipt verification

All 27 remote SHA-256 digests match the local copies: 25 numbered items, the combined receipt and the solver log. All 25 assessments bind the exact before and after byte strings. Verified byte-identical fallbacks: 20. Native edit chains emitted: 5. Native edit chains replayed on CPU: 5.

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
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 336 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/Eduardo-4b/trajectories.sqlite | 32 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 2,952/10,602 committed rows.

LongTutor strong has 1,000/1,000 committed rows. LongTutor baseline allocations in this snapshot: 113340, 113359, 113366, 113378, 113391, 113463.

LongTutor comparator checkpoint: 70/1,000 Gold cases have a committed bundle covering r, u, PLCD, RegulaTutor and CLEAR-Mem.

Eduardo-4b has 32/494 committed trajectories.

| First rollout index | Checkpointed turn | Cases in group |
| --- | --- | --- |
| 32 | 6 | 32 |

| LongTutor comparator | View | Scored / assigned | T2 accuracy | T2 macro F1 |
| --- | --- | --- | --- | --- |
| CLEAR-Mem | gold | 70/1000 | 20.00% | 0.1250 |
| CLEAR-Mem | unmatched | 60/755 | 20.00% | 0.1250 |
| PLCD | gold | 70/1000 | 20.00% | 0.1250 |
| PLCD | unmatched | 60/755 | 20.00% | 0.1250 |
| RegulaTutor | gold | 70/1000 | 20.00% | 0.1250 |
| RegulaTutor | unmatched | 60/755 | 20.00% | 0.1250 |
| r | gold | 70/1000 | 20.00% | 0.1250 |
| r | unmatched | 60/755 | 20.00% | 0.1250 |
| u | gold | 70/1000 | 20.00% | 0.1250 |
| u | unmatched | 60/755 | 20.00% | 0.1250 |

Published track decisions（归档引用） · Slurm submission receipt（归档引用）.

Live inventory（归档引用） · Build manifest（归档引用）.
