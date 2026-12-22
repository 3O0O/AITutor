# TS-Diag-Gate v1.0 | Evidence after a successful retry

**Decision for this run — do not scale the proposed assistance-aware dual-timescale predictor.** A successful retry left 119 failures among 484 Quant posttest opportunities. The selected comparator outperformed M2 on average. The paired upper confidence limit on improvement was 0.001224, far below the locked 0.010 threshold. This screen does not resolve whether actual randomized withdrawal of help changes learning.

The CPU suite passed its software and data checks. Human Gate 0 remains **PENDING HUMAN AUDIT**. The automatic decision is **KILL TS CLAIM**. No NARROW, PIVOT, policy PASS or conditional GO was earned. The conclusion is specific to these observed help proxies, prefixes, targets and readouts.

| Checkpoint | Result | Consequence |
|---|---|---|
| Gate 0 automated | 4/4 volume floors met | The verification and coverage tests below still apply |
| Gate 0 independent review | No human scores entered | Do not certify the semantic alignment or provenance proxy |
| Gate 1 | FAIL at first comparison | The A2 test was never unlocked. All further contrasts are descriptive |
| Gate 1 G2 / later evidence | No NARROW or PIVOT | Neither the prespecified subgroup nor observed updates establish an advantage |
| Gate 2 | FAIL | Divergence from the ledger and equal-coverage improvements fall short |
| Track 2 | NO_GENERAL_GAIN / NO_ADAPTIVE_GAIN | Insufficient generalizable gain from longer or adaptive windows |
| Frontier control | SKIP_HTTP | No student requests, no frontier comparison |

## Freeze and inference

Frozen Tue Dec 22 09:04:01 UTC 2026. Protocol SHA-256 `6b9f8717b31d47da21a02b30aaf590f8b205ee7e7d509a46a2ced80cb2517f1e`. StudentBench Git commit `304c8d63c726e72b60510bba3a44454fc0726721`. [Protocol](PROTOCOL.md) · [configuration](config.yaml) · [input manifests](audit/data_manifest.json) · [test transcript](logs/tests.log). This is a prespecified reanalysis of previously explored public releases.

For StudentBench, n counts eligible concept anchors and N counts anonymous within-section session IDs. The [pinned README](https://huggingface.co/datasets/handshake-ai-research/studentbench/blob/304c8d63c726e72b60510bba3a44454fc0726721/README.md) disallows inferring person links from task numbers. Quant and Verbal never share fitted parameters or statistics. Five folds isolate these IDs, with three training folds and one validation fold per test fold. Person-level isolation across sessions cannot be verified. Repeated opportunities within each key remain together in all 10,000 paired percentile bootstrap draws. Estimates average within key first, then across keys. Matched fade budgets and transition cell counts use opportunities. Intervals condition on the fitted out-of-fold predictions. Rows with fewer than 30 clusters are descriptive only. Brier gains are loss of the comparator minus loss of the candidate.

## Gate 0 | What the logs support

| Measure | Quant | Verbal |
|---|---|---|
| key.ok | 29773/31164 (95.54%) | 28616/33392 (85.70%) |
| mechanically_broken | 204/30488 (0.67%) | 1019/29635 (3.44%) |
| single_canonical_evidence | 1444/5544 (26.05%) | 323/3756 (8.60%) |
| R.pre_first_tutor | 1661/2486 (66.81%) | 1220/2144 (56.90%) |
| R.cue | 262/2486 (10.54%) | 49/2144 (2.29%) |
| R.student_first_repeat | 14/2486 (0.56%) | 1/2144 (0.05%) |
| R.ambiguous | 380/2486 (15.29%) | 257/2144 (11.99%) |
| H1a.new_ai | 704/1979 (35.57%) | 534/1802 (29.63%) |
| H1a.new_chat | 674/1979 (34.06%) | 486/1802 (26.97%) |
| H1a.cross | 230/1979 (11.62%) | 166/1802 (9.21%) |

The original 513/335/126 Quant alignment was reproduced. The stricter pipeline retains 484/321/119 including one skipped formal posttest counted as a failure. All 27 pre/post pairs match on bank metadata in each subject. Practice linkage still depends on the lesson plan. Five focal prompts were identical to the pretest prompt. None matched the paired posttest at the lexical threshold. The analytic indices and exclusions are documented in [extraction notes](audit/sb_methods.md) and [flow counts](audit/cohort_flow.csv).

Only one Quant H2 anchor lacked a recorded tutor message on the focal practice. This leaves almost no unassisted contrast. The 60 independent-session blind entries therefore comprise G0/G1/G2/G3 counts of 1/25/19/15. GX was excluded from the review strata. Two graphics are included separately. [Reviewer guidance](audit/gate0_review.md) · [blind packet](audit/gate0_blind60.csv) · [blank forms](audit/gate0_annotation_template.csv). Keep the separate owner-only linkage file out of review. No invented ratings or agreement. The floors are 48/60 valid and aligned, 45/60 source identifiable, and κ ≥ 0.60.

Automatic Quant counts versus floors were 321/250 session keys, 119/75 failures, 268/100 order-distinguishable prefixes and 1,102/100 new attempts without detected new-item aid. Exactly 35 of the 1,102 had no tutor message at all after recovery and before the next submission. They represent 28 sessions. This strict sensitivity cannot support a stable withdrawal inference.

The [field dictionary](https://huggingface.co/datasets/handshake-ai-research/studentbench/blob/304c8d63c726e72b60510bba3a44454fc0726721/field_dictionary.csv) specifies trajectory_position as the causal sequence. In 287 of 484 Quant H2 prefixes a later tutor response had an earlier elapsed timestamp. Sorting by that clock risks exposing the response to the predictor. The separate [clock audit](audit/sb_time_audit.json) found zero later-timestamped model inputs at all five landmarks in both subjects.

## Curve 1 | How much history is available?

| Max L | Support n/N | Mean used | B3 | EWMA | M2 | A2 |
|---|---|---|---|---|---|---|
| 1 | 484/321 | 1.00 | 0.188642 [0.166602, 0.211214] | 0.188642 [0.166602, 0.211214] | 0.188686 [0.166659, 0.211352] | 0.188706 [0.166667, 0.211430] |
| 2 | 484/321 | 2.00 | 0.189600 [0.167476, 0.212483] | 0.189600 [0.167476, 0.212483] | 0.189951 [0.167744, 0.212912] | 0.190407 [0.168287, 0.213549] |
| 3 | 321/245 | 2.68 | 0.192849 [0.170144, 0.216406] | 0.192907 [0.170192, 0.216471] | 0.193171 [0.170514, 0.216661] | 0.194164 [0.171231, 0.218115] |
| 5 | 108/95 | 3.30 | 0.190998 [0.168554, 0.214075] | 0.191083 [0.168652, 0.214115] | 0.193343 [0.170829, 0.216825] | 0.198108 [0.175177, 0.222135] |
| 10 | 6/5 | 3.56 | 0.188412 [0.166219, 0.211227] | 0.188468 [0.166266, 0.211288] | 0.188793 [0.166568, 0.211620] | 0.193958 [0.171173, 0.217458] |
| ALL | 484/321 | 3.58 | 0.188085 [0.165870, 0.210828] | 0.188146 [0.165973, 0.210937] | 0.188431 [0.166190, 0.211203] | 0.192651 [0.169972, 0.216219] |

Each column scores the same 484 anchors. Only six have ten or more blocks, from five sessions. On the entire cohort, ALL improves over L=1 by 0.000255 [−0.005980, 0.006705]. No conclusion about genuinely long conversations follows from this flat curve. [Matched comparisons](results/lookback_paired.csv).

## Curve 2 | Prediction landmarks and subsequent failure

| Subject | Cohort | n/N | Observed failure % | Bstar Brier | M2 Brier | M2 p≥.8 % | Failures among p≥.8 % | Called n/N |
|---|---|---|---|---|---|---|---|---|
| quant | horizon H0 | 2779/1016 | 35.57 [33.53, 37.72] | 0.222365 [0.215681, 0.229170] | 0.222422 [0.215822, 0.229119] | 3.94 [3.01, 4.97] | 25.46 [16.55, 34.82] | 94/73 |
| quant | horizon H1a | 1979/889 | 36.68 [34.23, 39.23] | 0.226725 [0.219608, 0.233922] | 0.226259 [0.218898, 0.233895] | 3.59 [2.47, 4.83] | 16.67 [6.41, 28.21] | 47/39 |
| quant | horizon H1b | 1102/600 | 42.20 [38.77, 45.64] | 0.238034 [0.229586, 0.246745] | 0.234736 [0.225759, 0.243897] | 4.55 [3.07, 6.20] | 29.17 [15.28, 43.06] | 42/36 |
| quant | horizon H2 | 484/321 | 24.84 [20.53, 29.15] | 0.183649 [0.161919, 0.206020] | 0.188431 [0.166190, 0.211203] | 38.06 [33.18, 42.99] | 20.49 [14.58, 26.74] | 186/144 |
| quant | sensitivity strict_clean | 35/28 | 32.14 [16.07, 50.00] | 0.238932 [0.198831, 0.280981] | 0.235716 [0.178331, 0.298879] | 14.29 [3.57, 26.79] | 30.00 [0.00, 70.00] | 6/5 |
| quant | sensitivity attempted_post | 483/320 | 24.61 [20.39, 28.96] | 0.183056 [0.161391, 0.205687] | 0.187848 [0.165620, 0.211198] | 38.18 [33.28, 43.13] | 20.49 [14.58, 26.74] | 186/144 |
| quant | matched H1a | 227/175 | 31.05 [24.95, 37.33] | 0.212334 [0.187008, 0.238255] | 0.212043 [0.186397, 0.238466] | 12.00 [7.43, 17.14] | 18.18 [4.55, 36.36] | 25/22 |
| quant | matched H1b | 227/175 | 31.05 [24.95, 37.33] | 0.214968 [0.192518, 0.237258] | 0.216672 [0.193272, 0.240401] | 13.90 [9.14, 19.14] | 29.63 [14.81, 46.30] | 32/27 |
| quant | matched H2 | 227/175 | 21.05 [15.52, 26.76] | 0.166506 [0.136882, 0.198043] | 0.172762 [0.142790, 0.203863] | 40.95 [33.90, 47.90] | 18.18 [10.39, 26.62] | 90/77 |
| verbal | horizon H0 | 2199/867 | 31.46 [29.22, 33.69] | 0.218269 [0.210147, 0.226400] | 0.216044 [0.207831, 0.224329] | 4.19 [3.13, 5.31] | 24.76 [15.24, 34.76] | 75/70 |
| verbal | horizon H1a | 1802/805 | 33.26 [30.85, 35.76] | 0.223073 [0.214305, 0.232202] | 0.222611 [0.213741, 0.231610] | 3.93 [2.77, 5.22] | 23.86 [13.64, 36.36] | 56/44 |
| verbal | horizon H1b | 1131/589 | 34.61 [31.50, 37.84] | 0.227535 [0.216169, 0.239122] | 0.228035 [0.216843, 0.239382] | 3.75 [2.43, 5.22] | 25.00 [12.50, 40.62] | 36/32 |
| verbal | horizon H2 | 113/100 | 41.50 [32.17, 50.83] | 0.279625 [0.234266, 0.327268] | 0.280309 [0.232090, 0.330886] | 16.00 [9.50, 23.50] | 35.29 [11.76, 58.82] | 17/17 |
| verbal | sensitivity strict_clean | 51/38 | 25.00 [13.60, 37.28] | 0.185587 [0.140380, 0.236128] | 0.196535 [0.153426, 0.245588] | 13.60 [4.39, 24.12] | 14.29 [0.00, 42.86] | 7/7 |
| verbal | sensitivity attempted_post | 113/100 | 41.50 [32.17, 50.83] | 0.279625 [0.234266, 0.327268] | 0.280309 [0.232090, 0.330886] | 16.00 [9.50, 23.50] | 35.29 [11.76, 58.82] | 17/17 |
| verbal | matched H1a | 75/66 | 23.99 [14.14, 34.34] | 0.184351 [0.134710, 0.237374] | 0.191286 [0.141141, 0.243839] | 17.17 [9.09, 26.77] | 25.00 [0.00, 50.00] | 15/12 |
| verbal | matched H1b | 75/66 | 23.99 [14.14, 34.34] | 0.188869 [0.138069, 0.243327] | 0.190365 [0.139858, 0.243012] | 18.94 [10.59, 28.79] | 15.38 [0.00, 38.46] | 16/13 |
| verbal | matched H2 | 75/66 | 43.94 [32.58, 55.56] | 0.265715 [0.211565, 0.326401] | 0.259819 [0.205263, 0.320374] | 10.61 [3.79, 18.18] | 25.00 [0.00, 62.50] | 8/8 |

H0 forecasts the next same-item retry at first error. H1a, H1b and H2 use only history through first recovery. H1a and H1b share the same next-item outcome by construction on matched rows, although models are refit on different training cohorts. H2 is the paired formal test within the same session. Differences across unmatched horizons cannot identify forgetting. The observed post-recovery failure rate is also the error of calling every recovered learner proficient. Rates weight sessions equally, so 119/484 (24.59% per opportunity) corresponds to 24.84% per session.

| Subject | Paired n/N | Brier at R | Brier at V | R minus V [95% CI] |
|---|---|---|---|---|
| quant | 227/175 | 0.171629 [0.140045, 0.204639] | 0.171191 [0.139537, 0.204494] | 0.000438 [-0.004577, 0.005628] |
| verbal | 75/66 | 0.239012 [0.193578, 0.289244] | 0.259838 [0.208379, 0.315623] | -0.020825 [-0.055849, 0.013045] |

R and V models use identical paired training and test anchors for this comparison. V observes the new first response. The decision to offer another problem was not randomized. Using the complete R training cohort as a sensitivity gives 0.001571 [-0.009629, 0.013172] on the same Quant test anchors.

## Curve 3 | Where does M2 help?

| Quant H2 | n/N | Observed failure % | Bstar Brier | M2 Brier | Gain |
|---|---|---|---|---|---|
| G0 | 1/1 | 100.00 [100.00, 100.00] | 0.826706 [0.826706, 0.826706] | 0.886213 [0.886213, 0.886213] | -0.059507 descriptive |
| G1 | 283/221 | 23.60 [18.40, 29.03] | 0.176136 [0.148906, 0.204403] | 0.180820 [0.153791, 0.209155] | -0.004685 [-0.010706, 0.001205] |
| G2 | 93/82 | 26.63 [17.48, 36.18] | 0.200360 [0.153222, 0.251097] | 0.201011 [0.156719, 0.248446] | -0.000650 [-0.014029, 0.012530] |
| G3 | 35/32 | 21.88 [9.38, 37.50] | 0.153030 [0.090352, 0.222903] | 0.179023 [0.094087, 0.272945] | -0.025994 [-0.067976, 0.006987] |
| GX | 72/63 | 27.78 [17.46, 38.89] | 0.193301 [0.140162, 0.251141] | 0.200590 [0.148428, 0.257632] | -0.007289 [-0.022868, 0.008236] |
| short | 163/135 | 25.43 [18.76, 32.59] | 0.190582 [0.157227, 0.226522] | 0.194090 [0.161412, 0.228781] | -0.003508 [-0.014051, 0.006414] |
| stable | 98/89 | 25.28 [16.85, 34.83] | 0.197756 [0.148991, 0.250925] | 0.197063 [0.148990, 0.249556] | 0.000693 [-0.009768, 0.011631] |
| moderate | 212/172 | 25.78 [19.67, 32.17] | 0.179040 [0.148092, 0.211514] | 0.189346 [0.157831, 0.222088] | -0.010307 [-0.018991, -0.001961] |
| volatile | 11/11 | 9.09 [0.00, 27.27] | 0.107926 [0.061603, 0.164319] | 0.071315 [0.028212, 0.130713] | 0.036611 descriptive |

G0 and G1 have two attempts without an explicit cue, respectively without or with tutor messages. G2 has at least three submissions and no explicit cue. G3 contains an explicit cue. GX flags uncertain attribution. Volatility is the mean absolute change in the three-level proxy. Only 11 sessions occupy the apparently favorable high-volatility bucket. This bucket cannot qualify for NARROW. A one-session bootstrap can be degenerate and carries no inferential weight.

## Gate 1 | Testing sequential evidence

Only Quant H2 is primary. Bstar and Bstatic are validation choices made independently for each fold. Bstar selected B7, B2, B1, B1 and B1 respectively. B5 is a ledger heuristic. M2 is a deterministic state recurrence with a logistic readout. Its slow evidence and recent assistance state are behavioral summaries. The cohort does not establish separate latent mechanisms.

| Quant H2 | Brier [95% CI] | Gain over comparator [95% CI] | Log loss | Error % | AUROC | ECE | FMR % | p≥.8 n/N |
|---|---|---|---|---|---|---|---|---|
| B0 | 0.187765 [0.165702, 0.209846] | -0.000666 [-0.011483, 0.010424] | 0.563445 | 24.84 | 0.4521 | 0.0021 | — | 0/0 |
| B1 | 0.181787 [0.160186, 0.204002] | -0.006644 [-0.013469, -0.000093] | 0.551042 | 24.53 | 0.5995 | 0.0390 | 19.00 | 197/136 |
| B2 | 0.183461 [0.161674, 0.205979] | -0.004970 [-0.011664, 0.001432] | 0.555663 | 25.00 | 0.5903 | 0.0401 | 19.35 | 189/143 |
| B3 | 0.188085 [0.165870, 0.210828] | -0.000347 [-0.000607, -0.000103] | 0.563863 | 26.14 | 0.5843 | 0.0640 | 20.49 | 186/144 |
| B4 | 0.215279 [0.190320, 0.241045] | 0.026847 [0.014815, 0.038908] | 0.636811 | 31.83 | 0.5148 | 0.1396 | 25.67 | 232/173 |
| B5 | 0.189116 [0.166961, 0.212183] | 0.000685 [-0.002591, 0.004045] | 0.567116 | 25.42 | 0.5925 | 0.0700 | 20.55 | 184/146 |
| B6 | 0.188146 [0.165973, 0.210937] | -0.000286 [-0.000547, -0.000045] | 0.564007 | 26.14 | 0.5839 | 0.0640 | 20.49 | 186/144 |
| B7 | 0.188293 [0.166165, 0.210973] | -0.000138 [-0.000581, 0.000316] | 0.564028 | 25.83 | 0.5837 | 0.0637 | 20.63 | 185/143 |
| M0 | 0.188739 [0.166572, 0.211508] | 0.000308 [-0.000162, 0.000779] | 0.565519 | 26.14 | 0.5806 | 0.0656 | 20.49 | 185/144 |
| M1 | 0.188455 [0.166271, 0.211203] | 0.000023 [-0.000136, 0.000184] | 0.564668 | 26.14 | 0.5833 | 0.0643 | 20.63 | 185/143 |
| M2 | 0.188431 [0.166190, 0.211203] | reference | 0.564560 | 26.14 | 0.5828 | 0.0633 | 20.49 | 186/144 |
| A1 | 0.190563 [0.168084, 0.214042] | 0.002131 [-0.000813, 0.005316] | 0.573265 | 26.40 | 0.5822 | 0.0690 | 20.14 | 183/144 |
| A2 | 0.192651 [0.169972, 0.216219] | 0.004220 [0.000625, 0.007996] | 0.580259 | 27.02 | 0.5734 | 0.0641 | 19.44 | 177/138 |
| Bstar | 0.183649 [0.161919, 0.206020] | -0.004783 [-0.011154, 0.001224] | 0.555174 | 24.69 | 0.5940 | 0.0505 | 20.09 | 203/141 |
| Bstatic | 0.183626 [0.161892, 0.205987] | -0.004806 [-0.011177, 0.001209] | 0.555109 | 24.69 | 0.5944 | 0.0505 | 20.09 | 203/141 |

B0 uses training prevalence. B1 uses pretest and difficulty/format, B2 adds attempts, B3 aggregates visible evidence, and B4 uses boosted trees. B5–B7 add the ledger, recency average and Bayesian tracing. M0 removes help from the recurrence, M1 ties the two time scales. A1 averages 20 permutations of the intact history before the fixed last block, weighted once per original training record. A2 aggregates unordered evidence. [All calibration, coverage, error, log loss and event-weighted estimates](results/track1_metrics.csv) · [fold choices](results/fold_choices.csv).

The first test required at least 0.010 gain and a positive 95% lower bound. It failed. A2 had a favorable nominal interval, but the 0.005 threshold was missed and the gatekeeping sequence stopped earlier. Gains over shuffled histories and over the one-timescale model were also too small to attribute practical benefit to order. M2 won only two folds. Log loss increased by 0.009385 versus the 0.005 tolerance.

| Test | n/N | Brier gain [95% CI] |
|---|---|---|
| quant G2 vs Bstar | 93/82 | -0.000650 [-0.014029, 0.012530] |
| quant G2 vs A2 | 93/82 | 0.009023 [-0.001798, 0.020696] |
| quant permutable vs Bstar | 268/212 | -0.004687 [-0.011672, 0.002028] |
| quant permutable vs A1 | 268/212 | 0.001320 [-0.002568, 0.005432] |
| quant attempted vs Bstar | 483/320 | -0.004792 [-0.011178, 0.001272] |
| quant pair_holdout vs B3 | 484/321 | -0.000724 [-0.002077, 0.000880] |
| quant pair_holdout vs A2 | 484/321 | 0.002941 [0.000091, 0.005885] |
| verbal H2 vs Bstar | 113/100 | -0.000684 [-0.022809, 0.020722] |
| verbal H2 vs A2 | 113/100 | -0.011651 [-0.033832, 0.009490] |

Within G2 the Holm-adjusted two-sided cluster-bootstrap tail areas were 0.90271, 0.21278 versus Bstar and A2. The ≥0.015 subgroup threshold and ≥0.020 NARROW threshold were missed. Pair sensitivity excludes the held-out pair bucket from training and validation as well as isolating session IDs. Verbal has only 113 anchors from 100 sessions. Comparisons outside the gatekeeping procedure are descriptive.

## Gate 2 | Model decisions against logged outcomes

For the primary decision rule a shared monotone validation-calibration procedure precedes thresholds 0.50 and 0.80. Raw scores and other thresholds are sensitivities. More means a move toward stronger support, including fade to probe. Matched risk uses a common number of top-ranked opportunities equal to the M2 fade count with fractional allocation at ties. The matched risk differences and their intervals are in percentage points. Cluster resampling keeps the OOF ranks fixed.

| Policy | Thresholds | Compared with | Changed n/N | q % [95% CI] | More % | Less % | Fade budget % | Base risk % | M2 risk % | Risk reduction pp [95% CI] |
|---|---|---|---|---|---|---|---|---|---|---|
| cal | 0.50/0.80 | Bstatic | 83/69 | 16.61 [13.01, 20.46] | 9.89 | 6.72 | 27.07 | 18.32 | 17.56 | 0.76 [-4.21, 5.93] |
| cal | 0.50/0.80 | Bstar | 83/69 | 16.61 [13.01, 20.46] | 9.89 | 6.72 | 27.07 | 18.32 | 17.56 | 0.76 [-4.21, 5.93] |
| cal | 0.50/0.80 | B5 | 25/24 | 5.87 [3.63, 8.41] | 3.17 | 2.70 | 27.07 | 19.85 | 17.56 | 2.29 [0.06, 5.04] |
| cal | 0.50/0.80 | A2 | 29/27 | 5.01 [3.12, 7.14] | 2.93 | 2.08 | 27.07 | 17.56 | 17.56 | 0.00 [-2.18, 2.14] |
| cal | 0.40/0.75 | Bstatic | 89/74 | 17.50 [13.86, 21.29] | 9.45 | 8.05 | 53.51 | 20.46 | 21.62 | -1.16 [-4.13, 1.83] |
| cal | 0.40/0.75 | Bstar | 89/74 | 17.50 [13.86, 21.29] | 9.45 | 8.05 | 53.51 | 20.46 | 21.62 | -1.16 [-4.13, 1.83] |
| cal | 0.40/0.75 | B5 | 22/21 | 4.93 [2.91, 7.27] | 1.77 | 3.17 | 53.51 | 21.62 | 21.62 | 0.00 [-1.65, 1.65] |
| cal | 0.40/0.75 | A2 | 25/25 | 5.74 [3.53, 8.13] | 2.83 | 2.91 | 53.51 | 22.78 | 21.62 | 1.16 [-0.71, 3.06] |
| cal | 0.60/0.85 | Bstatic | 72/61 | 15.39 [11.71, 19.24] | 7.27 | 8.13 | 11.16 | 16.67 | 12.96 | 3.70 [-3.02, 11.22] |
| cal | 0.60/0.85 | Bstar | 72/61 | 15.39 [11.71, 19.24] | 7.27 | 8.13 | 11.16 | 16.67 | 12.96 | 3.70 [-3.02, 11.22] |
| cal | 0.60/0.85 | B5 | 27/27 | 5.82 [3.69, 8.26] | 3.06 | 2.75 | 11.16 | 11.11 | 12.96 | -1.85 [-5.48, 0.59] |
| cal | 0.60/0.85 | A2 | 22/22 | 4.78 [2.80, 7.04] | 2.31 | 2.47 | 11.16 | 14.81 | 12.96 | 1.85 [-3.70, 8.01] |
| raw | 0.50/0.80 | Bstar | 84/69 | 16.02 [12.46, 19.78] | 9.40 | 6.62 | 38.43 | 19.22 | 18.82 | 0.40 [-3.20, 4.09] |
| raw | 0.40/0.75 | Bstar | 75/66 | 14.72 [11.37, 18.20] | 8.98 | 5.74 | 53.31 | 19.38 | 19.77 | -0.39 [-3.21, 2.46] |
| raw | 0.60/0.85 | Bstar | 102/87 | 20.61 [16.64, 24.77] | 10.07 | 10.54 | 22.52 | 17.43 | 16.51 | 0.92 [-4.02, 5.98] |

q averages each session equally. The 83 disagreements with Bstar represent 17.15% of 484 opportunities and 16.61% when sessions receive equal weight. Rows below are baseline actions and columns are M2 actions. Both axes follow the same calibrated rule.

| Bstar to M2 | Escalate | Probe | Fade |
|---|---|---|---|
| Escalate | 5 | 3 | 0 |
| Probe | 0 | 293 | 28 |
| Fade | 0 | 52 | 103 |

Of 83 differences, 80 exchange probe and fade. No case moves to escalate from another baseline action. The ≥3% changes in both directions do not demonstrate better rescue. The ledger disagreement of 5.87% is below 15%. At the primary equal-coverage budget the gain is one fewer error among 131 selected opportunities, below 3 pp. These are observational selection differences. They do not measure the effect of delivering either action.

Expected gain after uniform mismatch of M2 predictions within difficulty is -0.017351 [-0.027822, -0.007447]. The original gain is already negative. Its fraction lost is undefined and cannot meet the ≥50% gate. [All transitions, raw and calibrated results](results/gate2_divergence.csv) · [mismatch calculations](results/mismatch.csv).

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

### Exploratory split check

This diagnostic was added after seeing the calendar reversal. It does not enter the verdict. Here “seen” means the training cohort contained the question. Every test target is still new to the test student at strictly earlier timestamps.

| Data | Split | Training question | n/N | T6 gain [95% CI] |
|---|---|---|---|---|
| XES3G5M | primary | seen | 127172/666 | 0.000707 [0.000524, 0.000892] |
| XES3G5M | primary | unseen | 216/37 | 0.000745 [-0.008270, 0.009769] |
| XES3G5M | calendar | seen | 810/380 | -0.001082 [-0.003195, 0.000958] |
| XES3G5M | calendar | unseen | 24019/576 | -0.000742 [-0.001306, -0.000193] |
| MOOCRadar | primary | seen | 14790/150 | 0.002822 [0.001989, 0.003715] |
| MOOCRadar | primary | unseen | 106/4 | 0.033330 [0.001386, 0.073397] |
| MOOCRadar | calendar | seen | 1929/36 | -0.004123 [-0.007771, -0.000767] |
| MOOCRadar | calendar | unseen | 464/14 | 0.003847 [-0.020624, 0.028363] |

Only 810 calendar test events in XES used a training question. Effects on both XES strata are negative in that split, with considerable uncertainty on familiar questions. The change in students, content and calendar period prevents attribution to time or question novelty alone.

## Verification, deviations and reproducibility

All 25 software checks passed, including prefix perturbations, tied timestamps, cross-fitted difficulty and held-out outcomes. The audit reconciled 24 StudentBench OOF tables and all eight general Track 2 cells plus 1,000 terminal predictions. A finite test suite cannot certify unobserved individual identity, the meaning of assistance or the validity of a generated key. The older StudentBench extraction was rechecked, and the final derived input hash was verified against the input consumed by the models.

One health probe with no student content returned HTTP 403. The provider error is recorded below with its masked key token removed. No student transcript was sent and no LLM ranking is available.

~~~json
{"error": {"message": "HTTP 403 FORBIDDEN (insufficient account balance; redacted)", "code": "403 FORBIDDEN"}}
~~~

Track 2 was rebuilt after raising the logistic iteration limit to resolve convergence warnings and completing the report writer. Selection thresholds, model families and data partitions were unchanged. The complete final run and its row checks are in [training log](logs/t2_run.log) and [verification](results/t2_verified.json).

The four 300 dpi PNGs were visually inspected. Bounding-box checks covered 462 text elements and found zero label overlaps or clipping. The [protocol](PROTOCOL.md) and [configuration](config.yaml) remain fixed. CPU reproduction from this directory uses the pinned bare cache. Health status is reused if present. Only rerun in an analysis copy if preserving the current checksums or completed reviewer files.

~~~sh
MPLCONFIGDIR=/tmp/mpl_ts_diag PYTHONDONTWRITEBYTECODE=1 ../longtutor/.venv/bin/python run.py
shasum -a 256 -c checksums.sha256
~~~

## Evidence files

[All diagnostic curves](results/diagnostic_curves.csv) · [predictions](results/oof_predictions/) · [gate comparisons](results/gate1_comparison.csv) · [decision table](results/gate2_divergence.csv) · [verdict](results/verdict.json) · [health probe](results/llm_control_status.json) · [SHA-256 inventory](checksums.sha256).

The lookback and paired-update cohorts use within-section IDs. Only six Quant opportunities from five sessions have ten blocks. Posttest and earlier-task samples differ. Neither the real data nor these tests supply alternative outcomes for a change of action. The strongest eligible baseline is selected using validation data in each fold. All calculations use the frozen thresholds. The calendar split by familiar versus unseen training questions is exploratory.

## Figures

[fig1_lookback_curves.pdf](figures/fig1_lookback_curves.pdf) · [fig1_lookback_curves.svg](figures/fig1_lookback_curves.svg) · [fig1_lookback_curves.png](figures/fig1_lookback_curves.png)

[fig2_horizon_transfer.pdf](figures/fig2_horizon_transfer.pdf) · [fig2_horizon_transfer.svg](figures/fig2_horizon_transfer.svg) · [fig2_horizon_transfer.png](figures/fig2_horizon_transfer.png)

[fig3_failure_regimes.pdf](figures/fig3_failure_regimes.pdf) · [fig3_failure_regimes.svg](figures/fig3_failure_regimes.svg) · [fig3_failure_regimes.png](figures/fig3_failure_regimes.png)

[fig4_decisions_ablation.pdf](figures/fig4_decisions_ablation.pdf) · [fig4_decisions_ablation.svg](figures/fig4_decisions_ablation.svg) · [fig4_decisions_ablation.png](figures/fig4_decisions_ablation.png)

**Research decision.** Keep the recovery-failure and measurement diagnostics. These data do not support scaling the proposed recurrence or interpreting a decision change as a teaching effect. A future causal test would require semantically verified, previously unseen opportunities scheduled independently of the predictor, with variation in safe assistance and subsequent performance. A fresh protocol would be needed for such a test.

