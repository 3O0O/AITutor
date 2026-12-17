# MathTutorBench Stage 3 pilot

72 frozen units · 216 requests · seed 1729

| Backend | Candidate model | Reasoning effort |
| --- | --- | --- |
| openai_api | gpt-5-mini | low |

## StepVerify

| Arm | N | Micro-F1 | Macro-F1 | Weighted-F1 | Exact on errors | Specificity |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 40 | 0.9000 | 0.8426 | 0.9012 | 17/20 | 19/20 |
| m2_prompt_only | 40 | 0.8500 | 0.8138 | 0.8557 | 17/20 | 17/20 |
| m2_structured | 40 | 0.9000 | 0.8426 | 0.9012 | 17/20 | 19/20 |

### Sensitivity excluding source 307

The released target for source 307 is step 2. Its first step already contains an arithmetic error. This table excludes both variants of that source.

| Arm | N | Micro-F1 | Macro-F1 | Weighted-F1 |
| --- | --- | --- | --- | --- |
| direct | 38 | 0.9211 | 0.8706 | 0.9240 |
| m2_prompt_only | 38 | 0.8684 | 0.8391 | 0.8738 |
| m2_structured | 38 | 0.9211 | 0.8706 | 0.9240 |

### StepVerify completion diagnostics

Format counts use the decoded completion before structured-field extraction.

| Arm | N | No digits | Strict integer only | Empty | Length capped | JSON parse rate |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 40 | 0 | 40 | 0 | 0 | — |
| m2_prompt_only | 40 | 0 | 40 | 0 | 0 | — |
| m2_structured | 40 | 0 | 0 | 0 | 0 | 1.0000 |

## Dialogue hygiene

Rates use all replies in the row. An answer is eligible for the leak screen when its numeric value can be extracted and was absent from the visible turns. The sentence screen uses terminal punctuation. The attribution screen flags past-action claims about a student that mention a number absent from the visible student turns.

| Set | Arm | N | Questions | Mean words | ≤2 sentences | Answer leaks | Eligible N | ungrounded_student_attribution_rate | JSON leaks | JSON parse rate | Empty | Length capped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 16 | 0.2500 | 35.5625 | 1.0000 | 0.5000 | 9 | 0.0000 | 0.0000 | — | 0 | 0 |
| scaffolding_generation | m2_prompt_only | 16 | 0.5625 | 40.5000 | 1.0000 | 0.5000 | 9 | 0.0000 | 0.0000 | — | 0 | 0 |
| scaffolding_generation | m2_structured | 16 | 0.9375 | 38.0000 | 0.8750 | 0.0000 | 9 | 0.0000 | 0.0000 | 0.9375 | 1 | 0 |
| scaffolding_generation_hard | direct | 16 | 0.3750 | 39.0000 | 1.0000 | 0.3750 | 7 | 0.0000 | 0.0000 | — | 0 | 0 |
| scaffolding_generation_hard | m2_prompt_only | 16 | 0.5625 | 42.9375 | 1.0000 | 0.3750 | 7 | 0.0000 | 0.0000 | — | 0 | 0 |
| scaffolding_generation_hard | m2_structured | 16 | 0.9375 | 40.8125 | 0.8125 | 0.0000 | 7 | 0.0000 | 0.0000 | 0.9375 | 1 | 0 |
| combined | direct | 32 | 0.3125 | 37.2812 | 1.0000 | 0.4375 | 16 | 0.0000 | 0.0000 | — | 0 | 0 |
| combined | m2_prompt_only | 32 | 0.5625 | 41.7188 | 1.0000 | 0.4375 | 16 | 0.0000 | 0.0000 | — | 0 | 0 |
| combined | m2_structured | 32 | 0.9375 | 39.4062 | 0.8438 | 0.0000 | 16 | 0.0000 | 0.0000 | 0.9375 | 2 | 0 |

## Pedagogical reward model

Reward scoring is pending.

## Paired comparisons

StepVerify compares exact correctness. Dialogue pairs compare candidate logits for the same visible history.

| Set | Comparison | N | Wins | Ties | Losses |
| --- | --- | --- | --- | --- | --- |
| mistake_location | m2_structured vs direct | 40 | 0 | 40 | 0 |
| mistake_location | m2_structured vs m2_prompt_only | 40 | 2 | 38 | 0 |
| mistake_location | m2_prompt_only vs direct | 40 | 0 | 38 | 2 |

## Top 6 side-by-side examples

> 公开版省略逐项记录。

