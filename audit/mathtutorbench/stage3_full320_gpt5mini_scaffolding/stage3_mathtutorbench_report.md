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

Reward scoring and paired candidate-logit comparisons are pending.

## excluding_pilot72 (200 units)

all == excluding_pilot72. The task counts, metrics and paired tests above apply to both subsets.

## Top 4 side-by-side examples

> 公开版省略逐项记录。

