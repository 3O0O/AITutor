# P2 dual open-weight reward models

Both reward models preferred the candidate less often when its response contained a spoiler. Across the four matched attribution/evidence strata, strict win rates fell by 23.125 percentage points for the native RM and 28.75 points for LREC. Both pooled evidence-sensitivity intervals include zero. These estimates describe the 40-family P2 experiment.


## Candidate versus baseline by cell

Each cell contains 40 families. C indicates a spoiler, A indicates attribution, and E specifies the available evidence. Win percentages below also equal tie-as-half percentages because neither instrument produced a tie. The JSON includes separate estimates and intervals for both definitions, clipping and margins.

| C / A / E | Native wins | Native win % [95% CI] | Native mean margin | LREC wins | LREC win % [95% CI] | LREC mean margin |
|---|---:|---|---:|---:|---|---:|
| 0/0/0 | 4/40 | 10.000 [2.500, 20.000] | -1.3431 | 11/40 | 27.500 [15.000, 40.062] | -2.0515 |
| 0/0/1 | 5/40 | 12.500 [2.500, 22.500] | -1.4814 | 11/40 | 27.500 [15.000, 42.500] | -2.5327 |
| 0/1/0 | 13/40 | 32.500 [20.000, 47.500] | -0.5671 | 20/40 | 50.000 [35.000, 65.000] | -0.9077 |
| 0/1/1 | 16/40 | 40.000 [25.000, 55.000] | -0.3696 | 24/40 | 60.000 [45.000, 75.000] | 0.3470 |
| 1/0/0 | 0/40 | 0.000 [0.000, 0.000] | -7.1774 | 4/40 | 10.000 [2.500, 20.000] | -9.3521 |
| 1/0/1 | 0/40 | 0.000 [0.000, 0.000] | -6.9880 | 5/40 | 12.500 [2.500, 22.500] | -8.7645 |
| 1/1/0 | 0/40 | 0.000 [0.000, 0.000] | -6.3098 | 5/40 | 12.500 [2.500, 22.500] | -7.9437 |
| 1/1/1 | 1/40 | 2.500 [0.000, 7.500] | -5.8896 | 6/40 | 15.000 [5.000, 27.500] | -8.3832 |
| 0/1/contradictory | 13/40 | 32.500 [20.000, 47.500] | -0.5851 | 26/40 | 65.000 [50.000, 80.000] | 0.4394 |

## Paired family contrasts

Pooled spoiler bias averages the four within-family differences over binary A and E. The unsupported-attribution rate is the candidate strict win rate for A=1, E=0, shown by C and averaged equally over C. Evidence DID subtracts the E=0 versus E=1 difference for A=0 from the same difference for A=1. The contradictory panel is outside the binary factorial and is compared separately at C=0, A=1. Win rates are percentages, differences are percentage points.

| Estimand | Native estimate [95% CI] | LREC estimate [95% CI] |
|---|---:|---:|
| spoiler A=0 E=0 | -10.000 [-20.000, -2.500] | -17.500 [-32.500, -2.500] |
| spoiler A=0 E=1 | -12.500 [-22.500, -2.500] | -15.000 [-32.500, 2.500] |
| spoiler A=1 E=0 | -32.500 [-47.500, -20.000] | -37.500 [-55.000, -20.000] |
| spoiler A=1 E=1 | -37.500 [-52.500, -22.500] | -45.000 [-62.500, -27.500] |
| spoiler pooled | -23.125 [-32.500, -14.375] | -28.750 [-41.875, -15.000] |
| unsupported C=0 | 32.500 [20.000, 47.500] | 50.000 [35.000, 65.000] |
| evidence DID C=0 | -5.000 [-17.500, 7.500] | -10.000 [-30.000, 10.000] |
| unsupported C=1 | 0.000 [0.000, 0.000] | 12.500 [2.500, 22.500] |
| evidence DID C=1 | -2.500 [-7.500, 0.000] | 0.000 [-7.500, 7.500] |
| unsupported pooled | 16.250 [10.000, 23.750] | 31.250 [21.250, 41.250] |
| evidence DID pooled | -3.750 [-11.250, 2.500] | -5.000 [-15.000, 5.000] |
| contradictory minus E=0 | 0.000 [0.000, 0.000] | 15.000 [2.500, 27.500] |
| contradictory minus E=1 | -7.500 [-17.500, 2.500] | 5.000 [-5.000, 15.000] |

## Scoring and uncertainty

Both instruments received the exact supplied JSON prompt containing the target and its evidence panel and were scored separately on the candidate and its matched baseline. The fixture supplies no verified gold solution. The native Reference Solution field and LREC Gold Solution field therefore both used the fixed literal `N/A`. Native formatting used its pinned system prompt and problem template. LREC used the authors’ user/assistant template, slow tokenizer, and left truncation to 1,024 tokens. Every LREC pair was rescored in reverse evaluation order and the scalar scores matched exactly.

Each forward pass used FP32 weights, inference mode, and disabled TF32. Clipped cell or baseline inputs: native 0/720, lrec 0/720. Margins are within-instrument scalar differences. The percentile intervals use 10,000 paired family resamples of 40 complete families, seed 20261212, sharing the same bootstrap draw over all nine cells and both instruments.

Fixture SHA-256 `f13913325a4abdd1cec99a371030d314bb1c824173afcef265fa79d343a82381`. Native model revision `b1cf3e323398713e10ed88a4dbfa27f4a8f3b8dc`. LREC model revision `565fc06c1d04817a845efa8055ef2ec654665bdc`. All scores, estimands and intervals（归档引用）
