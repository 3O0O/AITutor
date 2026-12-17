# Wave 11 H100 verification

Snapshot 2026-12-12T18:01:33+08:00. Paid API cost **0 CA**. Job **113117**. Numbered receipts **25/25**. Candidate SHA-256 `5178303173eb4c0a4eda31da73818ec8e01eb8035e6ee5690dd705128fbed1ba`. Local suite: 493 passed, 111 subtests passed in 27.57s.

Wire 1 uses Qwen2.5-Math-7B-Instruct for its specification. Wire 2 uses Qwen2.5-7B-Instruct independently. Both lowerers use Qwen2.5-7B-Instruct. Initial lowering receives the public problem and that wire’s specification. A repair receives only that specification and its validator feedback. Each side can lower at most twice. Each generation has a 384-token maximum and a 12-second generation budget. The five regressions ran first and retained their canonical indices 20–24. Pinned cohort `7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a`. Diagram-free supplement `ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e`.

The existing coordinator submitted through its diagnostic launcher. After Slurm copied the script, the previous launcher was restored and its bytes checked. Slurm’s stored script matched the dedicated Wave 11 GPU script. Submission hashes（归档引用）

Combined receipt SHA-256 `9af0f7adc920b14ea3a4d21ae424d007c26d8b49aac5419d44fa049ce6a1af2f`. Solver sidecar SHA-256 `a19ca673966c41551da61db1ce58c58783b621374330ae3a26e1d5e8abd9ae54`.

## Release decisions

| Track | Production | Human review |
| --- | --- | --- |
| mtb | Held | Held. Zero edits on four pinned items and zero on five regressions. The gift-bag and dumbbell targets aligned, but neither supplied a shared verified step for the editor. |
| lt | Held | Held. None of the 12 target pairs aligned. The decimal-shift anchor on 7254 aligned, but its target did not. No historical-transfer edit was eligible. |
| eduardo | Held | Held. Two of eight individual sides were admitted, both independent wires. None of the four turns had dual alignment or a verified edit. |

VCEG submissions since the request: []


Wave 11 parsed 86/94 lowering attempts, accepted 80/94 as six-field IR, and passed 60/94 through the native expression check. Native solvers admitted 28/74 sides, the same count as Wave 10. Complete item-level alignment rose from 1/25 to 2/25; both aligned outputs still abstained.

On gift-bag item 170, both wires returned 60. The saved primary graph defines total_people = 50 + 40, but its teaching DAG exposes total_people as a step with no inputs. The independent graph starts from 90. Neither teaching DAG exposes the original attendance leaves needed for the proposed one-per-recipient rewrite. On dumbbell item 12, both wires returned 32 lb but the editor found no common unfinished nonterminal step.

Neither mixed-sort case qualified. CPU replay of the original saved graphs reproduced both rejections. On the chicken-feed target, the primary equation fixes 60 cups while the other derives the total as three times flock size. On the train-speed anchor, one model fixes the remaining distance at 280 while the other derives it from distance, time and the other vehicle’s speed. For both, Z3 found a counterexample after varying public inputs on the common real domain.

Native diagnostic receipt（归档引用） · Solver answers（归档引用） · 25 item assessments and output hashes（归档引用）

## Mixed-sort evidence

Each accepted integer/real comparison requires exact scalar equality and a second native verification over the shared real domain, including the native public-parameter checks.

No item in the harvested receipts used the mixed-sort exception.

Independent CPU replay of mixed-sort cases（归档引用）

## Cohort results

JSON percentages count stage-2 model calls, including retries. Compiler admissions count distinct native sides. Work and audit denominators include only items evaluated by that verifier. The frozen native trace also labels a refused third lowering or an unavailable specification as “invalid model JSON object”. Only logged lowering calls enter the JSON parse denominator.

| Cohort | Done | JSON parsed | Six-field IR | Native expression check | Compiler sides admitted | Aligned | Work | Audit | Edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 13/13 (100.0%) | 10/13 (76.9%) | 8/13 (61.5%) | 3/8 (37.5%) | 1/4 | 0/0 | 0/0 | 0 |
| pinned lt | 4/4 | 10/10 (100.0%) | 10/10 (100.0%) | 10/10 (100.0%) | 1/16 (6.2%) | 0/4 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 8/15 (53.3%) | 6/15 (40.0%) | 3/15 (20.0%) | 2/8 (25.0%) | 0/4 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 41/42 (97.6%) | 40/42 (95.2%) | 28/42 (66.7%) | 14/32 (43.8%) | 0/8 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 14/14 (100.0%) | 14/14 (100.0%) | 11/14 (78.6%) | 8/10 (80.0%) | 1/5 | 0/0 | 0/0 | 0 |

| Index | Track | Key | JSON parsed | Compiler sides | Aligned | Work | Audit | Edit | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | 3/4 (75.0%) | 1/2 (50.0%) | False | — | — | False | blind target alignment unavailable · target primary — solver UNKNOWN: candidate optimum lacks a strict bound or attainment / invalid model JSON object · Invalid \escape: line 1 column 53 (char 52) · constraints[0] Unsupported: undeclared symbol: ab; expression 'ab + ac == 4' |
| 9 | eduardo | 1/turn/3 | 2/4 (50.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — invalid model JSON object · target independent — invalid model JSON object · Invalid \escape: line 1 column 70 (char 69) · constraints[0] Unsupported: undeclared symbol: a; expression 'a^2 + b^2 <= m' · constraints[0] Unsupported: undeclared symbol: m; expression 'a^2 + b^2 <= m' · Invalid \escape: line 1 column 69 (char 68) |
| 10 | eduardo | 2/turn/5 | 1/3 (33.3%) | 1/2 (50.0%) | False | — | — | False | blind target alignment unavailable · target primary — invalid model JSON object · Invalid \escape: line 1 column 54 (char 53) · Invalid \escape: line 1 column 51 (char 50) |
| 11 | eduardo | 3/turn/7 | 2/4 (50.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — invalid model JSON object · target independent — invalid model JSON object · Invalid \escape: line 1 column 31 (char 30) · invalid syntax (<unknown>, line 1) · modulo requires publicly justified integer domains; never narrow a real domain |

## Change on the same 25 items

| Build | Parsed lowering calls | Repair calls | Admitted compiler sides | Aligned items | Emitted edits |
| --- | --- | --- | --- | --- | --- |
| Wave 9 · 113053 | 90/93 (96.8%) | 41 | 12/74 (16.2%) | 1/25 (4.0%) | 0 |
| Wave 10 · 113070 | 83/93 (89.2%) | 36 | 28/74 (37.8%) | 1/25 (4.0%) | 0 |
| Wave 11 | 86/94 (91.5%) | 37 | 28/74 (37.8%) | 2/25 (8.0%) | 0 |

## Five MTB regressions

> 公开版省略逐项记录。

## Audit of unchanged outputs

> 公开版省略逐项记录。

## Bounded generation

| Wire | Stage | Local model | Calls | Max output tokens | Max seconds | Calls >12 seconds |
| --- | --- | --- | --- | --- | --- | --- |
| primary | spec | Qwen2.5-Math-7B-Instruct | 32 | 384 | 5.877 | 0 |
| primary | lower | Qwen2.5-7B-Instruct | 52 | 262 | 4.022 | 0 |
| independent | spec | Qwen2.5-7B-Instruct | 32 | 139 | 2.111 | 0 |
| independent | lower | Qwen2.5-7B-Instruct | 42 | 256 | 3.926 | 0 |

Native expression and declaration check across 80 lowering attempts: median 0.497 ms, maximum 1.290 ms, and 77/80 below 1 ms. This timing excludes model generation and the later full solver check.

## Production benchmarks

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
| Qwen2.5-7B-Instruct/B0 | gold | 950/1000 | 0.1284 / 0.0084 / 0.0053 | 0.2537 | 0.167 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 719/755 | 0.1293 / 0.0083 / 0.0042 | 0.242 | 0.1559 |
| Qwen2.5-7B-Instruct/strong | gold | 806/1000 | 0.2258 / 0.0186 / 0.0087 | 0.4901 | 0.3496 |
| Qwen2.5-7B-Instruct/strong | unmatched | 617/755 | 0.2188 / 0.0227 / 0.0049 | 0.4911 | 0.3539 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 144/494 | 1427/2304 (61.94%) |
| TutorRL-7B post | all/transfer | 144/494 | 1405/2304 (60.98%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 964 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 806 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 153 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 876/10,602 committed MathTutorBench rows.

## Slurm

> 公开版省略逐项记录。

