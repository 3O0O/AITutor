# Wave 10 H100 verification

Snapshot 2026-12-12T17:07:40+08:00. Paid API cost **0 CA**. Job **113070**. Numbered receipts **25/25**. Candidate SHA-256 `fc194e949465a2d1c022b84f42913f0c0dc3b5626ab8d2a768ac2b004a672bc6`. Local suite: 472 passed, 111 subtests passed in 27.41s.

Wire 1 uses Qwen2.5-Math-7B-Instruct for its specification. Wire 2 uses Qwen2.5-7B-Instruct independently. Both lowerers use Qwen2.5-7B-Instruct. Initial lowering receives the public problem and that wire’s specification. A repair receives only that specification and its validator feedback. Each side can lower at most twice. Each generation has a 384-token maximum and a 12-second generation budget. The five regressions ran first and retained their canonical indices 20–24. Pinned cohort `7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a`. Diagram-free supplement `ca87ac378123caadaa494a742ece757ac3e3ec667106a664124eb6332402964e`.

Combined receipt SHA-256 `1d70ffb6b2d9f29d9ee6bb10e9c6f5a4725c0e4ea3f2b0474dd51b579ed2cfd2`. Solver sidecar SHA-256 `60d6da1dc2eaff0e685f14dc2013776fbed87377b1c036f8303bbc3bd970b04b`.

## Release decisions

| Track | Production | Human review |
| --- | --- | --- |
| mtb | Held | Held. One of four pinned targets aligned (gift bags, 60). No unfinished shared step was admitted for editing. None of the five regressions passed alignment; clean regression edits 0/5, required 3/5. |
| lt | Held | Held. The maximum-dividend target (9495) and the decimal-shift anchor (on 7254) aligned on different items. No target and anchor aligned together on any of the 12 LongTutor items. |
| eduardo | Held | Held. Neither wire produced an admitted solution on any of four turns (0/8 sides). No turn reached the editor. |

VCEG submissions since the request: []

All 25 outputs matched their baseline byte for byte. No track qualified for an approval, and no Wave 10 VCEG production job was dispatched. Each of the five regression comparisons below quotes the complete unchanged response twice. Praise, unit errors and disclosures in those responses were present in the baseline.

On the chicken-feed regression both wires solved their own models at 20 cups, but the native coordinate sorts were integer and real. On the vacuum and loan regressions one wire solved a truth-valued expression. Boolean true and false are shown literally below; neither is a numeric answer to the public question.

Only the gift-bag item (170) passed full item-level alignment. The student had already supplied the 90 attendees and the 30 existing bags. The editor recorded no shared unfinished nonterminal step. All 25 items ended before final work-left and whole-text evaluation.

LongTutor had 17/48 individual sides admitted. Only 9495 had a dual-aligned target (464); its parity anchor failed. Only 7254 had a dual-aligned anchor; its decimal-comparison target failed. Three pinned cases required absent diagrams or options in the target or anchor. Item rows and the manual audit identify the individual failures.

Across EduardoRL, 8/16 lowerings parsed and one passed the native expression check. The minimum-optimization item lacked an attained strict bound. The remaining three traces recorded escape, domain, or expression errors. The unchanged dice, single-variable optimization, and exponent-equation replies disclose their answers.

Native diagnostic receipt（归档引用） · Solver answers（归档引用） · 25 item assessments and output hashes（归档引用）

## Cohort results

JSON percentages count stage-2 model calls, including retries. Compiler admissions count distinct native sides. Work and audit denominators include only items evaluated by that verifier. The frozen native trace also labels a refused third lowering or an unavailable specification as “invalid model JSON object”. Only logged lowering calls enter the JSON parse denominator.

| Cohort | Done | JSON parsed | Six-field IR | Native expression check | Compiler sides admitted | Aligned | Work | Audit | Edits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pinned mtb | 4/4 | 12/12 (100.0%) | 9/12 (75.0%) | 8/12 (66.7%) | 5/8 (62.5%) | 1/4 | 0/0 | 0/0 | 0 |
| pinned lt | 4/4 | 8/8 (100.0%) | 8/8 (100.0%) | 8/8 (100.0%) | 2/16 (12.5%) | 0/4 | 0/0 | 0/0 | 0 |
| pinned eduardo | 4/4 | 8/16 (50.0%) | 1/16 (6.2%) | 1/16 (6.2%) | 0/8 (0.0%) | 0/4 | 0/0 | 0/0 | 0 |
| LT supplemental | 8/8 | 41/43 (95.3%) | 35/43 (81.4%) | 31/43 (72.1%) | 15/32 (46.9%) | 0/8 | 0/0 | 0/0 | 0 |
| MTB regressions | 5/5 | 14/14 (100.0%) | 12/14 (85.7%) | 10/14 (71.4%) | 6/10 (60.0%) | 0/5 | 0/0 | 0/0 | 0 |

| Index | Track | Key | JSON parsed | Compiler sides | Aligned | Work | Audit | Edit | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | eduardo | 0/turn/1 | 3/4 (75.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — solver UNKNOWN: candidate optimum lacks a strict bound or attainment / invalid model JSON object · target independent — invalid model JSON object · Invalid \escape: line 1 column 53 (char 52) · positive real domain for a requires explicit a > 0 |
| 9 | eduardo | 1/turn/3 | 1/4 (25.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — invalid model JSON object · target independent — invalid model JSON object · positive integer alias for a requires an explicit positivity inequality · Invalid \escape: line 1 column 43 (char 42) · Invalid \escape: line 1 column 139 (char 138) · Invalid \escape: line 1 column 63 (char 62) |
| 10 | eduardo | 2/turn/5 | 1/4 (25.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — invalid model JSON object · target independent — invalid model JSON object · Invalid \escape: line 1 column 51 (char 50) · positive integer alias for x requires an explicit positivity inequality · Invalid \escape: line 1 column 53 (char 52) |
| 11 | eduardo | 3/turn/7 | 3/4 (75.0%) | 0/2 (0.0%) | False | — | — | False | blind target alignment unavailable · target primary — invalid model JSON object · target independent — invalid model JSON object · modulo requires publicly justified integer domains; never narrow a real domain · Invalid \escape: line 1 column 31 (char 30) · invalid syntax (<unknown>, line 1) |

## Change on the same 25 items

| Build | Parsed lowering calls | Repair calls | Admitted compiler sides | Aligned items | Emitted edits |
| --- | --- | --- | --- | --- | --- |
| Wave 9 · 113053 | 90/93 (96.8%) | 41 | 12/74 (16.2%) | 1/25 (4.0%) | 0 |
| Wave 10 | 83/93 (89.2%) | 36 | 28/74 (37.8%) | 1/25 (4.0%) | 0 |

## Five MTB regressions

> 公开版省略逐项记录。

## Audit of unchanged outputs

> 公开版省略逐项记录。

## Bounded generation

| Wire | Stage | Local model | Calls | Max output tokens | Max seconds | Calls >12 seconds |
| --- | --- | --- | --- | --- | --- | --- |
| primary | spec | Qwen2.5-Math-7B-Instruct | 32 | 384 | 5.857 | 0 |
| primary | lower | Qwen2.5-7B-Instruct | 52 | 265 | 4.030 | 0 |
| independent | spec | Qwen2.5-7B-Instruct | 32 | 139 | 2.118 | 0 |
| independent | lower | Qwen2.5-7B-Instruct | 41 | 216 | 3.263 | 0 |

Native expression and declaration check across 65 lowering attempts: median 0.501 ms, maximum 1.428 ms, and 62/65 below 1 ms. This timing excludes model generation and the later full solver check.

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
| Qwen2.5-7B-Instruct/B0 | gold | 928/1000 | 0.1282 / 0.0086 / 0.0043 | 0.2565 | 0.1688 |
| Qwen2.5-7B-Instruct/B0 | unmatched | 704/755 | 0.1278 / 0.0085 / 0.0028 | 0.2443 | 0.1571 |
| Qwen2.5-7B-Instruct/strong | gold | 806/1000 | 0.2258 / 0.0186 / 0.0087 | 0.4901 | 0.3496 |
| Qwen2.5-7B-Instruct/strong | unmatched | 617/755 | 0.2188 / 0.0227 / 0.0049 | 0.4911 | 0.3539 |

| EduardoRL | View | Scored pairs / 494 | Correct / draws |
| --- | --- | --- | --- |
| cold | all/same | 494/494 | 4583/7904 (57.98%) |
| cold | all/transfer | 494/494 | 4567/7904 (57.78%) |
| TutorRL-7B post | all/same | 120/494 | 1242/1920 (64.69%) |
| TutorRL-7B post | all/transfer | 120/494 | 1161/1920 (60.47%) |

| Live checkpoint | Committed rows or pairs |
| --- | --- |
| outputs/lt/Omni-Edu-4B/B0/generations.sqlite | 210 |
| outputs/lt/Omni-Edu-9B/B0/generations.sqlite | 30 |
| outputs/lt/Qwen2.5-7B-Instruct/B0/generations.sqlite | 928 |
| outputs/lt/Qwen2.5-7B-Instruct/strong/generations.sqlite | 806 |
| outputs/eduardo/Qwen2.5-7B-Instruct/cold/attempts.sqlite | 494 |
| outputs/eduardo/Qwen2.5-7B-Instruct/f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1/attempts.sqlite | 120 |
| outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/trajectories.sqlite | 494 |

Omni-Edu-4B direct has 672/10,602 committed MathTutorBench rows.

## Slurm

> 公开版省略逐项记录。

