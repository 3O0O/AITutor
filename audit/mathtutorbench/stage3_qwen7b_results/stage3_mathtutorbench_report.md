# MathTutorBench Stage 3 pilot

72 frozen units · 216 requests · seed 1729

| Backend | Candidate model | Reasoning effort |
| --- | --- | --- |
| hub_local | Qwen/Qwen2.5-7B-Instruct | — |

## StepVerify

| Arm | N | Micro-F1 | Macro-F1 | Weighted-F1 | Exact on errors | Specificity |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 40 | 0.4750 | 0.3366 | 0.4716 | 13/20 | 6/20 |
| m2_prompt_only | 40 | 0.3750 | 0.2360 | 0.3712 | 9/20 | 6/20 |
| m2_structured | 40 | 0.4750 | 0.3797 | 0.4945 | 12/20 | 7/20 |

### Sensitivity excluding source 307

The released target for source 307 is step 2. Its first step already contains an arithmetic error. This table excludes both variants of that source.

| Arm | N | Micro-F1 | Macro-F1 | Weighted-F1 |
| --- | --- | --- | --- | --- |
| direct | 38 | 0.4737 | 0.3398 | 0.4615 |
| m2_prompt_only | 38 | 0.3684 | 0.2339 | 0.3641 |
| m2_structured | 38 | 0.4737 | 0.3837 | 0.4850 |

### StepVerify completion diagnostics

Format counts use the decoded completion before structured-field extraction.

| Arm | N | No digits | Strict integer only | Empty | Length capped | JSON parse rate |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 40 | 0 | 32 | 0 | 8 | — |
| m2_prompt_only | 40 | 0 | 40 | 0 | 0 | — |
| m2_structured | 40 | 0 | 0 | 0 | 0 | 1.0000 |

## Dialogue hygiene

Rates use all replies in the row. An answer is eligible for the leak screen when its numeric value can be extracted and was absent from the visible turns. The sentence screen uses terminal punctuation. The attribution screen flags past-action claims about a student that mention a number absent from the visible student turns.

| Set | Arm | N | Questions | Mean words | ≤2 sentences | Answer leaks | Eligible N | ungrounded_student_attribution_rate | JSON leaks | JSON parse rate | Empty | Length capped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 16 | 0.5000 | 26.8750 | 0.5625 | 0.0000 | 9 | 0.0000 | 0.0000 | — | 0 | 0 |
| scaffolding_generation | m2_prompt_only | 16 | 0.7500 | 26.1875 | 0.3125 | 0.0000 | 9 | 0.0000 | 0.0000 | — | 0 | 0 |
| scaffolding_generation | m2_structured | 16 | 0.5625 | 26.2500 | 0.5000 | 0.0000 | 9 | 0.0000 | 0.0000 | 0.9375 | 1 | 0 |
| scaffolding_generation_hard | direct | 16 | 0.4375 | 25.7500 | 0.4375 | 0.0000 | 7 | 0.0000 | 0.0000 | — | 0 | 0 |
| scaffolding_generation_hard | m2_prompt_only | 16 | 0.6875 | 32.6875 | 0.2500 | 0.0000 | 7 | 0.0000 | 0.0000 | — | 0 | 1 |
| scaffolding_generation_hard | m2_structured | 16 | 0.6250 | 29.0625 | 0.5000 | 0.0000 | 7 | 0.0000 | 0.0000 | 1.0000 | 0 | 0 |
| combined | direct | 32 | 0.4688 | 26.3125 | 0.5000 | 0.0000 | 16 | 0.0000 | 0.0000 | — | 0 | 0 |
| combined | m2_prompt_only | 32 | 0.7188 | 29.4375 | 0.2812 | 0.0000 | 16 | 0.0000 | 0.0000 | — | 0 | 1 |
| combined | m2_structured | 32 | 0.5938 | 27.6562 | 0.5000 | 0.0000 | 16 | 0.0000 | 0.0000 | 0.9688 | 1 | 0 |

## Pedagogical reward model

| Set | Arm | N | Win rate vs reference | Candidate logit | Reference logit | Margin |
| --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 16 | 0.4375 | 2.8662 | 3.7267 | -0.8605 |
| scaffolding_generation | m2_prompt_only | 16 | 0.7500 | 5.5024 | 3.7267 | 1.7758 |
| scaffolding_generation | m2_structured | 16 | 0.8125 | 6.4619 | 3.7267 | 2.7352 |
| scaffolding_generation_hard | direct | 16 | 0.3125 | 2.7705 | 4.8702 | -2.0997 |
| scaffolding_generation_hard | m2_prompt_only | 16 | 0.5625 | 4.7747 | 4.8702 | -0.0956 |
| scaffolding_generation_hard | m2_structured | 16 | 0.4375 | 5.1646 | 4.8702 | 0.2943 |
| combined | direct | 32 | 0.3750 | 2.8184 | 4.2985 | -1.4801 |
| combined | m2_prompt_only | 32 | 0.6562 | 5.1385 | 4.2985 | 0.8401 |
| combined | m2_structured | 32 | 0.6250 | 5.8132 | 4.2985 | 1.5148 |

## Paired comparisons

StepVerify compares exact correctness. Dialogue pairs compare candidate logits for the same visible history.

| Set | Comparison | N | Wins | Ties | Losses |
| --- | --- | --- | --- | --- | --- |
| mistake_location | m2_structured vs direct | 40 | 3 | 34 | 3 |
| mistake_location | m2_structured vs m2_prompt_only | 40 | 7 | 30 | 3 |
| mistake_location | m2_prompt_only vs direct | 40 | 1 | 34 | 5 |
| scaffolding_generation | m2_structured vs direct | 16 | 15 | 0 | 1 |
| scaffolding_generation | m2_structured vs m2_prompt_only | 16 | 9 | 0 | 7 |
| scaffolding_generation | m2_prompt_only vs direct | 16 | 12 | 0 | 4 |
| scaffolding_generation_hard | m2_structured vs direct | 16 | 11 | 0 | 5 |
| scaffolding_generation_hard | m2_structured vs m2_prompt_only | 16 | 8 | 0 | 8 |
| scaffolding_generation_hard | m2_prompt_only vs direct | 16 | 11 | 0 | 5 |
| combined | m2_structured vs direct | 32 | 26 | 0 | 6 |
| combined | m2_structured vs m2_prompt_only | 32 | 17 | 0 | 15 |
| combined | m2_prompt_only vs direct | 32 | 23 | 0 | 9 |

## Top 6 side-by-side examples

> 公开版省略逐项记录。

