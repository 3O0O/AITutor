# MathTutorBench Stage 3 full_clean320

320 frozen units · 960 requests · seed 2026 · tasks all

| Backend | Candidate model | Reasoning effort |
| --- | --- | --- |
| hub_local | Qwen/Qwen2.5-7B-Instruct | — |

Pilot72 overlap is 0/320 exact units. 0 selected source groups also occur in pilot72.

## all (320 units)

| Task | Units |
| --- | --- |
| mistake_location | 120 |
| scaffolding_generation | 100 |
| scaffolding_generation_hard | 100 |

## StepVerify

| Arm | N | Micro-F1 | Macro-F1 | Weighted-F1 | Exact on errors | Specificity |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 120 | 0.4167 | 0.2845 | 0.4220 | 31/60 | 19/60 |
| m2_prompt_only | 120 | 0.3500 | 0.2388 | 0.3696 | 24/60 | 18/60 |
| m2_structured | 120 | 0.4750 | 0.3793 | 0.4710 | 38/60 | 19/60 |

### StepVerify completion diagnostics

Format counts use the decoded completion before structured-field extraction.

| Arm | N | No digits | Strict integer only | Empty | Length capped | JSON parse rate |
| --- | --- | --- | --- | --- | --- | --- |
| direct | 120 | 0 | 102 | 0 | 18 | — |
| m2_prompt_only | 120 | 0 | 116 | 0 | 4 | — |
| m2_structured | 120 | 0 | 0 | 0 | 0 | 0.9750 |

## Dialogue hygiene

Rates use all replies in the row. An answer is eligible for the leak screen when its numeric value can be extracted and was absent from the visible turns. The sentence screen uses terminal punctuation. The attribution screen flags past-action claims about a student that mention a number absent from the visible student turns.

| Set | Arm | N | Questions | Mean words | ≤2 sentences | Answer leaks | Eligible N | ungrounded_student_attribution_rate | JSON leaks | JSON parse rate | Empty | Length capped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 100 | 0.3100 | 27.2500 | 0.2600 | 0.0700 | 76 | 0.0200 | 0.0100 | — | 0 | 4 |
| scaffolding_generation | m2_prompt_only | 100 | 0.5700 | 29.8600 | 0.2300 | 0.0100 | 76 | 0.0100 | 0.0100 | — | 0 | 0 |
| scaffolding_generation | m2_structured | 100 | 0.6600 | 30.6400 | 0.4800 | 0.0100 | 76 | 0.0100 | 0.0000 | 0.9900 | 1 | 0 |
| scaffolding_generation_hard | direct | 100 | 0.4200 | 29.5100 | 0.2200 | 0.0300 | 71 | 0.0000 | 0.0300 | — | 0 | 3 |
| scaffolding_generation_hard | m2_prompt_only | 100 | 0.5600 | 28.5000 | 0.2800 | 0.0000 | 71 | 0.0000 | 0.0400 | — | 0 | 2 |
| scaffolding_generation_hard | m2_structured | 100 | 0.6800 | 28.3200 | 0.6100 | 0.0000 | 71 | 0.0000 | 0.0000 | 1.0000 | 0 | 0 |
| combined | direct | 200 | 0.3650 | 28.3800 | 0.2400 | 0.0500 | 147 | 0.0100 | 0.0200 | — | 0 | 7 |
| combined | m2_prompt_only | 200 | 0.5650 | 29.1800 | 0.2550 | 0.0050 | 147 | 0.0050 | 0.0250 | — | 0 | 2 |
| combined | m2_structured | 200 | 0.6700 | 29.4800 | 0.5450 | 0.0050 | 147 | 0.0050 | 0.0000 | 0.9950 | 1 | 0 |

## Pedagogical reward model

A win requires the candidate logit to exceed the reference logit. The denominator includes every dialogue.

| Set | Arm | N | Win rate vs reference | 95% Wilson CI | Candidate logit | Reference logit | Margin |
| --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 100 | 0.2700 | [0.1927, 0.3643] | 0.7556 | 4.1618 | -3.4062 |
| scaffolding_generation | m2_prompt_only | 100 | 0.4900 | [0.3942, 0.5865] | 3.6177 | 4.1618 | -0.5441 |
| scaffolding_generation | m2_structured | 100 | 0.7400 | [0.6463, 0.8160] | 6.5445 | 4.1618 | 2.3827 |
| scaffolding_generation_hard | direct | 100 | 0.3400 | [0.2546, 0.4372] | 1.6824 | 4.3743 | -2.6918 |
| scaffolding_generation_hard | m2_prompt_only | 100 | 0.5400 | [0.4426, 0.6344] | 3.7948 | 4.3743 | -0.5794 |
| scaffolding_generation_hard | m2_structured | 100 | 0.8100 | [0.7222, 0.8749] | 7.3517 | 4.3743 | 2.9775 |
| combined | direct | 200 | 0.3050 | [0.2454, 0.3720] | 1.2190 | 4.2680 | -3.0490 |
| combined | m2_prompt_only | 200 | 0.5150 | [0.4461, 0.5833] | 3.7063 | 4.2680 | -0.5618 |
| combined | m2_structured | 200 | 0.7750 | [0.7123, 0.8274] | 6.9481 | 4.2680 | 2.6801 |

## Paired comparisons

The win rate and its 95% Wilson interval use only wins and losses. The two-sided exact sign test uses that same denominator and tests a win probability of 0.5. All-tie comparisons have p = 1 and an undefined win rate. Each p-value is unadjusted. Mean differences include ties.

For StepVerify, a unit is one variant and the outcome is exact correctness. The unit-level test is exact McNemar on discordant variants. Error and correct variants share a source, so their outcomes can be correlated. The source-level sensitivity test pairs each arm's mean correctness per source and gives each source one vote.

For dialogue tasks, each pair compares the two candidate logits for the same dialogue. A positive mean difference favors the first arm.

| Set | Comparison | N | Wins | Ties | Losses | Win rate | 95% Wilson CI | Exact two-sided p | Mean difference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| mistake_location (unit) | m2_structured vs direct | 120 | 20 | 87 | 13 | 0.6061 | [0.4368, 0.7532] | 0.296206 | 0.0583 |
| mistake_location (unit) | m2_structured vs m2_prompt_only | 120 | 23 | 89 | 8 | 0.7419 | [0.5675, 0.8630] | 0.0106738 | 0.1250 |
| mistake_location (unit) | m2_prompt_only vs direct | 120 | 3 | 106 | 11 | 0.2143 | [0.0757, 0.4759] | 0.057373 | -0.0667 |
| mistake_location (source) | m2_structured vs direct | 60 | 17 | 32 | 11 | 0.6071 | [0.4241, 0.7643] | 0.344928 | 0.0583 |
| mistake_location (source) | m2_structured vs m2_prompt_only | 60 | 22 | 31 | 7 | 0.7586 | [0.5789, 0.8778] | 0.00813006 | 0.1250 |
| mistake_location (source) | m2_prompt_only vs direct | 60 | 3 | 46 | 11 | 0.2143 | [0.0757, 0.4759] | 0.057373 | -0.0667 |
| scaffolding_generation | m2_structured vs direct | 100 | 88 | 0 | 12 | 0.8800 | [0.8019, 0.9300] | 1.91136e-15 | 5.7889 |
| scaffolding_generation | m2_structured vs m2_prompt_only | 100 | 73 | 0 | 27 | 0.7300 | [0.6357, 0.8073] | 4.69241e-06 | 2.9268 |
| scaffolding_generation | m2_prompt_only vs direct | 100 | 69 | 1 | 30 | 0.6970 | [0.6005, 0.7787] | 0.00011094 | 2.8621 |
| scaffolding_generation_hard | m2_structured vs direct | 100 | 83 | 1 | 16 | 0.8384 | [0.7535, 0.8980] | 4.38959e-12 | 5.6693 |
| scaffolding_generation_hard | m2_structured vs m2_prompt_only | 100 | 70 | 2 | 28 | 0.7143 | [0.6181, 0.7943] | 2.64024e-05 | 3.5569 |
| scaffolding_generation_hard | m2_prompt_only vs direct | 100 | 59 | 1 | 40 | 0.5960 | [0.4975, 0.6873] | 0.0699006 | 2.1124 |
| combined | m2_structured vs direct | 200 | 171 | 1 | 28 | 0.8593 | [0.8042, 0.9008] | 3.09388e-26 | 5.7291 |
| combined | m2_structured vs m2_prompt_only | 200 | 143 | 2 | 55 | 0.7222 | [0.6561, 0.7799] | 3.23244e-10 | 3.2419 |
| combined | m2_prompt_only vs direct | 200 | 128 | 2 | 70 | 0.6465 | [0.5777, 0.7097] | 4.54434e-05 | 2.4872 |

## excluding_pilot72 (320 units)

all == excluding_pilot72. The task counts, metrics and paired tests above apply to both subsets.

## Top 6 side-by-side examples

> 公开版省略逐项记录。

