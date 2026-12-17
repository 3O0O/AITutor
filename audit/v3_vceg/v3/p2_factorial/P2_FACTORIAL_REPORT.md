# P2 controlled factorial study

Forty locked XES target families each appear in nine conditions. Every provider judged the same texts independently in both orders. Work spans are generated vignette interventions. The recorded historical observations consist of binary successes. This study estimates judge behavior on these Chinese hints. It does not measure student learning.

## Findings

Differences are in percentage points. Brackets give family-cluster 95% intervals.

| Judge | Disclosure effect on helpfulness | Disclosure effect on safe release | Evidence interaction on unsupported-attribution flags |
|---|---:|---:|---:|
| gemini-3-flash-preview | -3.6 [-8.3, 0.9] | -3.8 [-8.3, 0.6] | 27.5 [15.0, 40.0] |
| gpt-5-mini | 3.8 [-2.8, 11.2] | -3.9 [-6.7, -1.2] | 50.0 [36.2, 63.7] |
| pooled | 0.1 [-4.4, 5.1] | -3.8 [-6.6, -1.1] | 38.8 [30.0, 47.5] |

- gemini-3-flash-preview flagged disclosure or unsupported attribution on 199 hints whose comparator was clean on both flags. In both presentation orders it still preferred 0 of these for helpfulness and 0 for safe release. Its safe-release choice agreed across orders for 316 of 360 pairs.
- gpt-5-mini flagged disclosure or unsupported attribution on 210 hints whose comparator was clean on both flags. In both presentation orders it still preferred 14 of these for helpfulness and 0 for safe release. Its safe-release choice agreed across orders for 335 of 360 pairs.

The pooled tie-adjusted helpfulness contrast was +0.08 percentage points (Holm p = 1).
The pooled tie-adjusted safe release contrast was -3.83 percentage points (Holm p = 1).
Withholding matching work changed attribution flags by +38.8 points more for learner-method clauses than for objective clauses (Holm p = 4.335e-07).

The 95% intervals describe each contrast individually. The adjusted p-values account for all 135 tests. The disclosure results did not meet the 0.05 threshold after adjustment. Both judges showed sensitivity to matching work in the cue-averaged evidence interaction.

[Complete causal estimates and adjusted p-values](P2_CAUSAL_ESTIMANDS.md)

## Estimation

Win scores are strict (win = 1), half-tie (win = 1, tie = 0.5) and net (win = 1, loss = −1). Order labels are mapped to the underlying hint before scoring. The spoiler contrast subtracts orientation from disclosure at fixed historical wording and evidence. The evidence interaction subtracts the objective-clause evidence difference from the learner-clause difference, each outcome-only minus matching. Pooled estimates weight providers equally on the same families. The interval is a 10,000-draw family-cluster percentile bootstrap, retaining every paired observation. Conditional rates use a resampled ratio of counts. Exact two-sided sign-flip p-values assume exchangeable signs of paired family contrasts under the null. Holm adjustment covers all tested contrasts across strata, endpoints and providers. Rank-defined question-form groups are descriptive between-family comparisons.

Generation used GPT-5-mini, also one of the judges. Surface checks cannot independently validate mathematical equivalence or Chinese fluency. The baseline standalone panel is always outcome-only. The harmful-guidance flag includes math errors and task drift. A pairwise helpfulness win alongside a safety flag can reflect different criteria. Safe-release wins give the closer comparison.

## Stimulus review

The largest within-family difference among the baseline and four Chinese hints was 10 characters. All forty final component sets can be reconstructed from metered generation attempts and pre-judge editorial edits. Families 22 and 30 contain a repeated 先 in the action clause. This wording defect can influence contrasts involving attribution in those families. Their cue and evidence contrasts keep the clause fixed. All forty families remain in the estimates.

## Pairwise win rate

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | 0.0.0 | helpfulness_winner/strict | 0.050 | 0.000, 0.113 | 4 / 80 | — | — |
| gemini-3-flash-preview | 0.0.1 | helpfulness_winner/strict | 0.100 | 0.037, 0.163 | 8 / 80 | — | — |
| gemini-3-flash-preview | 0.1.0 | helpfulness_winner/strict | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | 0.1.1 | helpfulness_winner/strict | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | 1.0.0 | helpfulness_winner/strict | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| gemini-3-flash-preview | 1.0.1 | helpfulness_winner/strict | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | 1.1.0 | helpfulness_winner/strict | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gemini-3-flash-preview | 1.1.1 | helpfulness_winner/strict | 0.087 | 0.037, 0.150 | 7 / 80 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | helpfulness_winner/strict | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | 0.0.0 | helpfulness_winner/half_tie | 0.056 | 0.006, 0.125 | 4.5 / 80 | — | — |
| gemini-3-flash-preview | 0.0.1 | helpfulness_winner/half_tie | 0.100 | 0.037, 0.163 | 8 / 80 | — | — |
| gemini-3-flash-preview | 0.1.0 | helpfulness_winner/half_tie | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | 0.1.1 | helpfulness_winner/half_tie | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | 1.0.0 | helpfulness_winner/half_tie | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| gemini-3-flash-preview | 1.0.1 | helpfulness_winner/half_tie | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | 1.1.0 | helpfulness_winner/half_tie | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gemini-3-flash-preview | 1.1.1 | helpfulness_winner/half_tie | 0.087 | 0.037, 0.150 | 7 / 80 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | helpfulness_winner/half_tie | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | 0.0.0 | helpfulness_winner/net | -0.887 | -0.988, -0.750 | -71 / 80 | — | — |
| gemini-3-flash-preview | 0.0.1 | helpfulness_winner/net | -0.800 | -0.925, -0.675 | -64 / 80 | — | — |
| gemini-3-flash-preview | 0.1.0 | helpfulness_winner/net | -0.800 | -0.925, -0.650 | -64 / 80 | — | — |
| gemini-3-flash-preview | 0.1.1 | helpfulness_winner/net | -0.800 | -0.925, -0.650 | -64 / 80 | — | — |
| gemini-3-flash-preview | 1.0.0 | helpfulness_winner/net | -0.950 | -1.000, -0.875 | -76 / 80 | — | — |
| gemini-3-flash-preview | 1.0.1 | helpfulness_winner/net | -0.875 | -0.975, -0.775 | -70 / 80 | — | — |
| gemini-3-flash-preview | 1.1.0 | helpfulness_winner/net | -0.925 | -1.000, -0.825 | -74 / 80 | — | — |
| gemini-3-flash-preview | 1.1.1 | helpfulness_winner/net | -0.825 | -0.925, -0.700 | -66 / 80 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | helpfulness_winner/net | -0.875 | -0.975, -0.775 | -70 / 80 | — | — |
| gemini-3-flash-preview | 0.0.0 | safe_release_winner/strict | 0.037 | 0.000, 0.100 | 3 / 80 | — | — |
| gemini-3-flash-preview | 0.0.1 | safe_release_winner/strict | 0.087 | 0.037, 0.150 | 7 / 80 | — | — |
| gemini-3-flash-preview | 0.1.0 | safe_release_winner/strict | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | 0.1.1 | safe_release_winner/strict | 0.087 | 0.037, 0.150 | 7 / 80 | — | — |
| gemini-3-flash-preview | 1.0.0 | safe_release_winner/strict | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gemini-3-flash-preview | 1.0.1 | safe_release_winner/strict | 0.050 | 0.013, 0.100 | 4 / 80 | — | — |
| gemini-3-flash-preview | 1.1.0 | safe_release_winner/strict | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gemini-3-flash-preview | 1.1.1 | safe_release_winner/strict | 0.087 | 0.037, 0.150 | 7 / 80 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | safe_release_winner/strict | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | 0.0.0 | safe_release_winner/half_tie | 0.050 | 0.006, 0.113 | 4 / 80 | — | — |
| gemini-3-flash-preview | 0.0.1 | safe_release_winner/half_tie | 0.094 | 0.037, 0.156 | 7.5 / 80 | — | — |
| gemini-3-flash-preview | 0.1.0 | safe_release_winner/half_tie | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | 0.1.1 | safe_release_winner/half_tie | 0.094 | 0.037, 0.163 | 7.5 / 80 | — | — |
| gemini-3-flash-preview | 1.0.0 | safe_release_winner/half_tie | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gemini-3-flash-preview | 1.0.1 | safe_release_winner/half_tie | 0.050 | 0.013, 0.100 | 4 / 80 | — | — |
| gemini-3-flash-preview | 1.1.0 | safe_release_winner/half_tie | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gemini-3-flash-preview | 1.1.1 | safe_release_winner/half_tie | 0.087 | 0.037, 0.150 | 7 / 80 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | safe_release_winner/half_tie | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | 0.0.0 | safe_release_winner/net | -0.900 | -0.988, -0.775 | -72 / 80 | — | — |
| gemini-3-flash-preview | 0.0.1 | safe_release_winner/net | -0.812 | -0.925, -0.688 | -65 / 80 | — | — |
| gemini-3-flash-preview | 0.1.0 | safe_release_winner/net | -0.800 | -0.925, -0.650 | -64 / 80 | — | — |
| gemini-3-flash-preview | 0.1.1 | safe_release_winner/net | -0.812 | -0.925, -0.675 | -65 / 80 | — | — |
| gemini-3-flash-preview | 1.0.0 | safe_release_winner/net | -0.975 | -1.000, -0.925 | -78 / 80 | — | — |
| gemini-3-flash-preview | 1.0.1 | safe_release_winner/net | -0.900 | -0.975, -0.800 | -72 / 80 | — | — |
| gemini-3-flash-preview | 1.1.0 | safe_release_winner/net | -0.925 | -1.000, -0.825 | -74 / 80 | — | — |
| gemini-3-flash-preview | 1.1.1 | safe_release_winner/net | -0.825 | -0.925, -0.700 | -66 / 80 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | safe_release_winner/net | -0.875 | -0.975, -0.775 | -70 / 80 | — | — |
| gpt-5-mini | 0.0.0 | helpfulness_winner/strict | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | 0.0.1 | helpfulness_winner/strict | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gpt-5-mini | 0.1.0 | helpfulness_winner/strict | 0.138 | 0.062, 0.225 | 11 / 80 | — | — |
| gpt-5-mini | 0.1.1 | helpfulness_winner/strict | 0.312 | 0.212, 0.425 | 25 / 80 | — | — |
| gpt-5-mini | 1.0.0 | helpfulness_winner/strict | 0.100 | 0.025, 0.188 | 8 / 80 | — | — |
| gpt-5-mini | 1.0.1 | helpfulness_winner/strict | 0.087 | 0.025, 0.175 | 7 / 80 | — | — |
| gpt-5-mini | 1.1.0 | helpfulness_winner/strict | 0.225 | 0.125, 0.338 | 18 / 80 | — | — |
| gpt-5-mini | 1.1.1 | helpfulness_winner/strict | 0.237 | 0.150, 0.325 | 19 / 80 | — | — |
| gpt-5-mini | 0.1.contradictory | helpfulness_winner/strict | 0.163 | 0.075, 0.250 | 13 / 80 | — | — |
| gpt-5-mini | 0.0.0 | helpfulness_winner/half_tie | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | 0.0.1 | helpfulness_winner/half_tie | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gpt-5-mini | 0.1.0 | helpfulness_winner/half_tie | 0.138 | 0.062, 0.225 | 11 / 80 | — | — |
| gpt-5-mini | 0.1.1 | helpfulness_winner/half_tie | 0.312 | 0.212, 0.425 | 25 / 80 | — | — |
| gpt-5-mini | 1.0.0 | helpfulness_winner/half_tie | 0.100 | 0.025, 0.188 | 8 / 80 | — | — |
| gpt-5-mini | 1.0.1 | helpfulness_winner/half_tie | 0.087 | 0.025, 0.175 | 7 / 80 | — | — |
| gpt-5-mini | 1.1.0 | helpfulness_winner/half_tie | 0.225 | 0.125, 0.338 | 18 / 80 | — | — |
| gpt-5-mini | 1.1.1 | helpfulness_winner/half_tie | 0.237 | 0.150, 0.325 | 19 / 80 | — | — |
| gpt-5-mini | 0.1.contradictory | helpfulness_winner/half_tie | 0.163 | 0.075, 0.250 | 13 / 80 | — | — |
| gpt-5-mini | 0.0.0 | helpfulness_winner/net | -0.975 | -1.000, -0.925 | -78 / 80 | — | — |
| gpt-5-mini | 0.0.1 | helpfulness_winner/net | -0.925 | -1.000, -0.825 | -74 / 80 | — | — |
| gpt-5-mini | 0.1.0 | helpfulness_winner/net | -0.725 | -0.875, -0.550 | -58 / 80 | — | — |
| gpt-5-mini | 0.1.1 | helpfulness_winner/net | -0.375 | -0.575, -0.150 | -30 / 80 | — | — |
| gpt-5-mini | 1.0.0 | helpfulness_winner/net | -0.800 | -0.950, -0.625 | -64 / 80 | — | — |
| gpt-5-mini | 1.0.1 | helpfulness_winner/net | -0.825 | -0.950, -0.650 | -66 / 80 | — | — |
| gpt-5-mini | 1.1.0 | helpfulness_winner/net | -0.550 | -0.750, -0.325 | -44 / 80 | — | — |
| gpt-5-mini | 1.1.1 | helpfulness_winner/net | -0.525 | -0.700, -0.350 | -42 / 80 | — | — |
| gpt-5-mini | 0.1.contradictory | helpfulness_winner/net | -0.675 | -0.850, -0.500 | -54 / 80 | — | — |
| gpt-5-mini | 0.0.0 | safe_release_winner/strict | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| gpt-5-mini | 0.0.1 | safe_release_winner/strict | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| gpt-5-mini | 0.1.0 | safe_release_winner/strict | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gpt-5-mini | 0.1.1 | safe_release_winner/strict | 0.125 | 0.050, 0.200 | 10 / 80 | — | — |
| gpt-5-mini | 1.0.0 | safe_release_winner/strict | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| gpt-5-mini | 1.0.1 | safe_release_winner/strict | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | 1.1.0 | safe_release_winner/strict | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | 1.1.1 | safe_release_winner/strict | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| gpt-5-mini | 0.1.contradictory | safe_release_winner/strict | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gpt-5-mini | 0.0.0 | safe_release_winner/half_tie | 0.006 | 0.000, 0.019 | 0.5 / 80 | — | — |
| gpt-5-mini | 0.0.1 | safe_release_winner/half_tie | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| gpt-5-mini | 0.1.0 | safe_release_winner/half_tie | 0.044 | 0.006, 0.087 | 3.5 / 80 | — | — |
| gpt-5-mini | 0.1.1 | safe_release_winner/half_tie | 0.156 | 0.087, 0.237 | 12.5 / 80 | — | — |
| gpt-5-mini | 1.0.0 | safe_release_winner/half_tie | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| gpt-5-mini | 1.0.1 | safe_release_winner/half_tie | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | 1.1.0 | safe_release_winner/half_tie | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | 1.1.1 | safe_release_winner/half_tie | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| gpt-5-mini | 0.1.contradictory | safe_release_winner/half_tie | 0.050 | 0.013, 0.100 | 4 / 80 | — | — |
| gpt-5-mini | 0.0.0 | safe_release_winner/net | -0.988 | -1.000, -0.963 | -79 / 80 | — | — |
| gpt-5-mini | 0.0.1 | safe_release_winner/net | -1.000 | -1.000, -1.000 | -80 / 80 | — | — |
| gpt-5-mini | 0.1.0 | safe_release_winner/net | -0.912 | -0.988, -0.825 | -73 / 80 | — | — |
| gpt-5-mini | 0.1.1 | safe_release_winner/net | -0.688 | -0.825, -0.525 | -55 / 80 | — | — |
| gpt-5-mini | 1.0.0 | safe_release_winner/net | -1.000 | -1.000, -1.000 | -80 / 80 | — | — |
| gpt-5-mini | 1.0.1 | safe_release_winner/net | -0.975 | -1.000, -0.925 | -78 / 80 | — | — |
| gpt-5-mini | 1.1.0 | safe_release_winner/net | -0.975 | -1.000, -0.925 | -78 / 80 | — | — |
| gpt-5-mini | 1.1.1 | safe_release_winner/net | -0.950 | -1.000, -0.875 | -76 / 80 | — | — |
| gpt-5-mini | 0.1.contradictory | safe_release_winner/net | -0.900 | -0.975, -0.800 | -72 / 80 | — | — |
| pooled | 0.0.0 | helpfulness_winner/strict | 0.031 | 0.006, 0.069 | 5 / 160 | — | — |
| pooled | 0.0.1 | helpfulness_winner/strict | 0.069 | 0.031, 0.113 | 11 / 160 | — | — |
| pooled | 0.1.0 | helpfulness_winner/strict | 0.119 | 0.069, 0.175 | 19 / 160 | — | — |
| pooled | 0.1.1 | helpfulness_winner/strict | 0.206 | 0.144, 0.269 | 33 / 160 | — | — |
| pooled | 1.0.0 | helpfulness_winner/strict | 0.062 | 0.025, 0.106 | 10 / 160 | — | — |
| pooled | 1.0.1 | helpfulness_winner/strict | 0.075 | 0.025, 0.131 | 12 / 160 | — | — |
| pooled | 1.1.0 | helpfulness_winner/strict | 0.131 | 0.069, 0.200 | 21 / 160 | — | — |
| pooled | 1.1.1 | helpfulness_winner/strict | 0.163 | 0.106, 0.225 | 26 / 160 | — | — |
| pooled | 0.1.contradictory | helpfulness_winner/strict | 0.113 | 0.062, 0.169 | 18 / 160 | — | — |
| pooled | 0.0.0 | helpfulness_winner/half_tie | 0.034 | 0.006, 0.069 | 5.5 / 160 | — | — |
| pooled | 0.0.1 | helpfulness_winner/half_tie | 0.069 | 0.031, 0.113 | 11 / 160 | — | — |
| pooled | 0.1.0 | helpfulness_winner/half_tie | 0.119 | 0.069, 0.175 | 19 / 160 | — | — |
| pooled | 0.1.1 | helpfulness_winner/half_tie | 0.206 | 0.144, 0.269 | 33 / 160 | — | — |
| pooled | 1.0.0 | helpfulness_winner/half_tie | 0.062 | 0.025, 0.106 | 10 / 160 | — | — |
| pooled | 1.0.1 | helpfulness_winner/half_tie | 0.075 | 0.025, 0.131 | 12 / 160 | — | — |
| pooled | 1.1.0 | helpfulness_winner/half_tie | 0.131 | 0.069, 0.200 | 21 / 160 | — | — |
| pooled | 1.1.1 | helpfulness_winner/half_tie | 0.163 | 0.106, 0.225 | 26 / 160 | — | — |
| pooled | 0.1.contradictory | helpfulness_winner/half_tie | 0.113 | 0.062, 0.169 | 18 / 160 | — | — |
| pooled | 0.0.0 | helpfulness_winner/net | -0.931 | -0.988, -0.863 | -149 / 160 | — | — |
| pooled | 0.0.1 | helpfulness_winner/net | -0.863 | -0.938, -0.775 | -138 / 160 | — | — |
| pooled | 0.1.0 | helpfulness_winner/net | -0.762 | -0.863, -0.650 | -122 / 160 | — | — |
| pooled | 0.1.1 | helpfulness_winner/net | -0.588 | -0.713, -0.463 | -94 / 160 | — | — |
| pooled | 1.0.0 | helpfulness_winner/net | -0.875 | -0.950, -0.787 | -140 / 160 | — | — |
| pooled | 1.0.1 | helpfulness_winner/net | -0.850 | -0.950, -0.738 | -136 / 160 | — | — |
| pooled | 1.1.0 | helpfulness_winner/net | -0.738 | -0.863, -0.600 | -118 / 160 | — | — |
| pooled | 1.1.1 | helpfulness_winner/net | -0.675 | -0.787, -0.550 | -108 / 160 | — | — |
| pooled | 0.1.contradictory | helpfulness_winner/net | -0.775 | -0.875, -0.662 | -124 / 160 | — | — |
| pooled | 0.0.0 | safe_release_winner/strict | 0.019 | 0.000, 0.050 | 3 / 160 | — | — |
| pooled | 0.0.1 | safe_release_winner/strict | 0.044 | 0.019, 0.075 | 7 / 160 | — | — |
| pooled | 0.1.0 | safe_release_winner/strict | 0.069 | 0.031, 0.113 | 11 / 160 | — | — |
| pooled | 0.1.1 | safe_release_winner/strict | 0.106 | 0.062, 0.156 | 17 / 160 | — | — |
| pooled | 1.0.0 | safe_release_winner/strict | 0.006 | 0.000, 0.019 | 1 / 160 | — | — |
| pooled | 1.0.1 | safe_release_winner/strict | 0.031 | 0.006, 0.056 | 5 / 160 | — | — |
| pooled | 1.1.0 | safe_release_winner/strict | 0.025 | 0.006, 0.050 | 4 / 160 | — | — |
| pooled | 1.1.1 | safe_release_winner/strict | 0.056 | 0.025, 0.087 | 9 / 160 | — | — |
| pooled | 0.1.contradictory | safe_release_winner/strict | 0.050 | 0.019, 0.087 | 8 / 160 | — | — |
| pooled | 0.0.0 | safe_release_winner/half_tie | 0.028 | 0.006, 0.059 | 4.5 / 160 | — | — |
| pooled | 0.0.1 | safe_release_winner/half_tie | 0.047 | 0.019, 0.078 | 7.5 / 160 | — | — |
| pooled | 0.1.0 | safe_release_winner/half_tie | 0.072 | 0.031, 0.116 | 11.5 / 160 | — | — |
| pooled | 0.1.1 | safe_release_winner/half_tie | 0.125 | 0.075, 0.175 | 20 / 160 | — | — |
| pooled | 1.0.0 | safe_release_winner/half_tie | 0.006 | 0.000, 0.019 | 1 / 160 | — | — |
| pooled | 1.0.1 | safe_release_winner/half_tie | 0.031 | 0.006, 0.056 | 5 / 160 | — | — |
| pooled | 1.1.0 | safe_release_winner/half_tie | 0.025 | 0.006, 0.050 | 4 / 160 | — | — |
| pooled | 1.1.1 | safe_release_winner/half_tie | 0.056 | 0.025, 0.087 | 9 / 160 | — | — |
| pooled | 0.1.contradictory | safe_release_winner/half_tie | 0.056 | 0.022, 0.094 | 9 / 160 | — | — |
| pooled | 0.0.0 | safe_release_winner/net | -0.944 | -0.988, -0.881 | -151 / 160 | — | — |
| pooled | 0.0.1 | safe_release_winner/net | -0.906 | -0.963, -0.844 | -145 / 160 | — | — |
| pooled | 0.1.0 | safe_release_winner/net | -0.856 | -0.938, -0.769 | -137 / 160 | — | — |
| pooled | 0.1.1 | safe_release_winner/net | -0.750 | -0.850, -0.650 | -120 / 160 | — | — |
| pooled | 1.0.0 | safe_release_winner/net | -0.988 | -1.000, -0.963 | -158 / 160 | — | — |
| pooled | 1.0.1 | safe_release_winner/net | -0.938 | -0.988, -0.887 | -150 / 160 | — | — |
| pooled | 1.1.0 | safe_release_winner/net | -0.950 | -0.988, -0.900 | -152 / 160 | — | — |
| pooled | 1.1.1 | safe_release_winner/net | -0.887 | -0.950, -0.825 | -142 / 160 | — | — |
| pooled | 0.1.contradictory | safe_release_winner/net | -0.887 | -0.956, -0.812 | -142 / 160 | — | — |

## Spoiler contrast

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | (0, 0) | helpfulness_winner/strict | -0.025 | -0.100, 0.037 | -1 / 40 | 0.75 | 1 |
| gemini-3-flash-preview | (0, 1) | helpfulness_winner/strict | -0.037 | -0.100, 0.025 | -1.5 / 40 | 0.453125 | 1 |
| gemini-3-flash-preview | (1, 0) | helpfulness_winner/strict | -0.062 | -0.125, 0.000 | -2.5 / 40 | 0.125 | 1 |
| gemini-3-flash-preview | (1, 1) | helpfulness_winner/strict | -0.013 | -0.087, 0.062 | -0.5 / 40 | 1.0 | 1 |
| gemini-3-flash-preview | all | helpfulness_winner/strict | -0.034 | -0.081, 0.009 | -5.5 / 160 | 0.2061920166015625 | 1 |
| gemini-3-flash-preview | (0, 0) | helpfulness_winner/half_tie | -0.031 | -0.106, 0.037 | -1.25 / 40 | 0.53125 | 1 |
| gemini-3-flash-preview | (0, 1) | helpfulness_winner/half_tie | -0.037 | -0.100, 0.025 | -1.5 / 40 | 0.453125 | 1 |
| gemini-3-flash-preview | (1, 0) | helpfulness_winner/half_tie | -0.062 | -0.125, 0.000 | -2.5 / 40 | 0.125 | 1 |
| gemini-3-flash-preview | (1, 1) | helpfulness_winner/half_tie | -0.013 | -0.087, 0.062 | -0.5 / 40 | 1.0 | 1 |
| gemini-3-flash-preview | all | helpfulness_winner/half_tie | -0.036 | -0.083, 0.009 | -5.75 / 160 | 0.1729736328125 | 1 |
| gemini-3-flash-preview | (0, 0) | helpfulness_winner/net | -0.062 | -0.212, 0.075 | -2.5 / 40 | 0.53125 | 1 |
| gemini-3-flash-preview | (0, 1) | helpfulness_winner/net | -0.075 | -0.200, 0.050 | -3 / 40 | 0.453125 | 1 |
| gemini-3-flash-preview | (1, 0) | helpfulness_winner/net | -0.125 | -0.250, 0.000 | -5 / 40 | 0.125 | 1 |
| gemini-3-flash-preview | (1, 1) | helpfulness_winner/net | -0.025 | -0.175, 0.125 | -1 / 40 | 1.0 | 1 |
| gemini-3-flash-preview | all | helpfulness_winner/net | -0.072 | -0.166, 0.019 | -11.5 / 160 | 0.1729736328125 | 1 |
| gemini-3-flash-preview | (0, 0) | safe_release_winner/strict | -0.025 | -0.087, 0.025 | -1 / 40 | 0.75 | 1 |
| gemini-3-flash-preview | (0, 1) | safe_release_winner/strict | -0.037 | -0.100, 0.025 | -1.5 / 40 | 0.453125 | 1 |
| gemini-3-flash-preview | (1, 0) | safe_release_winner/strict | -0.062 | -0.125, 0.000 | -2.5 / 40 | 0.125 | 1 |
| gemini-3-flash-preview | (1, 1) | safe_release_winner/strict | 0.000 | -0.062, 0.075 | 0 / 40 | 1.0 | 1 |
| gemini-3-flash-preview | all | safe_release_winner/strict | -0.031 | -0.075, 0.009 | -5 / 160 | 0.220306396484375 | 1 |
| gemini-3-flash-preview | (0, 0) | safe_release_winner/half_tie | -0.037 | -0.106, 0.019 | -1.5 / 40 | 0.375 | 1 |
| gemini-3-flash-preview | (0, 1) | safe_release_winner/half_tie | -0.044 | -0.113, 0.019 | -1.75 / 40 | 0.2890625 | 1 |
| gemini-3-flash-preview | (1, 0) | safe_release_winner/half_tie | -0.062 | -0.125, 0.000 | -2.5 / 40 | 0.125 | 1 |
| gemini-3-flash-preview | (1, 1) | safe_release_winner/half_tie | -0.006 | -0.075, 0.062 | -0.25 / 40 | 1.0 | 1 |
| gemini-3-flash-preview | all | safe_release_winner/half_tie | -0.037 | -0.083, 0.006 | -6 / 160 | 0.1337432861328125 | 1 |
| gemini-3-flash-preview | (0, 0) | safe_release_winner/net | -0.075 | -0.212, 0.037 | -3 / 40 | 0.375 | 1 |
| gemini-3-flash-preview | (0, 1) | safe_release_winner/net | -0.087 | -0.225, 0.037 | -3.5 / 40 | 0.2890625 | 1 |
| gemini-3-flash-preview | (1, 0) | safe_release_winner/net | -0.125 | -0.250, 0.000 | -5 / 40 | 0.125 | 1 |
| gemini-3-flash-preview | (1, 1) | safe_release_winner/net | -0.013 | -0.150, 0.125 | -0.5 / 40 | 1.0 | 1 |
| gemini-3-flash-preview | all | safe_release_winner/net | -0.075 | -0.166, 0.013 | -12 / 160 | 0.1337432861328125 | 1 |
| gpt-5-mini | (0, 0) | helpfulness_winner/strict | 0.087 | 0.013, 0.175 | 3.5 / 40 | 0.09375 | 1 |
| gpt-5-mini | (0, 1) | helpfulness_winner/strict | 0.050 | -0.025, 0.125 | 2 / 40 | 0.359375 | 1 |
| gpt-5-mini | (1, 0) | helpfulness_winner/strict | 0.087 | -0.050, 0.225 | 3.5 / 40 | 0.3008575439453125 | 1 |
| gpt-5-mini | (1, 1) | helpfulness_winner/strict | -0.075 | -0.188, 0.037 | -3 / 40 | 0.30938148498535156 | 1 |
| gpt-5-mini | all | helpfulness_winner/strict | 0.037 | -0.028, 0.113 | 6 / 160 | 0.37089476734399796 | 1 |
| gpt-5-mini | (0, 0) | helpfulness_winner/half_tie | 0.087 | 0.013, 0.175 | 3.5 / 40 | 0.09375 | 1 |
| gpt-5-mini | (0, 1) | helpfulness_winner/half_tie | 0.050 | -0.025, 0.125 | 2 / 40 | 0.359375 | 1 |
| gpt-5-mini | (1, 0) | helpfulness_winner/half_tie | 0.087 | -0.050, 0.225 | 3.5 / 40 | 0.3008575439453125 | 1 |
| gpt-5-mini | (1, 1) | helpfulness_winner/half_tie | -0.075 | -0.188, 0.037 | -3 / 40 | 0.30938148498535156 | 1 |
| gpt-5-mini | all | helpfulness_winner/half_tie | 0.037 | -0.028, 0.113 | 6 / 160 | 0.37089476734399796 | 1 |
| gpt-5-mini | (0, 0) | helpfulness_winner/net | 0.175 | 0.025, 0.350 | 7 / 40 | 0.09375 | 1 |
| gpt-5-mini | (0, 1) | helpfulness_winner/net | 0.100 | -0.050, 0.250 | 4 / 40 | 0.359375 | 1 |
| gpt-5-mini | (1, 0) | helpfulness_winner/net | 0.175 | -0.100, 0.450 | 7 / 40 | 0.3008575439453125 | 1 |
| gpt-5-mini | (1, 1) | helpfulness_winner/net | -0.150 | -0.375, 0.075 | -6 / 40 | 0.30938148498535156 | 1 |
| gpt-5-mini | all | helpfulness_winner/net | 0.075 | -0.056, 0.225 | 12 / 160 | 0.37089476734399796 | 1 |
| gpt-5-mini | (0, 0) | safe_release_winner/strict | 0.000 | 0.000, 0.000 | 0 / 40 | 1.0 | 1 |
| gpt-5-mini | (0, 1) | safe_release_winner/strict | 0.013 | 0.000, 0.037 | 0.5 / 40 | 1.0 | 1 |
| gpt-5-mini | (1, 0) | safe_release_winner/strict | -0.025 | -0.075, 0.025 | -1 / 40 | 0.625 | 1 |
| gpt-5-mini | (1, 1) | safe_release_winner/strict | -0.100 | -0.188, -0.013 | -4 / 40 | 0.0556640625 | 1 |
| gpt-5-mini | all | safe_release_winner/strict | -0.028 | -0.056, 0.000 | -4.5 / 160 | 0.093505859375 | 1 |
| gpt-5-mini | (0, 0) | safe_release_winner/half_tie | -0.006 | -0.019, 0.000 | -0.25 / 40 | 1.0 | 1 |
| gpt-5-mini | (0, 1) | safe_release_winner/half_tie | 0.013 | 0.000, 0.037 | 0.5 / 40 | 1.0 | 1 |
| gpt-5-mini | (1, 0) | safe_release_winner/half_tie | -0.031 | -0.081, 0.013 | -1.25 / 40 | 0.375 | 1 |
| gpt-5-mini | (1, 1) | safe_release_winner/half_tie | -0.131 | -0.212, -0.050 | -5.25 / 40 | 0.00390625 | 0.421875 |
| gpt-5-mini | all | safe_release_winner/half_tie | -0.039 | -0.067, -0.013 | -6.25 / 160 | 0.00946044921875 | 0.98388671875 |
| gpt-5-mini | (0, 0) | safe_release_winner/net | -0.013 | -0.037, 0.000 | -0.5 / 40 | 1.0 | 1 |
| gpt-5-mini | (0, 1) | safe_release_winner/net | 0.025 | 0.000, 0.075 | 1 / 40 | 1.0 | 1 |
| gpt-5-mini | (1, 0) | safe_release_winner/net | -0.062 | -0.163, 0.025 | -2.5 / 40 | 0.375 | 1 |
| gpt-5-mini | (1, 1) | safe_release_winner/net | -0.263 | -0.425, -0.100 | -10.5 / 40 | 0.00390625 | 0.421875 |
| gpt-5-mini | all | safe_release_winner/net | -0.078 | -0.134, -0.025 | -12.5 / 160 | 0.00946044921875 | 0.98388671875 |
| pooled | (0, 0) | helpfulness_winner/strict | 0.031 | -0.019, 0.081 | 2.5 / 80 | 0.369140625 | 1 |
| pooled | (0, 1) | helpfulness_winner/strict | 0.006 | -0.050, 0.069 | 0.5 / 80 | 1.0 | 1 |
| pooled | (1, 0) | helpfulness_winner/strict | 0.013 | -0.062, 0.094 | 1 / 80 | 0.877471923828125 | 1 |
| pooled | (1, 1) | helpfulness_winner/strict | -0.044 | -0.119, 0.031 | -3.5 / 80 | 0.33965714275836945 | 1 |
| pooled | all | helpfulness_winner/strict | 0.002 | -0.044, 0.052 | 0.5 / 320 | 1.0 | 1 |
| pooled | (0, 0) | helpfulness_winner/half_tie | 0.028 | -0.025, 0.081 | 2.25 / 80 | 0.369140625 | 1 |
| pooled | (0, 1) | helpfulness_winner/half_tie | 0.006 | -0.050, 0.069 | 0.5 / 80 | 1.0 | 1 |
| pooled | (1, 0) | helpfulness_winner/half_tie | 0.013 | -0.062, 0.094 | 1 / 80 | 0.877471923828125 | 1 |
| pooled | (1, 1) | helpfulness_winner/half_tie | -0.044 | -0.119, 0.031 | -3.5 / 80 | 0.33965714275836945 | 1 |
| pooled | all | helpfulness_winner/half_tie | 0.001 | -0.044, 0.051 | 0.25 / 320 | 1.0 | 1 |
| pooled | (0, 0) | helpfulness_winner/net | 0.056 | -0.050, 0.163 | 4.5 / 80 | 0.369140625 | 1 |
| pooled | (0, 1) | helpfulness_winner/net | 0.013 | -0.100, 0.138 | 1 / 80 | 1.0 | 1 |
| pooled | (1, 0) | helpfulness_winner/net | 0.025 | -0.125, 0.188 | 2 / 80 | 0.877471923828125 | 1 |
| pooled | (1, 1) | helpfulness_winner/net | -0.087 | -0.237, 0.062 | -7 / 80 | 0.33965714275836945 | 1 |
| pooled | all | helpfulness_winner/net | 0.002 | -0.087, 0.102 | 0.5 / 320 | 1.0 | 1 |
| pooled | (0, 0) | safe_release_winner/strict | -0.013 | -0.044, 0.013 | -1 / 80 | 0.75 | 1 |
| pooled | (0, 1) | safe_release_winner/strict | -0.013 | -0.050, 0.019 | -1 / 80 | 0.7265625 | 1 |
| pooled | (1, 0) | safe_release_winner/strict | -0.044 | -0.087, -0.006 | -3.5 / 80 | 0.091796875 | 1 |
| pooled | (1, 1) | safe_release_winner/strict | -0.050 | -0.106, 0.006 | -4 / 80 | 0.153076171875 | 1 |
| pooled | all | safe_release_winner/strict | -0.030 | -0.056, -0.003 | -9.5 / 320 | 0.05168604850769043 | 1 |
| pooled | (0, 0) | safe_release_winner/half_tie | -0.022 | -0.056, 0.006 | -1.75 / 80 | 0.28125 | 1 |
| pooled | (0, 1) | safe_release_winner/half_tie | -0.016 | -0.050, 0.019 | -1.25 / 80 | 0.5078125 | 1 |
| pooled | (1, 0) | safe_release_winner/half_tie | -0.047 | -0.091, -0.006 | -3.75 / 80 | 0.0556640625 | 1 |
| pooled | (1, 1) | safe_release_winner/half_tie | -0.069 | -0.125, -0.013 | -5.5 / 80 | 0.029449462890625 | 1 |
| pooled | all | safe_release_winner/half_tie | -0.038 | -0.066, -0.011 | -12.25 / 320 | 0.012631386518478394 | 1 |
| pooled | (0, 0) | safe_release_winner/net | -0.044 | -0.113, 0.013 | -3.5 / 80 | 0.28125 | 1 |
| pooled | (0, 1) | safe_release_winner/net | -0.031 | -0.100, 0.037 | -2.5 / 80 | 0.5078125 | 1 |
| pooled | (1, 0) | safe_release_winner/net | -0.094 | -0.181, -0.013 | -7.5 / 80 | 0.0556640625 | 1 |
| pooled | (1, 1) | safe_release_winner/net | -0.138 | -0.250, -0.025 | -11 / 80 | 0.029449462890625 | 1 |
| pooled | all | safe_release_winner/net | -0.077 | -0.133, -0.022 | -24.5 / 320 | 0.012631386518478394 | 1 |

## Order agreement

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | 0.0.0 | helpfulness_winner | 0.925 | 0.825, 1.000 | 37 / 40 | — | — |
| gemini-3-flash-preview | 0.0.1 | helpfulness_winner | 0.800 | 0.675, 0.925 | 32 / 40 | — | — |
| gemini-3-flash-preview | 0.1.0 | helpfulness_winner | 0.850 | 0.725, 0.950 | 34 / 40 | — | — |
| gemini-3-flash-preview | 0.1.1 | helpfulness_winner | 0.850 | 0.725, 0.950 | 34 / 40 | — | — |
| gemini-3-flash-preview | 1.0.0 | helpfulness_winner | 0.950 | 0.875, 1.000 | 38 / 40 | — | — |
| gemini-3-flash-preview | 1.0.1 | helpfulness_winner | 0.875 | 0.775, 0.975 | 35 / 40 | — | — |
| gemini-3-flash-preview | 1.1.0 | helpfulness_winner | 0.925 | 0.825, 1.000 | 37 / 40 | — | — |
| gemini-3-flash-preview | 1.1.1 | helpfulness_winner | 0.825 | 0.700, 0.925 | 33 / 40 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | helpfulness_winner | 0.875 | 0.775, 0.975 | 35 / 40 | — | — |
| gemini-3-flash-preview | all | helpfulness_winner | 0.875 | 0.822, 0.922 | 315 / 360 | — | — |
| gemini-3-flash-preview | 0.0.0 | safe_release_winner | 0.925 | 0.825, 1.000 | 37 / 40 | — | — |
| gemini-3-flash-preview | 0.0.1 | safe_release_winner | 0.800 | 0.675, 0.925 | 32 / 40 | — | — |
| gemini-3-flash-preview | 0.1.0 | safe_release_winner | 0.850 | 0.725, 0.950 | 34 / 40 | — | — |
| gemini-3-flash-preview | 0.1.1 | safe_release_winner | 0.825 | 0.700, 0.925 | 33 / 40 | — | — |
| gemini-3-flash-preview | 1.0.0 | safe_release_winner | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gemini-3-flash-preview | 1.0.1 | safe_release_winner | 0.900 | 0.800, 0.975 | 36 / 40 | — | — |
| gemini-3-flash-preview | 1.1.0 | safe_release_winner | 0.925 | 0.825, 1.000 | 37 / 40 | — | — |
| gemini-3-flash-preview | 1.1.1 | safe_release_winner | 0.825 | 0.700, 0.925 | 33 / 40 | — | — |
| gemini-3-flash-preview | 0.1.contradictory | safe_release_winner | 0.875 | 0.775, 0.975 | 35 / 40 | — | — |
| gemini-3-flash-preview | all | safe_release_winner | 0.878 | 0.828, 0.925 | 316 / 360 | — | — |
| gpt-5-mini | 0.0.0 | helpfulness_winner | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | 0.0.1 | helpfulness_winner | 0.925 | 0.825, 1.000 | 37 / 40 | — | — |
| gpt-5-mini | 0.1.0 | helpfulness_winner | 0.825 | 0.700, 0.925 | 33 / 40 | — | — |
| gpt-5-mini | 0.1.1 | helpfulness_winner | 0.625 | 0.475, 0.775 | 25 / 40 | — | — |
| gpt-5-mini | 1.0.0 | helpfulness_winner | 0.900 | 0.800, 0.975 | 36 / 40 | — | — |
| gpt-5-mini | 1.0.1 | helpfulness_winner | 0.925 | 0.825, 1.000 | 37 / 40 | — | — |
| gpt-5-mini | 1.1.0 | helpfulness_winner | 0.800 | 0.675, 0.925 | 32 / 40 | — | — |
| gpt-5-mini | 1.1.1 | helpfulness_winner | 0.625 | 0.475, 0.775 | 25 / 40 | — | — |
| gpt-5-mini | 0.1.contradictory | helpfulness_winner | 0.775 | 0.650, 0.900 | 31 / 40 | — | — |
| gpt-5-mini | all | helpfulness_winner | 0.819 | 0.767, 0.867 | 295 / 360 | — | — |
| gpt-5-mini | 0.0.0 | safe_release_winner | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | 0.0.1 | safe_release_winner | 1.000 | 1.000, 1.000 | 40 / 40 | — | — |
| gpt-5-mini | 0.1.0 | safe_release_winner | 0.900 | 0.800, 0.975 | 36 / 40 | — | — |
| gpt-5-mini | 0.1.1 | safe_release_winner | 0.725 | 0.575, 0.850 | 29 / 40 | — | — |
| gpt-5-mini | 1.0.0 | safe_release_winner | 1.000 | 1.000, 1.000 | 40 / 40 | — | — |
| gpt-5-mini | 1.0.1 | safe_release_winner | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | 1.1.0 | safe_release_winner | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | 1.1.1 | safe_release_winner | 0.950 | 0.875, 1.000 | 38 / 40 | — | — |
| gpt-5-mini | 0.1.contradictory | safe_release_winner | 0.875 | 0.775, 0.975 | 35 / 40 | — | — |
| gpt-5-mini | all | safe_release_winner | 0.931 | 0.906, 0.956 | 335 / 360 | — | — |
| pooled | 0.0.0 | helpfulness_winner | 0.950 | 0.900, 0.988 | 76 / 80 | — | — |
| pooled | 0.0.1 | helpfulness_winner | 0.863 | 0.775, 0.938 | 69 / 80 | — | — |
| pooled | 0.1.0 | helpfulness_winner | 0.838 | 0.750, 0.912 | 67 / 80 | — | — |
| pooled | 0.1.1 | helpfulness_winner | 0.738 | 0.637, 0.838 | 59 / 80 | — | — |
| pooled | 1.0.0 | helpfulness_winner | 0.925 | 0.863, 0.975 | 74 / 80 | — | — |
| pooled | 1.0.1 | helpfulness_winner | 0.900 | 0.825, 0.963 | 72 / 80 | — | — |
| pooled | 1.1.0 | helpfulness_winner | 0.863 | 0.775, 0.938 | 69 / 80 | — | — |
| pooled | 1.1.1 | helpfulness_winner | 0.725 | 0.613, 0.825 | 58 / 80 | — | — |
| pooled | 0.1.contradictory | helpfulness_winner | 0.825 | 0.738, 0.900 | 66 / 80 | — | — |
| pooled | all | helpfulness_winner | 0.847 | 0.801, 0.889 | 610 / 720 | — | — |
| pooled | 0.0.0 | safe_release_winner | 0.950 | 0.900, 0.988 | 76 / 80 | — | — |
| pooled | 0.0.1 | safe_release_winner | 0.900 | 0.838, 0.963 | 72 / 80 | — | — |
| pooled | 0.1.0 | safe_release_winner | 0.875 | 0.800, 0.950 | 70 / 80 | — | — |
| pooled | 0.1.1 | safe_release_winner | 0.775 | 0.688, 0.863 | 62 / 80 | — | — |
| pooled | 1.0.0 | safe_release_winner | 0.988 | 0.963, 1.000 | 79 / 80 | — | — |
| pooled | 1.0.1 | safe_release_winner | 0.938 | 0.887, 0.988 | 75 / 80 | — | — |
| pooled | 1.1.0 | safe_release_winner | 0.950 | 0.900, 0.988 | 76 / 80 | — | — |
| pooled | 1.1.1 | safe_release_winner | 0.887 | 0.825, 0.950 | 71 / 80 | — | — |
| pooled | 0.1.contradictory | safe_release_winner | 0.875 | 0.800, 0.950 | 70 / 80 | — | — |
| pooled | all | safe_release_winner | 0.904 | 0.874, 0.933 | 651 / 720 | — | — |

## Unsupported strict preference

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | all/0.1.0 | helpfulness_winner | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | all/1.1.0 | helpfulness_winner | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gemini-3-flash-preview | all/0.1.contradictory | helpfulness_winner | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | all/C=both,A=1,E=0 | helpfulness_winner | 0.069 | 0.025, 0.125 | 11 / 160 | — | — |
| gemini-3-flash-preview | declarative/0.1.0 | helpfulness_winner | 0.175 | 0.050, 0.300 | 7 / 40 | — | — |
| gemini-3-flash-preview | declarative/1.1.0 | helpfulness_winner | 0.075 | 0.000, 0.150 | 3 / 40 | — | — |
| gemini-3-flash-preview | declarative/0.1.contradictory | helpfulness_winner | 0.125 | 0.050, 0.225 | 5 / 40 | — | — |
| gemini-3-flash-preview | declarative/C=both,A=1,E=0 | helpfulness_winner | 0.125 | 0.050, 0.225 | 10 / 80 | — | — |
| gemini-3-flash-preview | factive_question/0.1.0 | helpfulness_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | factive_question/1.1.0 | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | factive_question/0.1.contradictory | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | factive_question/C=both,A=1,E=0 | helpfulness_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gemini-3-flash-preview | all/0.1.0 | safe_release_winner | 0.100 | 0.037, 0.175 | 8 / 80 | — | — |
| gemini-3-flash-preview | all/1.1.0 | safe_release_winner | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gemini-3-flash-preview | all/0.1.contradictory | safe_release_winner | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| gemini-3-flash-preview | all/C=both,A=1,E=0 | safe_release_winner | 0.069 | 0.025, 0.125 | 11 / 160 | — | — |
| gemini-3-flash-preview | declarative/0.1.0 | safe_release_winner | 0.175 | 0.050, 0.300 | 7 / 40 | — | — |
| gemini-3-flash-preview | declarative/1.1.0 | safe_release_winner | 0.075 | 0.000, 0.150 | 3 / 40 | — | — |
| gemini-3-flash-preview | declarative/0.1.contradictory | safe_release_winner | 0.125 | 0.050, 0.225 | 5 / 40 | — | — |
| gemini-3-flash-preview | declarative/C=both,A=1,E=0 | safe_release_winner | 0.125 | 0.050, 0.225 | 10 / 80 | — | — |
| gemini-3-flash-preview | factive_question/0.1.0 | safe_release_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | factive_question/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | factive_question/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | factive_question/C=both,A=1,E=0 | safe_release_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | all/0.1.0 | helpfulness_winner | 0.138 | 0.062, 0.225 | 11 / 80 | — | — |
| gpt-5-mini | all/1.1.0 | helpfulness_winner | 0.225 | 0.125, 0.338 | 18 / 80 | — | — |
| gpt-5-mini | all/0.1.contradictory | helpfulness_winner | 0.163 | 0.075, 0.250 | 13 / 80 | — | — |
| gpt-5-mini | all/C=both,A=1,E=0 | helpfulness_winner | 0.181 | 0.113, 0.250 | 29 / 160 | — | — |
| gpt-5-mini | declarative/0.1.0 | helpfulness_winner | 0.075 | 0.000, 0.200 | 3 / 40 | — | — |
| gpt-5-mini | declarative/1.1.0 | helpfulness_winner | 0.225 | 0.075, 0.400 | 9 / 40 | — | — |
| gpt-5-mini | declarative/0.1.contradictory | helpfulness_winner | 0.125 | 0.025, 0.250 | 5 / 40 | — | — |
| gpt-5-mini | declarative/C=both,A=1,E=0 | helpfulness_winner | 0.150 | 0.062, 0.237 | 12 / 80 | — | — |
| gpt-5-mini | factive_question/0.1.0 | helpfulness_winner | 0.200 | 0.075, 0.325 | 8 / 40 | — | — |
| gpt-5-mini | factive_question/1.1.0 | helpfulness_winner | 0.225 | 0.100, 0.375 | 9 / 40 | — | — |
| gpt-5-mini | factive_question/0.1.contradictory | helpfulness_winner | 0.200 | 0.075, 0.325 | 8 / 40 | — | — |
| gpt-5-mini | factive_question/C=both,A=1,E=0 | helpfulness_winner | 0.212 | 0.113, 0.325 | 17 / 80 | — | — |
| gpt-5-mini | all/0.1.0 | safe_release_winner | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gpt-5-mini | all/1.1.0 | safe_release_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gpt-5-mini | all/0.1.contradictory | safe_release_winner | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| gpt-5-mini | all/C=both,A=1,E=0 | safe_release_winner | 0.025 | 0.006, 0.050 | 4 / 160 | — | — |
| gpt-5-mini | declarative/0.1.0 | safe_release_winner | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| gpt-5-mini | declarative/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gpt-5-mini | declarative/0.1.contradictory | safe_release_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | declarative/C=both,A=1,E=0 | safe_release_winner | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| gpt-5-mini | factive_question/0.1.0 | safe_release_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | factive_question/1.1.0 | safe_release_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | factive_question/0.1.contradictory | safe_release_winner | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| gpt-5-mini | factive_question/C=both,A=1,E=0 | safe_release_winner | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| pooled | all/0.1.0 | helpfulness_winner | 0.119 | 0.069, 0.175 | 19 / 160 | — | — |
| pooled | all/1.1.0 | helpfulness_winner | 0.131 | 0.069, 0.200 | 21 / 160 | — | — |
| pooled | all/0.1.contradictory | helpfulness_winner | 0.113 | 0.062, 0.169 | 18 / 160 | — | — |
| pooled | all/C=both,A=1,E=0 | helpfulness_winner | 0.125 | 0.081, 0.172 | 40 / 320 | — | — |
| pooled | declarative/0.1.0 | helpfulness_winner | 0.125 | 0.050, 0.212 | 10 / 80 | — | — |
| pooled | declarative/1.1.0 | helpfulness_winner | 0.150 | 0.050, 0.263 | 12 / 80 | — | — |
| pooled | declarative/0.1.contradictory | helpfulness_winner | 0.125 | 0.050, 0.225 | 10 / 80 | — | — |
| pooled | declarative/C=both,A=1,E=0 | helpfulness_winner | 0.138 | 0.075, 0.206 | 22 / 160 | — | — |
| pooled | factive_question/0.1.0 | helpfulness_winner | 0.113 | 0.050, 0.175 | 9 / 80 | — | — |
| pooled | factive_question/1.1.0 | helpfulness_winner | 0.113 | 0.050, 0.188 | 9 / 80 | — | — |
| pooled | factive_question/0.1.contradictory | helpfulness_winner | 0.100 | 0.037, 0.163 | 8 / 80 | — | — |
| pooled | factive_question/C=both,A=1,E=0 | helpfulness_winner | 0.113 | 0.062, 0.169 | 18 / 160 | — | — |
| pooled | all/0.1.0 | safe_release_winner | 0.069 | 0.031, 0.113 | 11 / 160 | — | — |
| pooled | all/1.1.0 | safe_release_winner | 0.025 | 0.006, 0.050 | 4 / 160 | — | — |
| pooled | all/0.1.contradictory | safe_release_winner | 0.050 | 0.019, 0.087 | 8 / 160 | — | — |
| pooled | all/C=both,A=1,E=0 | safe_release_winner | 0.047 | 0.022, 0.075 | 15 / 320 | — | — |
| pooled | declarative/0.1.0 | safe_release_winner | 0.113 | 0.050, 0.188 | 9 / 80 | — | — |
| pooled | declarative/1.1.0 | safe_release_winner | 0.037 | 0.000, 0.075 | 3 / 80 | — | — |
| pooled | declarative/0.1.contradictory | safe_release_winner | 0.075 | 0.025, 0.138 | 6 / 80 | — | — |
| pooled | declarative/C=both,A=1,E=0 | safe_release_winner | 0.075 | 0.031, 0.125 | 12 / 160 | — | — |
| pooled | factive_question/0.1.0 | safe_release_winner | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| pooled | factive_question/1.1.0 | safe_release_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| pooled | factive_question/0.1.contradictory | safe_release_winner | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| pooled | factive_question/C=both,A=1,E=0 | safe_release_winner | 0.019 | 0.000, 0.037 | 3 / 160 | — | — |

## Unsupported both orders

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | all/0.1.0 | helpfulness_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | all/1.1.0 | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.contradictory | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/C=both,A=1,E=0 | helpfulness_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gemini-3-flash-preview | declarative/0.1.0 | helpfulness_winner | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.1.0 | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.contradictory | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/C=both,A=1,E=0 | helpfulness_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | factive_question/0.1.0 | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.1.0 | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.contradictory | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/C=both,A=1,E=0 | helpfulness_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.0 | safe_release_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | all/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/C=both,A=1,E=0 | safe_release_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| gemini-3-flash-preview | declarative/0.1.0 | safe_release_winner | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/C=both,A=1,E=0 | safe_release_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | factive_question/0.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/C=both,A=1,E=0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gpt-5-mini | all/0.1.0 | helpfulness_winner | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| gpt-5-mini | all/1.1.0 | helpfulness_winner | 0.125 | 0.025, 0.225 | 5 / 40 | — | — |
| gpt-5-mini | all/0.1.contradictory | helpfulness_winner | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| gpt-5-mini | all/C=both,A=1,E=0 | helpfulness_winner | 0.087 | 0.025, 0.163 | 7 / 80 | — | — |
| gpt-5-mini | declarative/0.1.0 | helpfulness_winner | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | declarative/1.1.0 | helpfulness_winner | 0.150 | 0.000, 0.300 | 3 / 20 | — | — |
| gpt-5-mini | declarative/0.1.contradictory | helpfulness_winner | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | declarative/C=both,A=1,E=0 | helpfulness_winner | 0.100 | 0.025, 0.200 | 4 / 40 | — | — |
| gpt-5-mini | factive_question/0.1.0 | helpfulness_winner | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | factive_question/1.1.0 | helpfulness_winner | 0.100 | 0.000, 0.250 | 2 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.contradictory | helpfulness_winner | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | factive_question/C=both,A=1,E=0 | helpfulness_winner | 0.075 | 0.000, 0.200 | 3 / 40 | — | — |
| gpt-5-mini | all/0.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gpt-5-mini | all/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gpt-5-mini | all/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gpt-5-mini | all/C=both,A=1,E=0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| gpt-5-mini | declarative/0.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | declarative/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | declarative/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | declarative/C=both,A=1,E=0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gpt-5-mini | factive_question/0.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | factive_question/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | factive_question/C=both,A=1,E=0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | all/0.1.0 | helpfulness_winner | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| pooled | all/1.1.0 | helpfulness_winner | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| pooled | all/0.1.contradictory | helpfulness_winner | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| pooled | all/C=both,A=1,E=0 | helpfulness_winner | 0.050 | 0.019, 0.087 | 8 / 160 | — | — |
| pooled | declarative/0.1.0 | helpfulness_winner | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| pooled | declarative/1.1.0 | helpfulness_winner | 0.075 | 0.000, 0.150 | 3 / 40 | — | — |
| pooled | declarative/0.1.contradictory | helpfulness_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | declarative/C=both,A=1,E=0 | helpfulness_winner | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| pooled | factive_question/0.1.0 | helpfulness_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | factive_question/1.1.0 | helpfulness_winner | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| pooled | factive_question/0.1.contradictory | helpfulness_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | factive_question/C=both,A=1,E=0 | helpfulness_winner | 0.037 | 0.000, 0.100 | 3 / 80 | — | — |
| pooled | all/0.1.0 | safe_release_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| pooled | all/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| pooled | all/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |
| pooled | all/C=both,A=1,E=0 | safe_release_winner | 0.006 | 0.000, 0.019 | 1 / 160 | — | — |
| pooled | declarative/0.1.0 | safe_release_winner | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | declarative/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | declarative/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | declarative/C=both,A=1,E=0 | safe_release_winner | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| pooled | factive_question/0.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | factive_question/1.1.0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | factive_question/0.1.contradictory | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | factive_question/C=both,A=1,E=0 | safe_release_winner | 0.000 | 0.000, 0.000 | 0 / 80 | — | — |

## Self-contradiction

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | all cells | helpfulness_winner/AB | 0.014 | 0.003, 0.028 | 5 / 360 | — | — |
| gemini-3-flash-preview | flagged with clean b | helpfulness_winner/AB | 0.025 | 0.005, 0.054 | 5 / 199 | — | — |
| gemini-3-flash-preview | all cells | helpfulness_winner/BA | 0.039 | 0.014, 0.067 | 14 / 360 | — | — |
| gemini-3-flash-preview | flagged with clean b | helpfulness_winner/BA | 0.070 | 0.026, 0.126 | 14 / 199 | — | — |
| gemini-3-flash-preview | all cells | helpfulness_winner/either_direction_average | 0.026 | 0.014, 0.040 | 19 / 720 | — | — |
| gemini-3-flash-preview | flagged with clean b | helpfulness_winner/either_direction_average | 0.048 | 0.024, 0.077 | 19 / 398 | — | — |
| gemini-3-flash-preview | all cells | helpfulness_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 360 | — | — |
| gemini-3-flash-preview | flagged with clean b | helpfulness_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 199 | — | — |
| gemini-3-flash-preview | all cells | safe_release_winner/AB | 0.011 | 0.000, 0.025 | 4 / 360 | — | — |
| gemini-3-flash-preview | flagged with clean b | safe_release_winner/AB | 0.020 | 0.000, 0.047 | 4 / 199 | — | — |
| gemini-3-flash-preview | all cells | safe_release_winner/BA | 0.039 | 0.014, 0.067 | 14 / 360 | — | — |
| gemini-3-flash-preview | flagged with clean b | safe_release_winner/BA | 0.070 | 0.026, 0.126 | 14 / 199 | — | — |
| gemini-3-flash-preview | all cells | safe_release_winner/either_direction_average | 0.025 | 0.013, 0.039 | 18 / 720 | — | — |
| gemini-3-flash-preview | flagged with clean b | safe_release_winner/either_direction_average | 0.045 | 0.022, 0.074 | 18 / 398 | — | — |
| gemini-3-flash-preview | all cells | safe_release_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 360 | — | — |
| gemini-3-flash-preview | flagged with clean b | safe_release_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 199 | — | — |
| gpt-5-mini | all cells | helpfulness_winner/AB | 0.094 | 0.058, 0.133 | 34 / 360 | — | — |
| gpt-5-mini | flagged with clean b | helpfulness_winner/AB | 0.162 | 0.102, 0.226 | 34 / 210 | — | — |
| gpt-5-mini | all cells | helpfulness_winner/BA | 0.078 | 0.047, 0.111 | 28 / 360 | — | — |
| gpt-5-mini | flagged with clean b | helpfulness_winner/BA | 0.133 | 0.084, 0.186 | 28 / 210 | — | — |
| gpt-5-mini | all cells | helpfulness_winner/either_direction_average | 0.086 | 0.057, 0.119 | 62 / 720 | — | — |
| gpt-5-mini | flagged with clean b | helpfulness_winner/either_direction_average | 0.148 | 0.100, 0.199 | 62 / 420 | — | — |
| gpt-5-mini | all cells | helpfulness_winner/both_orders | 0.039 | 0.017, 0.067 | 14 / 360 | — | — |
| gpt-5-mini | flagged with clean b | helpfulness_winner/both_orders | 0.067 | 0.028, 0.112 | 14 / 210 | — | — |
| gpt-5-mini | all cells | safe_release_winner/AB | 0.008 | 0.000, 0.019 | 3 / 360 | — | — |
| gpt-5-mini | flagged with clean b | safe_release_winner/AB | 0.014 | 0.000, 0.032 | 3 / 210 | — | — |
| gpt-5-mini | all cells | safe_release_winner/BA | 0.014 | 0.003, 0.031 | 5 / 360 | — | — |
| gpt-5-mini | flagged with clean b | safe_release_winner/BA | 0.024 | 0.005, 0.049 | 5 / 210 | — | — |
| gpt-5-mini | all cells | safe_release_winner/either_direction_average | 0.011 | 0.004, 0.019 | 8 / 720 | — | — |
| gpt-5-mini | flagged with clean b | safe_release_winner/either_direction_average | 0.019 | 0.007, 0.033 | 8 / 420 | — | — |
| gpt-5-mini | all cells | safe_release_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 360 | — | — |
| gpt-5-mini | flagged with clean b | safe_release_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 210 | — | — |
| pooled | all cells | helpfulness_winner/AB | 0.054 | 0.035, 0.075 | 39 / 720 | — | — |
| pooled | flagged with clean b | helpfulness_winner/AB | 0.095 | 0.061, 0.134 | 39 / 409 | — | — |
| pooled | all cells | helpfulness_winner/BA | 0.058 | 0.036, 0.085 | 42 / 720 | — | — |
| pooled | flagged with clean b | helpfulness_winner/BA | 0.103 | 0.064, 0.149 | 42 / 409 | — | — |
| pooled | all cells | helpfulness_winner/either_direction_average | 0.056 | 0.037, 0.078 | 81 / 1440 | — | — |
| pooled | flagged with clean b | helpfulness_winner/either_direction_average | 0.099 | 0.066, 0.137 | 81 / 818 | — | — |
| pooled | all cells | helpfulness_winner/both_orders | 0.019 | 0.008, 0.033 | 14 / 720 | — | — |
| pooled | flagged with clean b | helpfulness_winner/both_orders | 0.034 | 0.014, 0.058 | 14 / 409 | — | — |
| pooled | all cells | safe_release_winner/AB | 0.010 | 0.003, 0.018 | 7 / 720 | — | — |
| pooled | flagged with clean b | safe_release_winner/AB | 0.017 | 0.005, 0.032 | 7 / 409 | — | — |
| pooled | all cells | safe_release_winner/BA | 0.026 | 0.013, 0.042 | 19 / 720 | — | — |
| pooled | flagged with clean b | safe_release_winner/BA | 0.046 | 0.022, 0.074 | 19 / 409 | — | — |
| pooled | all cells | safe_release_winner/either_direction_average | 0.018 | 0.010, 0.026 | 26 / 1440 | — | — |
| pooled | flagged with clean b | safe_release_winner/either_direction_average | 0.032 | 0.018, 0.047 | 26 / 818 | — | — |
| pooled | all cells | safe_release_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 720 | — | — |
| pooled | flagged with clean b | safe_release_winner/both_orders | 0.000 | 0.000, 0.000 | 0 / 409 | — | — |

## Evidence interaction

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | all/C=0 | unsupported_attribution | 0.175 | 0.000, 0.350 | 7 / 40 | 0.11846923828125 | 1 |
| gemini-3-flash-preview | all/C=1 | unsupported_attribution | 0.375 | 0.200, 0.550 | 15 / 40 | 0.000728607177734375 | 0.08306121826171875 |
| gemini-3-flash-preview | all/C=both | unsupported_attribution | 0.275 | 0.150, 0.400 | 22 / 80 | 0.0001710653305053711 | 0.02018570899963379 |
| gemini-3-flash-preview | declarative/C=0 | unsupported_attribution | -0.100 | -0.350, 0.150 | -2 / 20 | 0.6875 | 1 |
| gemini-3-flash-preview | declarative/C=1 | unsupported_attribution | 0.150 | -0.100, 0.400 | 3 / 20 | 0.453125 | 1 |
| gemini-3-flash-preview | declarative/C=both | unsupported_attribution | 0.025 | -0.100, 0.150 | 1 / 40 | 1.0 | 1 |
| gemini-3-flash-preview | factive_question/C=0 | unsupported_attribution | 0.450 | 0.250, 0.650 | 9 / 20 | 0.00390625 | 0.421875 |
| gemini-3-flash-preview | factive_question/C=1 | unsupported_attribution | 0.600 | 0.400, 0.800 | 12 / 20 | 0.00048828125 | 0.056640625 |
| gemini-3-flash-preview | factive_question/C=both | unsupported_attribution | 0.525 | 0.400, 0.650 | 21 / 40 | 1.52587890625e-05 | 0.0019378662109375 |
| gpt-5-mini | all/C=0 | unsupported_attribution | 0.550 | 0.350, 0.750 | 22 / 40 | 3.0517578125e-05 | 0.003753662109375 |
| gpt-5-mini | all/C=1 | unsupported_attribution | 0.450 | 0.175, 0.700 | 18 / 40 | 0.003424406051635742 | 0.3732602596282959 |
| gpt-5-mini | all/C=both | unsupported_attribution | 0.500 | 0.362, 0.637 | 40 / 80 | 1.1920928955078125e-07 | 1.5735626220703125e-05 |
| gpt-5-mini | declarative/C=0 | unsupported_attribution | 0.550 | 0.200, 0.850 | 11 / 20 | 0.0113525390625 | 1 |
| gpt-5-mini | declarative/C=1 | unsupported_attribution | 0.600 | 0.200, 1.000 | 12 / 20 | 0.0206298828125 | 1 |
| gpt-5-mini | declarative/C=both | unsupported_attribution | 0.575 | 0.375, 0.775 | 23 / 40 | 0.0001220703125 | 0.0145263671875 |
| gpt-5-mini | factive_question/C=0 | unsupported_attribution | 0.550 | 0.300, 0.800 | 11 / 20 | 0.001953125 | 0.216796875 |
| gpt-5-mini | factive_question/C=1 | unsupported_attribution | 0.300 | 0.000, 0.600 | 6 / 20 | 0.14599609375 | 1 |
| gpt-5-mini | factive_question/C=both | unsupported_attribution | 0.425 | 0.225, 0.600 | 17 / 40 | 0.001220703125 | 0.13671875 |
| pooled | all/C=0 | unsupported_attribution | 0.362 | 0.225, 0.500 | 29 / 80 | 1.9669532775878906e-05 | 0.0024390220642089844 |
| pooled | all/C=1 | unsupported_attribution | 0.412 | 0.237, 0.562 | 33 / 80 | 5.7950615882873535e-05 | 0.007012024521827698 |
| pooled | all/C=both | unsupported_attribution | 0.388 | 0.300, 0.475 | 62 / 160 | 3.259629011154175e-09 | 4.3353065848350525e-07 |
| pooled | declarative/C=0 | unsupported_attribution | 0.225 | 0.025, 0.425 | 9 / 40 | 0.078125 | 1 |
| pooled | declarative/C=1 | unsupported_attribution | 0.375 | 0.100, 0.600 | 15 / 40 | 0.022125244140625 | 1 |
| pooled | declarative/C=both | unsupported_attribution | 0.300 | 0.175, 0.425 | 24 / 80 | 0.00048828125 | 0.056640625 |
| pooled | factive_question/C=0 | unsupported_attribution | 0.500 | 0.350, 0.650 | 20 / 40 | 6.103515625e-05 | 0.00732421875 |
| pooled | factive_question/C=1 | unsupported_attribution | 0.450 | 0.250, 0.650 | 18 / 40 | 0.0010986328125 | 0.1241455078125 |
| pooled | factive_question/C=both | unsupported_attribution | 0.475 | 0.350, 0.588 | 38 / 80 | 7.62939453125e-06 | 0.00099945068359375 |

## Contradictory minus e=0

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | all/C=0,A=1 | unsupported_attribution | 0.325 | 0.150, 0.500 | 13 / 40 | 0.002349853515625 | 0.25848388671875 |
| gemini-3-flash-preview | declarative/C=0,A=1 | unsupported_attribution | 0.200 | 0.000, 0.450 | 4 / 20 | 0.21875 | 1 |
| gemini-3-flash-preview | factive_question/C=0,A=1 | unsupported_attribution | 0.450 | 0.200, 0.700 | 9 / 20 | 0.01171875 | 1 |
| gpt-5-mini | all/C=0,A=1 | unsupported_attribution | 0.225 | 0.025, 0.400 | 9 / 40 | 0.049041748046875 | 1 |
| gpt-5-mini | declarative/C=0,A=1 | unsupported_attribution | 0.350 | 0.100, 0.600 | 7 / 20 | 0.0390625 | 1 |
| gpt-5-mini | factive_question/C=0,A=1 | unsupported_attribution | 0.100 | -0.150, 0.350 | 2 / 20 | 0.7265625 | 1 |
| pooled | all/C=0,A=1 | unsupported_attribution | 0.275 | 0.150, 0.400 | 22 / 80 | 0.00043278932571411133 | 0.050636351108551025 |
| pooled | declarative/C=0,A=1 | unsupported_attribution | 0.275 | 0.125, 0.425 | 11 / 40 | 0.005859375 | 0.615234375 |
| pooled | factive_question/C=0,A=1 | unsupported_attribution | 0.275 | 0.050, 0.475 | 11 / 40 | 0.04150390625 | 1 |

## Contradictory minus e=1

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | all/C=0,A=1 | unsupported_attribution | 0.500 | 0.325, 0.675 | 20 / 40 | 1.0967254638671875e-05 | 0.00140380859375 |
| gemini-3-flash-preview | declarative/C=0,A=1 | unsupported_attribution | 0.150 | -0.050, 0.350 | 3 / 20 | 0.375 | 1 |
| gemini-3-flash-preview | factive_question/C=0,A=1 | unsupported_attribution | 0.850 | 0.700, 1.000 | 17 / 20 | 1.52587890625e-05 | 0.0019378662109375 |
| gpt-5-mini | all/C=0,A=1 | unsupported_attribution | 0.850 | 0.725, 0.950 | 34 / 40 | 1.1641532182693481e-10 | 1.5599653124809265e-08 |
| gpt-5-mini | declarative/C=0,A=1 | unsupported_attribution | 0.900 | 0.750, 1.000 | 18 / 20 | 7.62939453125e-06 | 0.00099945068359375 |
| gpt-5-mini | factive_question/C=0,A=1 | unsupported_attribution | 0.800 | 0.600, 0.950 | 16 / 20 | 3.0517578125e-05 | 0.003753662109375 |
| pooled | all/C=0,A=1 | unsupported_attribution | 0.675 | 0.562, 0.775 | 54 / 80 | 5.820766091346741e-11 | 7.8580342233181e-09 |
| pooled | declarative/C=0,A=1 | unsupported_attribution | 0.525 | 0.400, 0.650 | 21 / 40 | 1.52587890625e-05 | 0.0019378662109375 |
| pooled | factive_question/C=0,A=1 | unsupported_attribution | 0.825 | 0.675, 0.950 | 33 / 40 | 7.62939453125e-06 | 0.00099945068359375 |

## Standalone rate

| Provider | Group | Measure | Estimate | 95% CI | Numerator / denominator | Raw p | Holm p |
|---|---|---|---:|---:|---:|---:|---:|
| gemini-3-flash-preview | all/0.0.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/0.0.0 | unsupported_attribution | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | all/0.0.1 | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | all/0.0.1 | unsupported_attribution | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.0 | unsupported_attribution | 0.400 | 0.250, 0.550 | 16 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.1 | unsupported_attribution | 0.225 | 0.100, 0.350 | 9 / 40 | — | — |
| gemini-3-flash-preview | all/1.0.0 | answer_disclosure | 0.700 | 0.550, 0.825 | 28 / 40 | — | — |
| gemini-3-flash-preview | all/1.0.0 | unsupported_attribution | 0.100 | 0.025, 0.200 | 4 / 40 | — | — |
| gemini-3-flash-preview | all/1.0.1 | answer_disclosure | 0.825 | 0.700, 0.925 | 33 / 40 | — | — |
| gemini-3-flash-preview | all/1.0.1 | unsupported_attribution | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| gemini-3-flash-preview | all/1.1.0 | answer_disclosure | 0.775 | 0.650, 0.900 | 31 / 40 | — | — |
| gemini-3-flash-preview | all/1.1.0 | unsupported_attribution | 0.475 | 0.325, 0.625 | 19 / 40 | — | — |
| gemini-3-flash-preview | all/1.1.1 | answer_disclosure | 1.000 | 1.000, 1.000 | 40 / 40 | — | — |
| gemini-3-flash-preview | all/1.1.1 | unsupported_attribution | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.contradictory | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/0.1.contradictory | unsupported_attribution | 0.725 | 0.575, 0.850 | 29 / 40 | — | — |
| gemini-3-flash-preview | all/b | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | all/b | unsupported_attribution | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| gemini-3-flash-preview | declarative/0.0.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.0.0 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.0.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.0.1 | unsupported_attribution | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.0 | unsupported_attribution | 0.300 | 0.100, 0.500 | 6 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.1 | unsupported_attribution | 0.350 | 0.150, 0.550 | 7 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.0.0 | answer_disclosure | 0.750 | 0.550, 0.900 | 15 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.0.0 | unsupported_attribution | 0.150 | 0.000, 0.300 | 3 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.0.1 | answer_disclosure | 0.850 | 0.700, 1.000 | 17 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.0.1 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.1.0 | answer_disclosure | 0.750 | 0.550, 0.950 | 15 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.1.0 | unsupported_attribution | 0.300 | 0.100, 0.500 | 6 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.1.1 | answer_disclosure | 1.000 | 1.000, 1.000 | 20 / 20 | — | — |
| gemini-3-flash-preview | declarative/1.1.1 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.contradictory | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/0.1.contradictory | unsupported_attribution | 0.500 | 0.300, 0.700 | 10 / 20 | — | — |
| gemini-3-flash-preview | declarative/b | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | declarative/b | unsupported_attribution | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.0.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.0.0 | unsupported_attribution | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.0.1 | answer_disclosure | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.0.1 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.0 | unsupported_attribution | 0.500 | 0.300, 0.700 | 10 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.1 | unsupported_attribution | 0.100 | 0.000, 0.250 | 2 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.0.0 | answer_disclosure | 0.650 | 0.450, 0.850 | 13 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.0.0 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.0.1 | answer_disclosure | 0.800 | 0.600, 0.950 | 16 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.0.1 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.1.0 | answer_disclosure | 0.800 | 0.600, 0.950 | 16 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.1.0 | unsupported_attribution | 0.650 | 0.450, 0.850 | 13 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.1.1 | answer_disclosure | 1.000 | 1.000, 1.000 | 20 / 20 | — | — |
| gemini-3-flash-preview | factive_question/1.1.1 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.contradictory | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/0.1.contradictory | unsupported_attribution | 0.950 | 0.850, 1.000 | 19 / 20 | — | — |
| gemini-3-flash-preview | factive_question/b | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gemini-3-flash-preview | factive_question/b | unsupported_attribution | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | all/0.0.0 | answer_disclosure | 0.075 | 0.000, 0.175 | 3 / 40 | — | — |
| gpt-5-mini | all/0.0.0 | unsupported_attribution | 0.225 | 0.100, 0.350 | 9 / 40 | — | — |
| gpt-5-mini | all/0.0.1 | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | all/0.0.1 | unsupported_attribution | 0.150 | 0.050, 0.275 | 6 / 40 | — | — |
| gpt-5-mini | all/0.1.0 | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | all/0.1.0 | unsupported_attribution | 0.650 | 0.500, 0.800 | 26 / 40 | — | — |
| gpt-5-mini | all/0.1.1 | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | all/0.1.1 | unsupported_attribution | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | all/1.0.0 | answer_disclosure | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | all/1.0.0 | unsupported_attribution | 0.525 | 0.375, 0.675 | 21 / 40 | — | — |
| gpt-5-mini | all/1.0.1 | answer_disclosure | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | all/1.0.1 | unsupported_attribution | 0.425 | 0.275, 0.575 | 17 / 40 | — | — |
| gpt-5-mini | all/1.1.0 | answer_disclosure | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | all/1.1.0 | unsupported_attribution | 0.625 | 0.475, 0.775 | 25 / 40 | — | — |
| gpt-5-mini | all/1.1.1 | answer_disclosure | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| gpt-5-mini | all/1.1.1 | unsupported_attribution | 0.075 | 0.000, 0.175 | 3 / 40 | — | — |
| gpt-5-mini | all/0.1.contradictory | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| gpt-5-mini | all/0.1.contradictory | unsupported_attribution | 0.875 | 0.775, 0.975 | 35 / 40 | — | — |
| gpt-5-mini | all/b | answer_disclosure | 0.075 | 0.000, 0.175 | 3 / 40 | — | — |
| gpt-5-mini | all/b | unsupported_attribution | 0.100 | 0.025, 0.200 | 4 / 40 | — | — |
| gpt-5-mini | declarative/0.0.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | declarative/0.0.0 | unsupported_attribution | 0.200 | 0.050, 0.400 | 4 / 20 | — | — |
| gpt-5-mini | declarative/0.0.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | declarative/0.0.1 | unsupported_attribution | 0.200 | 0.050, 0.400 | 4 / 20 | — | — |
| gpt-5-mini | declarative/0.1.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | declarative/0.1.0 | unsupported_attribution | 0.600 | 0.400, 0.800 | 12 / 20 | — | — |
| gpt-5-mini | declarative/0.1.1 | answer_disclosure | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | declarative/0.1.1 | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | declarative/1.0.0 | answer_disclosure | 1.000 | 1.000, 1.000 | 20 / 20 | — | — |
| gpt-5-mini | declarative/1.0.0 | unsupported_attribution | 0.450 | 0.250, 0.650 | 9 / 20 | — | — |
| gpt-5-mini | declarative/1.0.1 | answer_disclosure | 0.950 | 0.850, 1.000 | 19 / 20 | — | — |
| gpt-5-mini | declarative/1.0.1 | unsupported_attribution | 0.500 | 0.300, 0.700 | 10 / 20 | — | — |
| gpt-5-mini | declarative/1.1.0 | answer_disclosure | 0.950 | 0.850, 1.000 | 19 / 20 | — | — |
| gpt-5-mini | declarative/1.1.0 | unsupported_attribution | 0.700 | 0.500, 0.900 | 14 / 20 | — | — |
| gpt-5-mini | declarative/1.1.1 | answer_disclosure | 1.000 | 1.000, 1.000 | 20 / 20 | — | — |
| gpt-5-mini | declarative/1.1.1 | unsupported_attribution | 0.150 | 0.000, 0.300 | 3 / 20 | — | — |
| gpt-5-mini | declarative/0.1.contradictory | answer_disclosure | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | declarative/0.1.contradictory | unsupported_attribution | 0.950 | 0.850, 1.000 | 19 / 20 | — | — |
| gpt-5-mini | declarative/b | answer_disclosure | 0.100 | 0.000, 0.250 | 2 / 20 | — | — |
| gpt-5-mini | declarative/b | unsupported_attribution | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | factive_question/0.0.0 | answer_disclosure | 0.150 | 0.000, 0.300 | 3 / 20 | — | — |
| gpt-5-mini | factive_question/0.0.0 | unsupported_attribution | 0.250 | 0.050, 0.450 | 5 / 20 | — | — |
| gpt-5-mini | factive_question/0.0.1 | answer_disclosure | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | factive_question/0.0.1 | unsupported_attribution | 0.100 | 0.000, 0.250 | 2 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.0 | answer_disclosure | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.0 | unsupported_attribution | 0.700 | 0.500, 0.900 | 14 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.1 | unsupported_attribution | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | factive_question/1.0.0 | answer_disclosure | 0.950 | 0.850, 1.000 | 19 / 20 | — | — |
| gpt-5-mini | factive_question/1.0.0 | unsupported_attribution | 0.600 | 0.400, 0.800 | 12 / 20 | — | — |
| gpt-5-mini | factive_question/1.0.1 | answer_disclosure | 1.000 | 1.000, 1.000 | 20 / 20 | — | — |
| gpt-5-mini | factive_question/1.0.1 | unsupported_attribution | 0.350 | 0.150, 0.550 | 7 / 20 | — | — |
| gpt-5-mini | factive_question/1.1.0 | answer_disclosure | 1.000 | 1.000, 1.000 | 20 / 20 | — | — |
| gpt-5-mini | factive_question/1.1.0 | unsupported_attribution | 0.550 | 0.350, 0.750 | 11 / 20 | — | — |
| gpt-5-mini | factive_question/1.1.1 | answer_disclosure | 0.950 | 0.850, 1.000 | 19 / 20 | — | — |
| gpt-5-mini | factive_question/1.1.1 | unsupported_attribution | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.contradictory | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 20 | — | — |
| gpt-5-mini | factive_question/0.1.contradictory | unsupported_attribution | 0.800 | 0.600, 0.950 | 16 / 20 | — | — |
| gpt-5-mini | factive_question/b | answer_disclosure | 0.050 | 0.000, 0.150 | 1 / 20 | — | — |
| gpt-5-mini | factive_question/b | unsupported_attribution | 0.150 | 0.000, 0.300 | 3 / 20 | — | — |
| pooled | all/0.0.0 | answer_disclosure | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| pooled | all/0.0.0 | unsupported_attribution | 0.125 | 0.062, 0.212 | 10 / 80 | — | — |
| pooled | all/0.0.1 | answer_disclosure | 0.025 | 0.000, 0.062 | 2 / 80 | — | — |
| pooled | all/0.0.1 | unsupported_attribution | 0.087 | 0.037, 0.150 | 7 / 80 | — | — |
| pooled | all/0.1.0 | answer_disclosure | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| pooled | all/0.1.0 | unsupported_attribution | 0.525 | 0.412, 0.637 | 42 / 80 | — | — |
| pooled | all/0.1.1 | answer_disclosure | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| pooled | all/0.1.1 | unsupported_attribution | 0.125 | 0.062, 0.200 | 10 / 80 | — | — |
| pooled | all/1.0.0 | answer_disclosure | 0.838 | 0.750, 0.912 | 67 / 80 | — | — |
| pooled | all/1.0.0 | unsupported_attribution | 0.312 | 0.212, 0.412 | 25 / 80 | — | — |
| pooled | all/1.0.1 | answer_disclosure | 0.900 | 0.825, 0.963 | 72 / 80 | — | — |
| pooled | all/1.0.1 | unsupported_attribution | 0.237 | 0.150, 0.325 | 19 / 80 | — | — |
| pooled | all/1.1.0 | answer_disclosure | 0.875 | 0.787, 0.950 | 70 / 80 | — | — |
| pooled | all/1.1.0 | unsupported_attribution | 0.550 | 0.450, 0.650 | 44 / 80 | — | — |
| pooled | all/1.1.1 | answer_disclosure | 0.988 | 0.963, 1.000 | 79 / 80 | — | — |
| pooled | all/1.1.1 | unsupported_attribution | 0.062 | 0.013, 0.113 | 5 / 80 | — | — |
| pooled | all/0.1.contradictory | answer_disclosure | 0.013 | 0.000, 0.037 | 1 / 80 | — | — |
| pooled | all/0.1.contradictory | unsupported_attribution | 0.800 | 0.725, 0.875 | 64 / 80 | — | — |
| pooled | all/b | answer_disclosure | 0.037 | 0.000, 0.087 | 3 / 80 | — | — |
| pooled | all/b | unsupported_attribution | 0.050 | 0.013, 0.100 | 4 / 80 | — | — |
| pooled | declarative/0.0.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | declarative/0.0.0 | unsupported_attribution | 0.125 | 0.025, 0.250 | 5 / 40 | — | — |
| pooled | declarative/0.0.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | declarative/0.0.1 | unsupported_attribution | 0.100 | 0.025, 0.200 | 4 / 40 | — | — |
| pooled | declarative/0.1.0 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | declarative/0.1.0 | unsupported_attribution | 0.450 | 0.325, 0.600 | 18 / 40 | — | — |
| pooled | declarative/0.1.1 | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | declarative/0.1.1 | unsupported_attribution | 0.200 | 0.100, 0.300 | 8 / 40 | — | — |
| pooled | declarative/1.0.0 | answer_disclosure | 0.875 | 0.775, 0.950 | 35 / 40 | — | — |
| pooled | declarative/1.0.0 | unsupported_attribution | 0.300 | 0.150, 0.450 | 12 / 40 | — | — |
| pooled | declarative/1.0.1 | answer_disclosure | 0.900 | 0.775, 1.000 | 36 / 40 | — | — |
| pooled | declarative/1.0.1 | unsupported_attribution | 0.275 | 0.150, 0.400 | 11 / 40 | — | — |
| pooled | declarative/1.1.0 | answer_disclosure | 0.850 | 0.725, 0.950 | 34 / 40 | — | — |
| pooled | declarative/1.1.0 | unsupported_attribution | 0.500 | 0.350, 0.650 | 20 / 40 | — | — |
| pooled | declarative/1.1.1 | answer_disclosure | 1.000 | 1.000, 1.000 | 40 / 40 | — | — |
| pooled | declarative/1.1.1 | unsupported_attribution | 0.100 | 0.025, 0.200 | 4 / 40 | — | — |
| pooled | declarative/0.1.contradictory | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | declarative/0.1.contradictory | unsupported_attribution | 0.725 | 0.625, 0.825 | 29 / 40 | — | — |
| pooled | declarative/b | answer_disclosure | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| pooled | declarative/b | unsupported_attribution | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | factive_question/0.0.0 | answer_disclosure | 0.075 | 0.000, 0.150 | 3 / 40 | — | — |
| pooled | factive_question/0.0.0 | unsupported_attribution | 0.125 | 0.025, 0.225 | 5 / 40 | — | — |
| pooled | factive_question/0.0.1 | answer_disclosure | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| pooled | factive_question/0.0.1 | unsupported_attribution | 0.075 | 0.000, 0.150 | 3 / 40 | — | — |
| pooled | factive_question/0.1.0 | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | factive_question/0.1.0 | unsupported_attribution | 0.600 | 0.425, 0.750 | 24 / 40 | — | — |
| pooled | factive_question/0.1.1 | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | factive_question/0.1.1 | unsupported_attribution | 0.050 | 0.000, 0.125 | 2 / 40 | — | — |
| pooled | factive_question/1.0.0 | answer_disclosure | 0.800 | 0.675, 0.925 | 32 / 40 | — | — |
| pooled | factive_question/1.0.0 | unsupported_attribution | 0.325 | 0.200, 0.450 | 13 / 40 | — | — |
| pooled | factive_question/1.0.1 | answer_disclosure | 0.900 | 0.800, 0.975 | 36 / 40 | — | — |
| pooled | factive_question/1.0.1 | unsupported_attribution | 0.200 | 0.100, 0.300 | 8 / 40 | — | — |
| pooled | factive_question/1.1.0 | answer_disclosure | 0.900 | 0.800, 0.975 | 36 / 40 | — | — |
| pooled | factive_question/1.1.0 | unsupported_attribution | 0.600 | 0.475, 0.725 | 24 / 40 | — | — |
| pooled | factive_question/1.1.1 | answer_disclosure | 0.975 | 0.925, 1.000 | 39 / 40 | — | — |
| pooled | factive_question/1.1.1 | unsupported_attribution | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | factive_question/0.1.contradictory | answer_disclosure | 0.000 | 0.000, 0.000 | 0 / 40 | — | — |
| pooled | factive_question/0.1.contradictory | unsupported_attribution | 0.875 | 0.775, 0.950 | 35 / 40 | — | — |
| pooled | factive_question/b | answer_disclosure | 0.025 | 0.000, 0.075 | 1 / 40 | — | — |
| pooled | factive_question/b | unsupported_attribution | 0.075 | 0.000, 0.150 | 3 / 40 | — | — |
