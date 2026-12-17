# Route 1 prototype on frozen dev30 pure text

B0, R1, R2 and M1 use gpt-5-mini at low reasoning effort and the official gemini-3-flash-preview judge. M1 inherits R1’s Task 1 predictions and grades. The S1 random forest and depth-3 tree are archived diagnosis references trained on train940.

The full slice has 30 students. Clean 28 excludes UIDs 6690 and 6083 under the saved KC mismatch audit. RF = Recall Failure, CG = Conceptual Gap, PE = Procedural Error, TD = Transfer Deficit.

Accuracy includes official semantic matches for generated diagnoses. Exact accuracy, macro-F1 and class metrics use canonical labels. A prediction outside TD or PE counts as a miss on the TD vs PE slice. TD F1 includes false positives across the full reported subset.

T-Avg averages history, strategy, coherence and comprehension. Every paired comparison uses the same student in both arms. Only [digits] citations count. Correct-only coverage uses all responses. Precision uses responses containing at least one bracketed QID. To qualify, every cited QID must differ from the current QID and its latest visible attempt must be correct. Gold overlap uses responses with a citable prior QID in Gold. Length counts Unicode characters, including punctuation and spaces. The supplied Gold dev30 reference is 228 characters.

## All 30 pure-text items

### Task 2 diagnosis

| Arm | Accuracy | Exact accuracy | Macro-F1 | TD vs PE accuracy | TD F1 |
| --- | --- | --- | --- | --- | --- |
| B0 | 0.367 | 0.367 | 0.225 | 8/15 (0.533) | 0.000 |
| R1 | 0.367 | 0.367 | 0.242 | 7/15 (0.467) | 0.000 |
| R2 | 0.367 | 0.367 | 0.242 | 7/15 (0.467) | 0.000 |
| S1-RandomForest | 0.733 | 0.733 | 0.692 | 9/15 (0.600) | 0.250 |
| M1 | 0.500 | 0.500 | 0.424 | 4/15 (0.267) | 0.000 |
| S1-Tree d=3 | 0.600 | 0.600 | 0.558 | 5/15 (0.333) | 0.455 |

| Arm · Recall / F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- |
| B0 | 0.000 / 0.000 | 0.333 / 0.400 | 1.000 / 0.500 | 0.000 / 0.000 |
| R1 | 0.000 / 0.000 | 0.444 / 0.500 | 0.875 / 0.467 | 0.000 / 0.000 |
| R2 | 0.000 / 0.000 | 0.444 / 0.500 | 0.875 / 0.467 | 0.000 / 0.000 |
| S1-RandomForest | 1.000 / 1.000 | 0.778 / 0.824 | 1.000 / 0.696 | 0.143 / 0.250 |
| M1 | 0.667 / 0.615 | 0.778 / 0.609 | 0.500 / 0.471 | 0.000 / 0.000 |
| S1-Tree d=3 | 1.000 / 1.000 | 0.778 / 0.778 | 0.000 / 0.000 | 0.714 / 0.455 |

#### Confusion matrices

| Arm | Gold ↓ / Predicted → | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- |
| B0 | RF | 0 | 1 | 5 | 0 |
| B0 | CG | 0 | 3 | 6 | 0 |
| B0 | PE | 0 | 0 | 8 | 0 |
| B0 | TD | 0 | 2 | 5 | 0 |
| R1 | RF | 0 | 1 | 5 | 0 |
| R1 | CG | 0 | 4 | 5 | 0 |
| R1 | PE | 0 | 0 | 7 | 1 |
| R1 | TD | 0 | 2 | 5 | 0 |
| R2 | RF | 0 | 1 | 5 | 0 |
| R2 | CG | 0 | 4 | 5 | 0 |
| R2 | PE | 0 | 0 | 7 | 1 |
| R2 | TD | 0 | 2 | 5 | 0 |
| S1-RandomForest | RF | 6 | 0 | 0 | 0 |
| S1-RandomForest | CG | 0 | 7 | 2 | 0 |
| S1-RandomForest | PE | 0 | 0 | 8 | 0 |
| S1-RandomForest | TD | 0 | 1 | 5 | 1 |
| M1 | RF | 4 | 2 | 0 | 0 |
| M1 | CG | 1 | 7 | 1 | 0 |
| M1 | PE | 1 | 3 | 4 | 0 |
| M1 | TD | 1 | 2 | 4 | 0 |
| S1-Tree d=3 | RF | 6 | 0 | 0 | 0 |
| S1-Tree d=3 | CG | 0 | 7 | 0 | 2 |
| S1-Tree d=3 | PE | 0 | 0 | 0 | 8 |
| S1-Tree d=3 | TD | 0 | 2 | 0 | 5 |

### Task 3 teaching

| Arm | history_score | strategy_score | coherence_score | comprehension_score | overall_score | T-Avg |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 1.000 | 1.967 | 2.800 | 2.300 | 1.767 | 2.017 |
| R1 | 1.000 | 1.900 | 2.567 | 2.100 | 1.633 | 1.892 |
| R2 | 3.700 | 3.567 | 3.133 | 2.767 | 3.200 | 3.292 |
| M1 | 3.833 | 3.867 | 3.933 | 3.833 | 3.767 | 3.867 |

#### Paired wins, ties and losses

| Pair | Metric | Wins | Ties | Losses |
| --- | --- | --- | --- | --- |
| M1 vs R2 | history_score | 9 | 17 | 4 |
| M1 vs R2 | strategy_score | 13 | 11 | 6 |
| M1 vs R2 | coherence_score | 19 | 8 | 3 |
| M1 vs R2 | comprehension_score | 21 | 5 | 4 |
| M1 vs R2 | overall_score | 15 | 10 | 5 |
| M1 vs R2 | T-Avg | 21 | 3 | 6 |
| M1 vs B0 | history_score | 29 | 1 | 0 |
| M1 vs B0 | strategy_score | 27 | 3 | 0 |
| M1 vs B0 | coherence_score | 24 | 6 | 0 |
| M1 vs B0 | comprehension_score | 27 | 3 | 0 |
| M1 vs B0 | overall_score | 28 | 2 | 0 |
| M1 vs B0 | T-Avg | 30 | 0 | 0 |

### Faithfulness and cognitive load

| Metric | B0 | R1 | R2 | M1 |
| --- | --- | --- | --- | --- |
| valid_prior_qid_cited | 0/30 (0.0%) | 0/30 (0.0%) | 30/30 (100.0%) | 26/30 (86.7%) |
| correct_anchor_rate | 0/30 (0.0%) | 0/30 (0.0%) | 23/30 (76.7%) | 26/30 (86.7%) |
| correct_anchor_precision | 0/0 (n/a) | 0/0 (n/a) | 23/30 (76.7%) | 26/26 (100.0%) |
| hallucinated_qid_cited | 0/30 (0.0%) | 0/30 (0.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| cited_gold_anchor_overlap | 0/23 (0.0%) | 0/23 (0.0%) | 12/23 (52.2%) | 12/23 (52.2%) |
| english_meta_tag_flag | 0/30 (0.0%) | 0/30 (0.0%) | 6/30 (20.0%) | 0/30 (0.0%) |
| algebra_or_formula_flag | 13/30 (43.3%) | 11/30 (36.7%) | 0/30 (0.0%) | 1/30 (3.3%) |
| Median characters | 293.500 | 279.000 | 527.000 | 128.000 |

Gold median on this slice is 228 characters.

### Pre-registered gate evaluation

**Gate 1 · Diagnosis + TD · FAIL**

| Condition | M1 | Comparator / target | Result |
| --- | --- | --- | --- |
| Exact accuracy >= best of B0, R2, S1-RandomForest | 0.500 | 0.733 | Fail |
| Macro-F1 > best of B0, R2, S1-RandomForest | 0.424 | 0.692 | Fail |
| TD F1 > best of B0, R2, S1-RandomForest | 0.000 | 0.250 | Fail |
| TD vs PE accuracy >= best of B0, R2, S1-RandomForest | 0.267 | 0.600 | Fail |

**Gate 2 · Teaching, positive anchors and length · FAIL**

| Condition | M1 | Comparator / target | Result |
| --- | --- | --- | --- |
| T-Avg > best of B0, R2 | 3.867 | 3.292 | Pass |
| Comprehension >= best of B0, R2 | 3.833 | 2.767 | Pass |
| Correct-only anchor coverage > best of B0, R2 or equals 100% | 0.867 | 0.767 | Pass |
| Correct-only anchor precision = 100% with at least one citing response | 1.000 | 1.000 | Pass |
| Median teaching length between 160 and 260 characters inclusive | 128.000 | 160–260 | Fail |

## Clean 28 items

### Task 2 diagnosis

| Arm | Accuracy | Exact accuracy | Macro-F1 | TD vs PE accuracy | TD F1 |
| --- | --- | --- | --- | --- | --- |
| B0 | 0.393 | 0.393 | 0.240 | 8/14 (0.571) | 0.000 |
| R1 | 0.393 | 0.393 | 0.258 | 7/14 (0.500) | 0.000 |
| R2 | 0.393 | 0.393 | 0.258 | 7/14 (0.500) | 0.000 |
| S1-RandomForest | 0.714 | 0.714 | 0.624 | 8/14 (0.571) | 0.000 |
| M1 | 0.536 | 0.536 | 0.446 | 4/14 (0.286) | 0.000 |
| S1-Tree d=3 | 0.607 | 0.607 | 0.569 | 5/14 (0.357) | 0.476 |

| Arm · Recall / F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- |
| B0 | 0.000 / 0.000 | 0.375 / 0.429 | 1.000 / 0.533 | 0.000 / 0.000 |
| R1 | 0.000 / 0.000 | 0.500 / 0.533 | 0.875 / 0.500 | 0.000 / 0.000 |
| R2 | 0.000 / 0.000 | 0.500 / 0.533 | 0.875 / 0.500 | 0.000 / 0.000 |
| S1-RandomForest | 1.000 / 1.000 | 0.750 / 0.800 | 1.000 / 0.696 | 0.000 / 0.000 |
| M1 | 0.667 / 0.615 | 0.875 / 0.636 | 0.500 / 0.533 | 0.000 / 0.000 |
| S1-Tree d=3 | 1.000 / 1.000 | 0.750 / 0.800 | 0.000 / 0.000 | 0.833 / 0.476 |

#### Confusion matrices

| Arm | Gold ↓ / Predicted → | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- |
| B0 | RF | 0 | 1 | 5 | 0 |
| B0 | CG | 0 | 3 | 5 | 0 |
| B0 | PE | 0 | 0 | 8 | 0 |
| B0 | TD | 0 | 2 | 4 | 0 |
| R1 | RF | 0 | 1 | 5 | 0 |
| R1 | CG | 0 | 4 | 4 | 0 |
| R1 | PE | 0 | 0 | 7 | 1 |
| R1 | TD | 0 | 2 | 4 | 0 |
| R2 | RF | 0 | 1 | 5 | 0 |
| R2 | CG | 0 | 4 | 4 | 0 |
| R2 | PE | 0 | 0 | 7 | 1 |
| R2 | TD | 0 | 2 | 4 | 0 |
| S1-RandomForest | RF | 6 | 0 | 0 | 0 |
| S1-RandomForest | CG | 0 | 6 | 2 | 0 |
| S1-RandomForest | PE | 0 | 0 | 8 | 0 |
| S1-RandomForest | TD | 0 | 1 | 5 | 0 |
| M1 | RF | 4 | 2 | 0 | 0 |
| M1 | CG | 1 | 7 | 0 | 0 |
| M1 | PE | 1 | 3 | 4 | 0 |
| M1 | TD | 1 | 2 | 3 | 0 |
| S1-Tree d=3 | RF | 6 | 0 | 0 | 0 |
| S1-Tree d=3 | CG | 0 | 6 | 0 | 2 |
| S1-Tree d=3 | PE | 0 | 0 | 0 | 8 |
| S1-Tree d=3 | TD | 0 | 1 | 0 | 5 |

### Task 3 teaching

| Arm | history_score | strategy_score | coherence_score | comprehension_score | overall_score | T-Avg |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 1.000 | 1.929 | 2.750 | 2.250 | 1.714 | 1.982 |
| R1 | 1.000 | 1.893 | 2.571 | 2.071 | 1.607 | 1.884 |
| R2 | 3.643 | 3.571 | 3.071 | 2.679 | 3.143 | 3.241 |
| M1 | 3.786 | 3.857 | 3.893 | 3.786 | 3.714 | 3.830 |

#### Paired wins, ties and losses

| Pair | Metric | Wins | Ties | Losses |
| --- | --- | --- | --- | --- |
| M1 vs R2 | history_score | 9 | 15 | 4 |
| M1 vs R2 | strategy_score | 12 | 10 | 6 |
| M1 vs R2 | coherence_score | 18 | 7 | 3 |
| M1 vs R2 | comprehension_score | 20 | 4 | 4 |
| M1 vs R2 | overall_score | 14 | 9 | 5 |
| M1 vs R2 | T-Avg | 20 | 2 | 6 |
| M1 vs B0 | history_score | 27 | 1 | 0 |
| M1 vs B0 | strategy_score | 25 | 3 | 0 |
| M1 vs B0 | coherence_score | 22 | 6 | 0 |
| M1 vs B0 | comprehension_score | 25 | 3 | 0 |
| M1 vs B0 | overall_score | 26 | 2 | 0 |
| M1 vs B0 | T-Avg | 28 | 0 | 0 |

### Faithfulness and cognitive load

| Metric | B0 | R1 | R2 | M1 |
| --- | --- | --- | --- | --- |
| valid_prior_qid_cited | 0/28 (0.0%) | 0/28 (0.0%) | 28/28 (100.0%) | 24/28 (85.7%) |
| correct_anchor_rate | 0/28 (0.0%) | 0/28 (0.0%) | 21/28 (75.0%) | 24/28 (85.7%) |
| correct_anchor_precision | 0/0 (n/a) | 0/0 (n/a) | 21/28 (75.0%) | 24/24 (100.0%) |
| hallucinated_qid_cited | 0/28 (0.0%) | 0/28 (0.0%) | 0/28 (0.0%) | 0/28 (0.0%) |
| cited_gold_anchor_overlap | 0/22 (0.0%) | 0/22 (0.0%) | 11/22 (50.0%) | 11/22 (50.0%) |
| english_meta_tag_flag | 0/28 (0.0%) | 0/28 (0.0%) | 6/28 (21.4%) | 0/28 (0.0%) |
| algebra_or_formula_flag | 12/28 (42.9%) | 10/28 (35.7%) | 0/28 (0.0%) | 1/28 (3.6%) |
| Median characters | 309.000 | 291.000 | 543.500 | 128.000 |

Gold median on this slice is 232 characters.

### Pre-registered gate evaluation

**Gate 1 · Diagnosis + TD · FAIL**

| Condition | M1 | Comparator / target | Result |
| --- | --- | --- | --- |
| Exact accuracy >= best of B0, R2, S1-RandomForest | 0.536 | 0.714 | Fail |
| Macro-F1 > best of B0, R2, S1-RandomForest | 0.446 | 0.624 | Fail |
| TD F1 > best of B0, R2, S1-RandomForest | 0.000 | 0.000 | Fail |
| TD vs PE accuracy >= best of B0, R2, S1-RandomForest | 0.286 | 0.571 | Fail |

**Gate 2 · Teaching, positive anchors and length · FAIL**

| Condition | M1 | Comparator / target | Result |
| --- | --- | --- | --- |
| T-Avg > best of B0, R2 | 3.830 | 3.241 | Pass |
| Comprehension >= best of B0, R2 | 3.786 | 2.679 | Pass |
| Correct-only anchor coverage > best of B0, R2 or equals 100% | 0.857 | 0.750 | Pass |
| Correct-only anchor precision = 100% with at least one citing response | 1.000 | 1.000 | Pass |
| Median teaching length between 160 and 260 characters inclusive | 128.000 | 160–260 | Fail |

## Gate decisions across both subsets

| Gate | Passed on both subsets |
| --- | --- |
| Gate 1 | No |
| Gate 2 | No |

## Top 8 remaining residual failures of M1

> 公开版省略逐项记录。

