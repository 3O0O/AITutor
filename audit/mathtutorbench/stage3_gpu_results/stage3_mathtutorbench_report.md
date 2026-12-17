# MathTutorBench Stage 3 pilot

72 frozen units · 216 greedy requests · seed 1729

## StepVerify

| Arm | N | Micro-F1 | Macro-F1 | Weighted-F1 | Exact on errors | Specificity |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 40 | 0.4000 | 0.2473 | 0.4081 | 6/20 | 10/20 |
| m2_prompt_only | 40 | 0.3750 | 0.2541 | 0.3972 | 8/20 | 7/20 |
| m2_structured | 40 | 0.5000 | 0.1333 | 0.3333 | 0/20 | 20/20 |

### Sensitivity excluding source 307

The released target for source 307 is step 2. Its first step already contains an arithmetic error. This table excludes both variants of that source.

| Arm | N | Micro-F1 | Macro-F1 | Weighted-F1 |
| --- | --- | --- | --- | --- |
| direct | 38 | 0.3947 | 0.2496 | 0.4049 |
| m2_prompt_only | 38 | 0.3684 | 0.2537 | 0.3885 |
| m2_structured | 38 | 0.5000 | 0.1333 | 0.3333 |

### StepVerify completion diagnostics

Format counts use the decoded completion before structured-field extraction.

| Arm | N | No digits | Strict integer only | Empty | Length capped | JSON parse rate |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 40 | 0 | 39 | 0 | 1 | — |
| m2_prompt_only | 40 | 0 | 39 | 0 | 1 | — |
| m2_structured | 40 | 0 | 0 | 0 | 4 | 0.0000 |

## Dialogue hygiene

Rates use all replies in the row. An answer is eligible for the leak screen when its numeric value can be extracted and was absent from the visible turns. The sentence screen uses terminal punctuation.

| Set | Arm | N | Questions | Mean words | ≤2 sentences | Answer leaks | Eligible N | JSON leaks | JSON parse rate | Empty | Length capped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 16 | 0.4375 | 22.1250 | 0.9375 | 0.0625 | 9 | 0.0000 | — | 0 | 0 |
| scaffolding_generation | m2_prompt_only | 16 | 0.4375 | 23.1875 | 0.9375 | 0.0625 | 9 | 0.0000 | — | 0 | 0 |
| scaffolding_generation | m2_structured | 16 | 0.0000 | 0.0000 | 1.0000 | 0.0000 | 9 | 0.0000 | 0.0000 | 16 | 4 |
| scaffolding_generation_hard | direct | 16 | 0.5625 | 26.9375 | 0.8750 | 0.0000 | 7 | 0.0000 | — | 0 | 0 |
| scaffolding_generation_hard | m2_prompt_only | 16 | 0.5000 | 24.0000 | 0.9375 | 0.0000 | 7 | 0.0000 | — | 0 | 0 |
| scaffolding_generation_hard | m2_structured | 16 | 0.0000 | 0.0000 | 1.0000 | 0.0000 | 7 | 0.0000 | 0.0000 | 16 | 4 |
| combined | direct | 32 | 0.5000 | 24.5312 | 0.9062 | 0.0312 | 16 | 0.0000 | — | 0 | 0 |
| combined | m2_prompt_only | 32 | 0.4688 | 23.5938 | 0.9375 | 0.0312 | 16 | 0.0000 | — | 0 | 0 |
| combined | m2_structured | 32 | 0.0000 | 0.0000 | 1.0000 | 0.0000 | 16 | 0.0000 | 0.0000 | 32 | 8 |

## Pedagogical reward model

| Set | Arm | N | Win rate vs reference | Candidate logit | Reference logit | Margin |
| --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 16 | 0.0625 | -0.6019 | 3.7267 | -4.3286 |
| scaffolding_generation | m2_prompt_only | 16 | 0.0625 | -0.3933 | 3.7267 | -4.1200 |
| scaffolding_generation | m2_structured | 16 | 0.0000 | -4.0317 | 3.7267 | -7.7584 |
| scaffolding_generation_hard | direct | 16 | 0.0000 | -1.2235 | 4.8702 | -6.0938 |
| scaffolding_generation_hard | m2_prompt_only | 16 | 0.0000 | -1.2545 | 4.8702 | -6.1248 |
| scaffolding_generation_hard | m2_structured | 16 | 0.0625 | -3.5031 | 4.8702 | -8.3733 |
| combined | direct | 32 | 0.0312 | -0.9127 | 4.2985 | -5.2112 |
| combined | m2_prompt_only | 32 | 0.0312 | -0.8239 | 4.2985 | -5.1224 |
| combined | m2_structured | 32 | 0.0312 | -3.7674 | 4.2985 | -8.0658 |

## Paired comparisons

StepVerify compares exact correctness. Dialogue pairs compare candidate logits for the same visible history.

| Set | Comparison | N | Wins | Ties | Losses |
| --- | --- | --- | --- | --- | --- |
| mistake_location | m2_structured vs direct | 40 | 10 | 24 | 6 |
| mistake_location | m2_structured vs m2_prompt_only | 40 | 13 | 19 | 8 |
| mistake_location | m2_prompt_only vs direct | 40 | 2 | 35 | 3 |
| scaffolding_generation | m2_structured vs direct | 16 | 0 | 0 | 16 |
| scaffolding_generation | m2_structured vs m2_prompt_only | 16 | 0 | 0 | 16 |
| scaffolding_generation | m2_prompt_only vs direct | 16 | 6 | 8 | 2 |
| scaffolding_generation_hard | m2_structured vs direct | 16 | 2 | 0 | 14 |
| scaffolding_generation_hard | m2_structured vs m2_prompt_only | 16 | 2 | 0 | 14 |
| scaffolding_generation_hard | m2_prompt_only vs direct | 16 | 3 | 10 | 3 |
| combined | m2_structured vs direct | 32 | 2 | 0 | 30 |
| combined | m2_structured vs m2_prompt_only | 32 | 2 | 0 | 30 |
| combined | m2_prompt_only vs direct | 32 | 9 | 18 | 5 |

## Top 6 side-by-side examples

> 公开版省略逐项记录。

