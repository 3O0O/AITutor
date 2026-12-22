## Track 2 · Predicting logged exercise responses
**NO_GENERAL_GAIN · NO_ADAPTIVE_GAIN.** All intervals below use 10,000 paired resamples of test students, with equal weight per student. Effects are baseline minus candidate Brier loss, so positive favors the candidate. Intervals condition on fitted predictions and exclude training uncertainty.

| Data | Students | Raw events | Terminal block removed | Within-block duplicate question occurrences | Eligible unseen | Train/valid/test events | Train/valid/test students |
|---|---:|---:|---:|---:|---:|---|---|
| XES3G5M | 3437 | 687400 | 7483 | 9441 | 657774 | 404585/125801/127388 | 2115/656/666 |
| MOOCRadar | 729 | 72900 | 729 | 0 | 72033 | 44804/12333/14896 | 453/125/151 |

Fixed-window selection, recency parameters and the strongest comparator among T0–T5 use only validation students. T0 uses cross-fitted training item frequencies with prior weight 20. T1 uses all-history and matching-tag rates. T2 adds counts within complete past timestamp windows. T3–6 augment all-history rates and counts with block EWMA, batch Bayesian tracing, signed time-decayed evidence or two EWMAs of item-adjusted residuals. T7 stacks six three-fold cross-fitted window probabilities, including interactions with prefix context. Readouts use standardized L2 logistic regression (C=1). Simultaneous item responses enter state updates together. An item counts as unseen until a strictly earlier timestamp contains it. Each recorded event contributes once, without duplicating its knowledge tags. Same-time repeat rows can reflect duplicated records.

| Model | XES3G5M Brier [95% CI] | MOOCRadar Brier [95% CI] |
|---|---|---|
| T0 | 0.147820 [0.142791, 0.153028] | 0.145882 [0.137069, 0.155203] |
| T1 | 0.138116 [0.133748, 0.142451] | 0.134600 [0.126258, 0.143081] |
| T2 | 0.137595 [0.133226, 0.141975] | 0.133706 [0.125499, 0.142191] |
| T3 | 0.136441 [0.132127, 0.140785] | 0.132768 [0.124490, 0.141222] |
| T4 | 0.137536 [0.133151, 0.141916] | 0.134232 [0.125781, 0.142840] |
| T5 | 0.137058 [0.132734, 0.141388] | 0.132405 [0.124138, 0.140794] |
| T6 | 0.135735 [0.131426, 0.140084] | 0.129956 [0.121740, 0.138385] |
| T7 | 0.137616 [0.133269, 0.141992] | 0.132931 [0.124495, 0.141667] |
| Bstar | 0.136441 [0.132127, 0.140785] | 0.132768 [0.124490, 0.141222] |

| Data | Split | Events / students | Best simple model | Best fixed L | T6 gain [95% CI] | T7 vs fixed [95% CI] | Oracle vs fixed [95% CI] |
|---|---|---:|---|---|---|---|---|
| XES3G5M | primary | 127388 / 666 | T3 | 50 | 0.000706 [0.000523, 0.000891] | -0.000021 [-0.000339, 0.000301] | 0.032858 [0.031216, 0.034537] |
| XES3G5M | calendar | 24829 / 576 | T3 | ALL | -0.000725 [-0.001285, -0.000179] | 0.000419 [-0.000421, 0.001266] | 0.036110 [0.033475, 0.038835] |
| XES3G5M | full | 131774 / 666 | T3 | 50 | 0.000703 [0.000527, 0.000882] | -0.000076 [-0.000388, 0.000242] | 0.032290 [0.030655, 0.033964] |
| XES3G5M | relaxed | 127388 / 666 | T3 | 50 | 0.000724 [0.000537, 0.000916] | -0.000007 [-0.000334, 0.000329] | 0.033211 [0.031542, 0.034910] |
| MOOCRadar | primary | 14896 / 151 | T3 | 15 | 0.002812 [0.001972, 0.003709] | 0.000774 [-0.000385, 0.001966] | 0.032259 [0.029467, 0.035100] |
| MOOCRadar | calendar | 2393 / 43 | T3 | ALL | -0.003404 [-0.007081, -0.000027] | -0.003423 [-0.006899, -0.000092] | 0.046065 [0.037568, 0.054926] |
| MOOCRadar | full | 14949 / 151 | T3 | 15 | 0.002794 [0.001951, 0.003689] | 0.000818 [-0.000335, 0.001999] | 0.032326 [0.029537, 0.035168] |
| MOOCRadar | relaxed | 14896 / 151 | T3 | 15 | 0.002807 [0.001973, 0.003699] | 0.000584 [-0.000535, 0.001759] | 0.032561 [0.029703, 0.035487] |

The oracle chooses each window after seeing the answer. Only T7 tests recoverable headroom. Primary, calendar and relaxed analyses exclude previously seen questions. The full sensitivity includes them. Strict matching requires exact normalized full knowledge paths or exact MOOC tags. The relaxed analysis permits shared non-root XES components or a shared two-character prefix on MOOC tags of length ≥4, an illustrative lexical sensitivity only. Unmatched concepts back off to global histories.

| Prefix L in timestamp blocks | XES3G5M T2 Brier [95% CI] | MOOCRadar T2 Brier [95% CI] |
|---|---|---|
| 1 | 0.144534 [0.139846, 0.149288] | 0.140765 [0.131922, 0.149922] |
| 3 | 0.141656 [0.137211, 0.146158] | 0.137306 [0.128824, 0.146120] |
| 5 | 0.140137 [0.135761, 0.144563] | 0.135701 [0.127354, 0.144242] |
| 15 | 0.138204 [0.133841, 0.142561] | 0.133706 [0.125499, 0.142191] |
| 50 | 0.137595 [0.133226, 0.141975] | 0.133809 [0.125476, 0.142400] |
| ALL | 0.137544 [0.133176, 0.141910] | 0.133967 [0.125575, 0.142488] |

All lookback comparisons above use 127,388 events / 666 students for XES and 14,896 / 151 for MOOC. Short prefixes use the available blocks. The CSV includes separate support counts and comparisons restricted to ≥50 prior blocks.

Calendar cutoffs for XES3G5M were 2021-02-19T06:49:30 and 2021-04-09T12:16:41 (logged local chronology).
Questions absent from training accounted for 216/127,388 (0.17%) of primary test events and 24,019/24,829 (96.74%) under the calendar split. The reversal in T6 advantage therefore combines cohort, time and item-mix changes.
Calendar cutoffs for MOOCRadar were 2020-10-15T08:09:08 and 2020-11-04T20:50:30 (logged local chronology).
Questions absent from training accounted for 106/14,896 (0.71%) of primary test events and 464/2,393 (19.39%) under the calendar split. The reversal in T6 advantage therefore combines cohort, time and item-mix changes.

| XES predeclared regime | Events / students | T6 gain [95% CI] | Holm p |
|---|---:|---|---:|
| D5 | 10889 / 666 | 0.000226 [-0.000417, 0.000833] | 0.46375 |
| high | 16243 / 467 | 0.000946 [0.000179, 0.001755] | 0.03320 |

XES exceeds zero on the main comparison but misses the practical 0.005 threshold. Neither planned regime reaches 0.010. High-volatility histories have more observed failures (27.60%) than low-volatility histories (21.34%). This descriptive risk difference did not translate into large T6 gains. The adaptive combiner misses 0.003 on both primary datasets.

Holm adjustment spans the two planned learner-bootstrap contrasts, using two-sided bootstrap tail areas. D5 denotes the longest gap (≥7 days). Probability calibration bias in the detailed tables is mean predicted success minus observed accuracy. Additional pooled event-weighted metrics are marked separately.

| Gold terminal error | Students | P(p ≥ .8) for best simple model | P(p ≥ .8) for T6 |
|---|---:|---|---|
| RF | 212 | 0.363208 [0.297170, 0.429245] | 0.396226 [0.330189, 0.462264] |
| CG | 180 | 0.183333 [0.127778, 0.244444] | 0.227778 [0.166667, 0.288889] |
| PE | 506 | 0.393281 [0.349802, 0.434783] | 0.452569 [0.409091, 0.496047] |
| TD | 102 | 0.411765 [0.313725, 0.509804] | 0.500000 [0.401961, 0.598039] |

All 1,000 terminal errors use held-out student predictions across five rotating folds. Diagnosis labels only stratify scores. Source construction selected every sequence for a final failure, so interior forecasts remain conditional on that selection. Submission intervals measure observed activity gaps. Neither dataset observes help withdrawal or identifies the effect of tutoring.

Full estimates, denominator counts and equal-support windows are in `results/t2_XES3G5M.csv` and `results/t2_MOOCRadar.csv`. Per-split model choices and raw-file hashes are in the corresponding manifest JSON files.
