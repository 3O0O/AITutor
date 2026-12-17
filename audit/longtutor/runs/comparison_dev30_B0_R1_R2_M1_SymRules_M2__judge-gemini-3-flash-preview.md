# LongTutor M2 paired comparison

The five tutor arms use gpt-5-mini at low reasoning effort and the gemini-3-flash-preview judge. M2 inherits R1’s Task 1 predictions and grades. S1 uses the archived train940 models. S2 applies the two rounded concept rules and assigns the train940 majority class otherwise.

Acc includes official semantic matches. Exact Acc, macro-F1 and per-class scores use canonical labels. TD vs PE Acc counts all items with either Gold label, including predictions outside that pair. TD F1 uses the whole subset.

T-Avg averages history, strategy, coherence and comprehension. Citation coverage uses all replies. Correct-anchor precision requires bracketed citations and checks every cited QID’s latest outcome. Gold overlap requires a Gold citation to a prior item. Length counts Unicode characters. Algebra, attribution and explicit answer flags are lexical screens for human review.

### Metered requests

| Stage | Attempts | Accepted | Rejected outputs | Input tokens | Output tokens | Total tokens |
| --- | --- | --- | --- | --- | --- | --- |
| M2-Diag | 39 | 19 | 20 | 66759 | 38595 | 105354 |
| M2-Teach | 30 | 30 | 0 | 32147 | 28216 | 60363 |
| diagnosis_judge | 9 | 9 | 0 | 1260 | 45 | 1305 |
| teaching_judge | 31 | 30 | 0 | 18186 | 4303 | 22489 |

An unavailable input or output token breakdown is shown as n/a.

### Frozen train940 S2-SymRules check

| n | Exact Acc | Macro-F1 | TD F1 |
| --- | --- | --- | --- |
| 940 | 0.729 | 0.542 | 0.000 |

## dev30 (n = 30)

### Task 2 diagnosis

| Arm | Acc | Exact Acc | Macro-F1 | TD vs PE Acc | TD F1 |
| --- | --- | --- | --- | --- | --- |
| B0 | 0.367 | 0.367 | 0.225 | 8/15 (0.533) | 0.000 |
| R1 | 0.367 | 0.367 | 0.242 | 7/15 (0.467) | 0.000 |
| R2 | 0.367 | 0.367 | 0.242 | 7/15 (0.467) | 0.000 |
| M1 | 0.500 | 0.500 | 0.424 | 4/15 (0.267) | 0.000 |
| S1-RandomForest | 0.733 | 0.733 | 0.692 | 9/15 (0.600) | 0.250 |
| S2-SymRules | 0.633 | 0.633 | 0.575 | 8/15 (0.533) | 0.000 |
| M2 | 0.700 | 0.700 | 0.719 | 10/15 (0.667) | 0.615 |
| S1-Tree d=3 | 0.600 | 0.600 | 0.558 | 5/15 (0.333) | 0.455 |

| Arm · Recall / F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- |
| B0 | 0.000 / 0.000 | 0.333 / 0.400 | 1.000 / 0.500 | 0.000 / 0.000 |
| R1 | 0.000 / 0.000 | 0.444 / 0.500 | 0.875 / 0.467 | 0.000 / 0.000 |
| R2 | 0.000 / 0.000 | 0.444 / 0.500 | 0.875 / 0.467 | 0.000 / 0.000 |
| M1 | 0.667 / 0.615 | 0.778 / 0.609 | 0.500 / 0.471 | 0.000 / 0.000 |
| S1-RandomForest | 1.000 / 1.000 | 0.778 / 0.824 | 1.000 / 0.696 | 0.143 / 0.250 |
| S2-SymRules | 0.833 / 0.909 | 0.667 / 0.800 | 1.000 / 0.593 | 0.000 / 0.000 |
| M2 | 0.833 / 0.909 | 0.667 / 0.750 | 0.750 / 0.600 | 0.571 / 0.615 |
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
| M1 | RF | 4 | 2 | 0 | 0 |
| M1 | CG | 1 | 7 | 1 | 0 |
| M1 | PE | 1 | 3 | 4 | 0 |
| M1 | TD | 1 | 2 | 4 | 0 |
| S1-RandomForest | RF | 6 | 0 | 0 | 0 |
| S1-RandomForest | CG | 0 | 7 | 2 | 0 |
| S1-RandomForest | PE | 0 | 0 | 8 | 0 |
| S1-RandomForest | TD | 0 | 1 | 5 | 1 |
| S2-SymRules | RF | 5 | 0 | 1 | 0 |
| S2-SymRules | CG | 0 | 6 | 3 | 0 |
| S2-SymRules | PE | 0 | 0 | 8 | 0 |
| S2-SymRules | TD | 0 | 0 | 7 | 0 |
| M2 | RF | 5 | 1 | 0 | 0 |
| M2 | CG | 0 | 6 | 3 | 0 |
| M2 | PE | 0 | 0 | 6 | 2 |
| M2 | TD | 0 | 0 | 3 | 4 |
| S1-Tree d=3 | RF | 6 | 0 | 0 | 0 |
| S1-Tree d=3 | CG | 0 | 7 | 0 | 2 |
| S1-Tree d=3 | PE | 0 | 0 | 0 | 8 |
| S1-Tree d=3 | TD | 0 | 2 | 0 | 5 |

### M2 routing

| Route | Count | Gold TD | Bypass coverage | Bypass precision |
| --- | --- | --- | --- | --- |
| RF_BYPASS | 5 | 0 | 5/30 (16.7%) | 5/5 (100.0%) |
| CG_BYPASS | 6 | 0 | 6/30 (20.0%) | 6/6 (100.0%) |
| NEURAL_TD_PE_COMPARE | 18 | 7 | — | — |
| NEURAL_4WAY_FALLBACK | 1 | 0 | — | — |

| Outcome | Value |
| --- | --- |
| td_lost_before_comparator | 0/7 (0.0%) |
| comparator_td_precision | 4/6 (66.7%) |
| comparator_td_recall | 4/7 (57.1%) |
| pe_to_td_false_positives | 2 |
| comparator_pe_to_td_false_positives | 2 |

Comparator precision and recall use only items entering NEURAL_TD_PE_COMPARE. TD lost before comparison includes bypass and four-way fallback items.

| Gold prior QID overlap | Top-five candidates | Diagnosis selection | Teaching selection |
| --- | --- | --- | --- |
| all | 20/23 (87.0%) | 11/17 (64.7%) | 14/23 (60.9%) |
| gold_td | 6/7 (85.7%) | 4/7 (57.1%) | 4/7 (57.1%) |

Overlap uses items with a Gold-cited prior QID. Diagnosis selection also requires a neural route.

#### M2 vs S2-SymRules

| Paired outcome or score delta | Value |
| --- | --- |
| wins | 4 |
| ties | 24 |
| losses | 2 |
| net_correct | 2 |
| exact_accuracy_delta | 0.067 |
| td_f1_delta | 0.615 |
| macro_f1_delta | 0.143 |
| td_vs_pe_accuracy_delta | 0.133 |

### Task 3 teaching

| Arm | history_score | strategy_score | coherence_score | comprehension_score | overall_score | T-Avg |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 1.000 | 1.967 | 2.800 | 2.300 | 1.767 | 2.017 |
| R1 | 1.000 | 1.900 | 2.567 | 2.100 | 1.633 | 1.892 |
| R2 | 3.700 | 3.567 | 3.133 | 2.767 | 3.200 | 3.292 |
| M1 | 3.833 | 3.867 | 3.933 | 3.833 | 3.767 | 3.867 |
| M2 | 3.300 | 3.700 | 3.867 | 3.700 | 3.567 | 3.642 |

| Pair | Metric | Wins | Ties | Losses |
| --- | --- | --- | --- | --- |
| M2 vs M1 | history_score | 5 | 15 | 10 |
| M2 vs M1 | strategy_score | 9 | 10 | 11 |
| M2 vs M1 | coherence_score | 8 | 13 | 9 |
| M2 vs M1 | comprehension_score | 8 | 11 | 11 |
| M2 vs M1 | overall_score | 6 | 13 | 11 |
| M2 vs M1 | T-Avg | 9 | 5 | 16 |
| M2 vs R2 | history_score | 9 | 10 | 11 |
| M2 vs R2 | strategy_score | 13 | 7 | 10 |
| M2 vs R2 | coherence_score | 18 | 7 | 5 |
| M2 vs R2 | comprehension_score | 17 | 9 | 4 |
| M2 vs R2 | overall_score | 14 | 8 | 8 |
| M2 vs R2 | T-Avg | 16 | 5 | 9 |
| M2 vs B0 | history_score | 24 | 6 | 0 |
| M2 vs B0 | strategy_score | 27 | 3 | 0 |
| M2 vs B0 | coherence_score | 23 | 5 | 2 |
| M2 vs B0 | comprehension_score | 26 | 3 | 1 |
| M2 vs B0 | overall_score | 26 | 4 | 0 |
| M2 vs B0 | T-Avg | 28 | 1 | 1 |

### Faithfulness, cognitive load and provenance

| Metric | B0 | R1 | R2 | M1 | M2 |
| --- | --- | --- | --- | --- | --- |
| valid_prior_qid_cited | 0/30 (0.0%) | 0/30 (0.0%) | 30/30 (100.0%) | 26/30 (86.7%) | 21/30 (70.0%) |
| correct_anchor_rate | 0/30 (0.0%) | 0/30 (0.0%) | 23/30 (76.7%) | 26/30 (86.7%) | 21/30 (70.0%) |
| correct_anchor_precision | 0/0 (n/a) | 0/0 (n/a) | 23/30 (76.7%) | 26/26 (100.0%) | 21/21 (100.0%) |
| hallucinated_qid_cited | 0/30 (0.0%) | 0/30 (0.0%) | 0/30 (0.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| cited_gold_anchor_overlap | 0/23 (0.0%) | 0/23 (0.0%) | 12/23 (52.2%) | 12/23 (52.2%) | 13/23 (56.5%) |
| english_meta_tag_flag | 0/30 (0.0%) | 0/30 (0.0%) | 6/30 (20.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| algebra_or_formula_flag | 13/30 (43.3%) | 11/30 (36.7%) | 0/30 (0.0%) | 1/30 (3.3%) | 0/30 (0.0%) |
| expanded_letter_algebra_flag | 21/30 (70.0%) | 17/30 (56.7%) | 2/30 (6.7%) | 7/30 (23.3%) | 1/30 (3.3%) |
| ungrounded_method_attribution_flag | 0/30 (0.0%) | 0/30 (0.0%) | 12/30 (40.0%) | 11/30 (36.7%) | 1/30 (3.3%) |
| explicit_answer_leak_flag | 7/30 (23.3%) | 7/30 (23.3%) | 0/30 (0.0%) | 0/30 (0.0%) | 0/30 (0.0%) |
| median_char_length | 293.500 | 279.000 | 527.000 | 128.000 | 128.500 |

### Pre-registered gates

**Gate 1 · FAIL**

| Rule | M2 | Target | Pass |
| --- | --- | --- | --- |
| Exact accuracy >= best of B0, R2, S1-RandomForest | 0.700 | 0.733 | False |
| Macro-F1 > best of B0, R2, S1-RandomForest, S2-SymRules | 0.719 | 0.692 | True |
| TD F1 > best of B0, R2, S1-RandomForest, S2-SymRules | 0.615 | 0.250 | True |
| TD vs PE accuracy >= best of B0, R2, S1-RandomForest | 0.667 | 0.600 | True |

**Gate 2 · FAIL**

| Rule | M2 | Target | Pass |
| --- | --- | --- | --- |
| T-Avg > best of B0, R2 | 3.642 | 3.292 | True |
| Comprehension >= best of B0, R2 | 3.700 | 2.767 | True |
| Correct-only anchor coverage > best of B0, R2 or equals 100% | 0.700 | 0.767 | False |
| Correct-only anchor precision = 100% with at least one citing response | 1.000 | 1.000 | True |
| Median teaching length between 160 and 260 characters inclusive | 128.500 | 160–260 | False |

## clean28 (n = 28)

### Task 2 diagnosis

| Arm | Acc | Exact Acc | Macro-F1 | TD vs PE Acc | TD F1 |
| --- | --- | --- | --- | --- | --- |
| B0 | 0.393 | 0.393 | 0.240 | 8/14 (0.571) | 0.000 |
| R1 | 0.393 | 0.393 | 0.258 | 7/14 (0.500) | 0.000 |
| R2 | 0.393 | 0.393 | 0.258 | 7/14 (0.500) | 0.000 |
| M1 | 0.536 | 0.536 | 0.446 | 4/14 (0.286) | 0.000 |
| S1-RandomForest | 0.714 | 0.714 | 0.624 | 8/14 (0.571) | 0.000 |
| S2-SymRules | 0.679 | 0.679 | 0.602 | 8/14 (0.571) | 0.000 |
| M2 | 0.750 | 0.750 | 0.761 | 10/14 (0.714) | 0.667 |
| S1-Tree d=3 | 0.607 | 0.607 | 0.569 | 5/14 (0.357) | 0.476 |

| Arm · Recall / F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- |
| B0 | 0.000 / 0.000 | 0.375 / 0.429 | 1.000 / 0.533 | 0.000 / 0.000 |
| R1 | 0.000 / 0.000 | 0.500 / 0.533 | 0.875 / 0.500 | 0.000 / 0.000 |
| R2 | 0.000 / 0.000 | 0.500 / 0.533 | 0.875 / 0.500 | 0.000 / 0.000 |
| M1 | 0.667 / 0.615 | 0.875 / 0.636 | 0.500 / 0.533 | 0.000 / 0.000 |
| S1-RandomForest | 1.000 / 1.000 | 0.750 / 0.800 | 1.000 / 0.696 | 0.000 / 0.000 |
| S2-SymRules | 0.833 / 0.909 | 0.750 / 0.857 | 1.000 / 0.640 | 0.000 / 0.000 |
| M2 | 0.833 / 0.909 | 0.750 / 0.800 | 0.750 / 0.667 | 0.667 / 0.667 |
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
| M1 | RF | 4 | 2 | 0 | 0 |
| M1 | CG | 1 | 7 | 0 | 0 |
| M1 | PE | 1 | 3 | 4 | 0 |
| M1 | TD | 1 | 2 | 3 | 0 |
| S1-RandomForest | RF | 6 | 0 | 0 | 0 |
| S1-RandomForest | CG | 0 | 6 | 2 | 0 |
| S1-RandomForest | PE | 0 | 0 | 8 | 0 |
| S1-RandomForest | TD | 0 | 1 | 5 | 0 |
| S2-SymRules | RF | 5 | 0 | 1 | 0 |
| S2-SymRules | CG | 0 | 6 | 2 | 0 |
| S2-SymRules | PE | 0 | 0 | 8 | 0 |
| S2-SymRules | TD | 0 | 0 | 6 | 0 |
| M2 | RF | 5 | 1 | 0 | 0 |
| M2 | CG | 0 | 6 | 2 | 0 |
| M2 | PE | 0 | 0 | 6 | 2 |
| M2 | TD | 0 | 0 | 2 | 4 |
| S1-Tree d=3 | RF | 6 | 0 | 0 | 0 |
| S1-Tree d=3 | CG | 0 | 6 | 0 | 2 |
| S1-Tree d=3 | PE | 0 | 0 | 0 | 8 |
| S1-Tree d=3 | TD | 0 | 1 | 0 | 5 |

### M2 routing

| Route | Count | Gold TD | Bypass coverage | Bypass precision |
| --- | --- | --- | --- | --- |
| RF_BYPASS | 5 | 0 | 5/28 (17.9%) | 5/5 (100.0%) |
| CG_BYPASS | 6 | 0 | 6/28 (21.4%) | 6/6 (100.0%) |
| NEURAL_TD_PE_COMPARE | 16 | 6 | — | — |
| NEURAL_4WAY_FALLBACK | 1 | 0 | — | — |

| Outcome | Value |
| --- | --- |
| td_lost_before_comparator | 0/6 (0.0%) |
| comparator_td_precision | 4/6 (66.7%) |
| comparator_td_recall | 4/6 (66.7%) |
| pe_to_td_false_positives | 2 |
| comparator_pe_to_td_false_positives | 2 |

Comparator precision and recall use only items entering NEURAL_TD_PE_COMPARE. TD lost before comparison includes bypass and four-way fallback items.

| Gold prior QID overlap | Top-five candidates | Diagnosis selection | Teaching selection |
| --- | --- | --- | --- |
| all | 19/22 (86.4%) | 10/16 (62.5%) | 13/22 (59.1%) |
| gold_td | 5/6 (83.3%) | 3/6 (50.0%) | 3/6 (50.0%) |

Overlap uses items with a Gold-cited prior QID. Diagnosis selection also requires a neural route.

#### M2 vs S2-SymRules

| Paired outcome or score delta | Value |
| --- | --- |
| wins | 4 |
| ties | 22 |
| losses | 2 |
| net_correct | 2 |
| exact_accuracy_delta | 0.071 |
| td_f1_delta | 0.667 |
| macro_f1_delta | 0.159 |
| td_vs_pe_accuracy_delta | 0.143 |

### Task 3 teaching

| Arm | history_score | strategy_score | coherence_score | comprehension_score | overall_score | T-Avg |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 1.000 | 1.929 | 2.750 | 2.250 | 1.714 | 1.982 |
| R1 | 1.000 | 1.893 | 2.571 | 2.071 | 1.607 | 1.884 |
| R2 | 3.643 | 3.571 | 3.071 | 2.679 | 3.143 | 3.241 |
| M1 | 3.786 | 3.857 | 3.893 | 3.786 | 3.714 | 3.830 |
| M2 | 3.250 | 3.643 | 3.857 | 3.679 | 3.536 | 3.607 |

| Pair | Metric | Wins | Ties | Losses |
| --- | --- | --- | --- | --- |
| M2 vs M1 | history_score | 5 | 14 | 9 |
| M2 vs M1 | strategy_score | 8 | 9 | 11 |
| M2 vs M1 | coherence_score | 8 | 12 | 8 |
| M2 vs M1 | comprehension_score | 8 | 10 | 10 |
| M2 vs M1 | overall_score | 6 | 12 | 10 |
| M2 vs M1 | T-Avg | 8 | 5 | 15 |
| M2 vs R2 | history_score | 9 | 9 | 10 |
| M2 vs R2 | strategy_score | 11 | 7 | 10 |
| M2 vs R2 | coherence_score | 18 | 5 | 5 |
| M2 vs R2 | comprehension_score | 17 | 7 | 4 |
| M2 vs R2 | overall_score | 14 | 6 | 8 |
| M2 vs R2 | T-Avg | 15 | 4 | 9 |
| M2 vs B0 | history_score | 22 | 6 | 0 |
| M2 vs B0 | strategy_score | 25 | 3 | 0 |
| M2 vs B0 | coherence_score | 22 | 4 | 2 |
| M2 vs B0 | comprehension_score | 24 | 3 | 1 |
| M2 vs B0 | overall_score | 24 | 4 | 0 |
| M2 vs B0 | T-Avg | 26 | 1 | 1 |

### Faithfulness, cognitive load and provenance

| Metric | B0 | R1 | R2 | M1 | M2 |
| --- | --- | --- | --- | --- | --- |
| valid_prior_qid_cited | 0/28 (0.0%) | 0/28 (0.0%) | 28/28 (100.0%) | 24/28 (85.7%) | 19/28 (67.9%) |
| correct_anchor_rate | 0/28 (0.0%) | 0/28 (0.0%) | 21/28 (75.0%) | 24/28 (85.7%) | 19/28 (67.9%) |
| correct_anchor_precision | 0/0 (n/a) | 0/0 (n/a) | 21/28 (75.0%) | 24/24 (100.0%) | 19/19 (100.0%) |
| hallucinated_qid_cited | 0/28 (0.0%) | 0/28 (0.0%) | 0/28 (0.0%) | 0/28 (0.0%) | 0/28 (0.0%) |
| cited_gold_anchor_overlap | 0/22 (0.0%) | 0/22 (0.0%) | 11/22 (50.0%) | 11/22 (50.0%) | 12/22 (54.5%) |
| english_meta_tag_flag | 0/28 (0.0%) | 0/28 (0.0%) | 6/28 (21.4%) | 0/28 (0.0%) | 0/28 (0.0%) |
| algebra_or_formula_flag | 12/28 (42.9%) | 10/28 (35.7%) | 0/28 (0.0%) | 1/28 (3.6%) | 0/28 (0.0%) |
| expanded_letter_algebra_flag | 20/28 (71.4%) | 16/28 (57.1%) | 1/28 (3.6%) | 6/28 (21.4%) | 0/28 (0.0%) |
| ungrounded_method_attribution_flag | 0/28 (0.0%) | 0/28 (0.0%) | 11/28 (39.3%) | 9/28 (32.1%) | 0/28 (0.0%) |
| explicit_answer_leak_flag | 6/28 (21.4%) | 6/28 (21.4%) | 0/28 (0.0%) | 0/28 (0.0%) | 0/28 (0.0%) |
| median_char_length | 309.000 | 291.000 | 543.500 | 128.000 | 128.500 |

### Pre-registered gates

**Gate 1 · PASS**

| Rule | M2 | Target | Pass |
| --- | --- | --- | --- |
| Exact accuracy >= best of B0, R2, S1-RandomForest | 0.750 | 0.714 | True |
| Macro-F1 > best of B0, R2, S1-RandomForest, S2-SymRules | 0.761 | 0.624 | True |
| TD F1 > best of B0, R2, S1-RandomForest, S2-SymRules | 0.667 | 0.000 | True |
| TD vs PE accuracy >= best of B0, R2, S1-RandomForest | 0.714 | 0.571 | True |

**Gate 2 · FAIL**

| Rule | M2 | Target | Pass |
| --- | --- | --- | --- |
| T-Avg > best of B0, R2 | 3.607 | 3.241 | True |
| Comprehension >= best of B0, R2 | 3.679 | 2.679 | True |
| Correct-only anchor coverage > best of B0, R2 or equals 100% | 0.679 | 0.750 | False |
| Correct-only anchor precision = 100% with at least one citing response | 1.000 | 1.000 | True |
| Median teaching length between 160 and 260 characters inclusive | 128.500 | 160–260 | False |

## Gate decisions across both subsets

| Gate | Passed on both |
| --- | --- |
| Gate 1 | False |
| Gate 2 | False |

## Top 8 residual failures of M2

> 公开版省略逐项记录。

