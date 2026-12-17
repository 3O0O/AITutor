# Wave 9 H100 verification

Snapshot 2026-12-12T16:11:52+08:00. Paid API cost **0 CA**. Job **113053**. Numbered receipts **25/25**. Candidate SHA-256 `14ff123069062ca358f4fc96bc8db517af8a5839241d74be8bf04bae44a09395`. Local suite: 453 passed, 111 subtests passed in 26.19s.

Wire 1 uses Qwen2.5-Math-7B-Instruct for its specification. Wire 2 uses Qwen2.5-7B-Instruct independently. Both lowerers use Qwen2.5-7B-Instruct with the public problem and their own specification. Each side can lower at most twice. Each generation has a 384-token maximum and a 12-second generation budget. The five regressions ran first and retained their canonical indices 20–24. Pinned cohort `7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a`. Diagram-free supplement `ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e`.

Combined receipt SHA-256 `c567dc7085317f1da5f694ee47d770a7d9947eac73490c04ba804cfcd3e6499a`. Solver sidecar SHA-256 `a36751f85299a3b2d8b408294f7ea0ab8056636662913f092bed6187ef66f390`.

## Release decisions

| Track | Production | Human review |
| --- | --- | --- |
| mtb | Held | Held. No pinned edit and 0/5 clean verified regression edits. The gift-bag target aligned at 60 but the editor found no shared unfinished step. |
| lt | Held | Held. No historical edit on 4 pinned or 8 diagram-free supplemental items. No item had a verified target and anchor pair together. |
| eduardo | Held | Held. None of the four turns achieved blind target alignment or emitted a verified edit. |

VCEG submissions since the request: []

All 25 outputs preserved the original baseline bytes. There is no newly emitted text to quote. The five before/after comparisons below include the preserved errors and spoilers.

Wire 1 independently returned the correct 32 lb dumbbell weight and 20 cups for the last flock meal. Wire 2 failed each. On the vacuum problem Wire 1 returned five remaining, while the requested starting inventory is 18. On the aquarium problem Wire 2 returned 14 total fish, while the public target is seven per aquarium.

Across the five regressions all 14 lowering outputs were parseable six-field JSON. Native validation still rejected exact objectives with non-null expressions and undeclared variables. A native single-side answer certifies the submitted model, and can still refer to the wrong public quantity.

Across all cohorts 90/93 lowerings parsed as JSON and 83/93 passed the adapter’s flat-IR checks. Native solvers admitted 12/74 distinct sides. Only the pinned MTB gift-bag problem passed the item-level alignment requirement. Its two answers of 60 agree with the public problem; the editor found no shared unfinished nonterminal step with unambiguous public quantities. No candidate reached final work-left or whole-text evaluation.

On the LongTutor apricot-tree item both target models yielded 30, but the primary anchor used an undeclared variable. The independent anchor yielding 30 for a different problem cannot establish transfer. The dice and weekday baseline fallbacks still disclose their targets. These are recorded as unchanged outputs.

Native diagnostic receipt（归档引用） · Solver answers（归档引用） · 25 item assessments and output hashes（归档引用） · Published review（归档引用）

## Cohort results

JSON percentages count stage-2 model calls, including retries. Compiler admissions count distinct native sides. Work and audit denominators include only items evaluated by that verifier. The frozen native trace also labels a refused third lowering or an unavailable specification as “invalid model JSON object”. Only logged lowering calls enter the JSON parse denominator.

| Cohort | Done | JSON parsed | Six-field IR | Compiler sides admitted | Aligned | Work | Audit | Edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 11/11 (100.0%) | 9/11 (81.8%) | 3/8 (37.5%) | 1/4 | 0/0 | 0/0 | 0 |
| pinned lt | 4/4 | 10/10 (100.0%) | 8/10 (80.0%) | 0/16 (0.0%) | 0/4 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 9/12 (75.0%) | 7/12 (58.3%) | 0/8 (0.0%) | 0/4 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 46/46 (100.0%) | 45/46 (97.8%) | 5/32 (15.6%) | 0/8 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 14/14 (100.0%) | 14/14 (100.0%) | 4/10 (40.0%) | 0/5 | 0/0 | 0/0 | 0 |

| Index | Track | Key | JSON parsed | Compiler sides | Aligned | Work | Audit | Edit | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | 4/4 (100.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — unknown domain for a: use int, pos_int, nonneg_int, real or bool / invalid model JSON object · target independent — unknown domain for a: use int, pos_int, nonneg_int, real or bool / invalid model JSON object |
| 9 | eduardo | 1/turn/3 | 2/2 (100.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — constraints[0] Unsupported: undeclared symbol: m; expression 'a^2 + b^2 <= m' / invalid model JSON object · target independent — invalid model JSON object |
| 10 | eduardo | 2/turn/5 | 0/2 (0.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — invalid model JSON object · target independent — invalid model JSON object · Invalid \escape: line 1 column 51 (char 50) |
| 11 | eduardo | 3/turn/7 | 3/4 (75.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — solver INFEASIBLE: no feasible assignment / invalid model JSON object · target independent — invalid model JSON object · Invalid \escape: line 1 column 31 (char 30) · modulo requires publicly justified integer domains; never narrow a real domain · invalid syntax (<unknown>, line 1) |

## Five MTB regressions

> 公开版省略逐项记录。

## Bounded generation

| Wire | Stage | Local model | Calls | Max output tokens | Max seconds | Calls >12 seconds |
| --- | --- | --- | --- | --- | --- | --- |
| primary | spec | Qwen2.5-Math-7B-Instruct | 32 | 384 | 6.029 | 0 |
| primary | lower | Qwen2.5-7B-Instruct | 58 | 250 | 3.796 | 0 |
| independent | spec | Qwen2.5-7B-Instruct | 32 | 143 | 2.219 | 0 |
| independent | lower | Qwen2.5-7B-Instruct | 35 | 235 | 3.660 | 0 |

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
| Qwen2.5-7B-Instruct/B0 | gold | 870/1000 | 0.1310 / 0.0092 / 0.0046 | 0.2529 | 0.1654 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 663/755 | 0.1297 / 0.0090 / 0.0030 | 0.2368 | 0.1538 |
| Qwen2.5-7B-Instruct/strong | gold | 806/1000 | 0.2258 / 0.0186 / 0.0087 | 0.4901 | 0.3496 |
| Qwen2.5-7B-Instruct/strong | unmatched | 617/755 | 0.2188 / 0.0227 / 0.0049 | 0.4911 | 0.3539 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 99/494 | 1011/1584 (63.83%) |
| TutorRL-7B post | all/transfer | 99/494 | 970/1584 (61.24%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 902 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 806 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 99 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 396/10,602 committed MathTutorBench rows.

## Slurm

> 公开版省略逐项记录。

