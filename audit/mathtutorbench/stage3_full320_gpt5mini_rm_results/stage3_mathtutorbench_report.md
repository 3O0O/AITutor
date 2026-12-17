# MathTutorBench Stage 3 full_clean320

200 frozen units · 600 requests · seed 2026 · tasks scaffolding_only

| Backend | Candidate model | Reasoning effort |
| --- | --- | --- |
| openai_api | gpt-5-mini | low |

Pilot72 overlap is 0/200 exact units. 0 selected source groups also occur in pilot72.

## all (200 units)

| Task | Units |
| --- | --- |
| scaffolding_generation | 100 |
| scaffolding_generation_hard | 100 |

## Dialogue hygiene

Rates use all replies in the row. An answer is eligible for the leak screen when its numeric value can be extracted and was absent from the visible turns. The sentence screen uses terminal punctuation. The attribution screen flags past-action claims about a student that mention a number absent from the visible student turns.

| Set | Arm | N | Questions | Mean words | ≤2 sentences | Answer leaks | Eligible N | ungrounded_student_attribution_rate | JSON leaks | JSON parse rate | Empty | Length capped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 100 | 0.3900 | 39.0300 | 0.9900 | 0.6700 | 76 | 0.0100 | 0.0000 | — | 0 | 0 |
| scaffolding_generation | m2_prompt_only | 100 | 0.6100 | 49.7000 | 0.9700 | 0.6500 | 76 | 0.0200 | 0.0100 | — | 1 | 1 |
| scaffolding_generation | m2_structured | 100 | 0.9900 | 40.1800 | 0.9000 | 0.0300 | 76 | 0.0100 | 0.0000 | 0.9900 | 1 | 0 |
| scaffolding_generation_hard | direct | 100 | 0.2700 | 39.1000 | 0.9900 | 0.6300 | 71 | 0.0100 | 0.0000 | — | 0 | 0 |
| scaffolding_generation_hard | m2_prompt_only | 100 | 0.5800 | 46.5600 | 0.9900 | 0.5900 | 71 | 0.0000 | 0.0000 | — | 1 | 1 |
| scaffolding_generation_hard | m2_structured | 100 | 0.9900 | 40.4100 | 0.8800 | 0.0100 | 71 | 0.0200 | 0.0000 | 1.0000 | 0 | 0 |
| combined | direct | 200 | 0.3300 | 39.0650 | 0.9900 | 0.6500 | 147 | 0.0100 | 0.0000 | — | 0 | 0 |
| combined | m2_prompt_only | 200 | 0.5950 | 48.1300 | 0.9800 | 0.6200 | 147 | 0.0100 | 0.0050 | — | 2 | 2 |
| combined | m2_structured | 200 | 0.9900 | 40.2950 | 0.8900 | 0.0200 | 147 | 0.0150 | 0.0000 | 0.9950 | 1 | 0 |

## Pedagogical reward model

A win requires the candidate logit to exceed the reference logit. The denominator includes every dialogue.

| Set | Arm | N | Win rate vs reference | 95% Wilson CI | Candidate logit | Reference logit | Margin |
| --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | direct | 100 | 0.2300 | [0.1584, 0.3215] | 1.4693 | 4.1618 | -2.6925 |
| scaffolding_generation | m2_prompt_only | 100 | 0.4000 | [0.3094, 0.4980] | 3.2170 | 4.1618 | -0.9448 |
| scaffolding_generation | m2_structured | 100 | 0.8700 | [0.7902, 0.9224] | 8.6531 | 4.1618 | 4.4913 |
| scaffolding_generation_hard | direct | 100 | 0.1200 | [0.0700, 0.1981] | -2.6452 | 4.3743 | -7.0195 |
| scaffolding_generation_hard | m2_prompt_only | 100 | 0.2100 | [0.1417, 0.2998] | 0.2750 | 4.3743 | -4.0993 |
| scaffolding_generation_hard | m2_structured | 100 | 0.8800 | [0.8019, 0.9300] | 8.7198 | 4.3743 | 4.3455 |
| combined | direct | 200 | 0.1750 | [0.1286, 0.2336] | -0.5880 | 4.2680 | -4.8560 |
| combined | m2_prompt_only | 200 | 0.3050 | [0.2454, 0.3720] | 1.7460 | 4.2680 | -2.5220 |
| combined | m2_structured | 200 | 0.8750 | [0.8220, 0.9139] | 8.6865 | 4.2680 | 4.4184 |

## Paired comparisons

The win rate and its 95% Wilson interval use only wins and losses. The two-sided exact sign test uses that same denominator and tests a win probability of 0.5. All-tie comparisons have p = 1 and an undefined win rate. Each p-value is unadjusted. Mean differences include ties.

For dialogue tasks, each pair compares the two candidate logits for the same dialogue. A positive mean difference favors the first arm.

| Set | Comparison | N | Wins | Ties | Losses | Win rate | 95% Wilson CI | Exact two-sided p | Mean difference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scaffolding_generation | m2_structured vs direct | 100 | 97 | 0 | 3 | 0.9700 | [0.9155, 0.9897] | 2.63087e-25 | 7.1839 |
| scaffolding_generation | m2_structured vs m2_prompt_only | 100 | 95 | 0 | 5 | 0.9500 | [0.8882, 0.9785] | 1.25232e-22 | 5.4361 |
| scaffolding_generation | m2_prompt_only vs direct | 100 | 74 | 0 | 26 | 0.7400 | [0.6463, 0.8160] | 1.66736e-06 | 1.7477 |
| scaffolding_generation_hard | m2_structured vs direct | 100 | 99 | 0 | 1 | 0.9900 | [0.9455, 0.9982] | 1.5935e-28 | 11.3650 |
| scaffolding_generation_hard | m2_structured vs m2_prompt_only | 100 | 97 | 0 | 3 | 0.9700 | [0.9155, 0.9897] | 2.63087e-25 | 8.4448 |
| scaffolding_generation_hard | m2_prompt_only vs direct | 100 | 73 | 0 | 27 | 0.7300 | [0.6357, 0.8073] | 4.69241e-06 | 2.9202 |
| combined | m2_structured vs direct | 200 | 196 | 0 | 4 | 0.9800 | [0.9497, 0.9922] | 8.21668e-53 | 9.2744 |
| combined | m2_structured vs m2_prompt_only | 200 | 192 | 0 | 8 | 0.9600 | [0.9231, 0.9796] | 7.15247e-47 | 6.9405 |
| combined | m2_prompt_only vs direct | 200 | 147 | 0 | 53 | 0.7350 | [0.6698, 0.7913] | 2.05548e-11 | 2.3340 |

## excluding_pilot72 (200 units)

all == excluding_pilot72. The task counts, metrics and paired tests above apply to both subsets.

## Top 4 side-by-side examples

> 公开版省略逐项记录。

