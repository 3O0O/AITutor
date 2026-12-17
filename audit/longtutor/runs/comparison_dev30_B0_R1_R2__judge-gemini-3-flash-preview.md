# Paired LongTutor rivals on dev30 pure text

B0 is the saved long-history baseline. R1 adds the normalized student profile. R2 keeps R1’s memory, diagnosis, strategy and reason and generates new teaching content. All three arms use gpt-5-mini at low reasoning effort and the official gemini-3-flash-preview judge.

T-Avg is the arithmetic mean of history, strategy, coherence and comprehension scores. Citation fractions count items. Gold overlap uses only items whose gold teaching cites a prior QID.

The clean subset excludes episodes where L1 or reviewed-L2 adds historical attempts to the official KC match count.

- learner [redacted] [3645] — L1
- learner [redacted] [1525] — reviewed-L2

## All pure-text items (n = 30)

| Metric | B0 | R1 | R2 |
| --- | --- | --- | --- |
| IE accuracy (semantic) | 0.933 | 0.933 | 0.933 |
| MR accuracy (semantic) | 0.533 | 0.567 | 0.567 |
| HC accuracy (semantic) | 0.633 | 0.667 | 0.667 |
| Diagnosis accuracy (official) | 0.367 | 0.367 | 0.367 |
| Diagnosis accuracy (exact label) | 0.367 | 0.367 | 0.367 |
| Diagnosis macro F1 | 0.225 | 0.242 | 0.242 |
| history_score | 1.000 | 1.000 | 3.700 |
| strategy_score | 1.967 | 1.900 | 3.567 |
| coherence_score | 2.800 | 2.567 | 3.133 |
| comprehension_score | 2.300 | 2.100 | 2.767 |
| overall_score | 1.767 | 1.633 | 3.200 |
| T-Avg | 2.017 | 1.892 | 3.292 |
| valid_prior_qid_cited | 0/30 | 0/30 | 30/30 |
| hallucinated_qid_cited | 0/30 | 0/30 | 0/30 |
| cited_gold_anchor_overlap | 0/23 | 0/23 | 12/23 |
| algebra_or_formula_flag | 9/30 | 7/30 | 0/30 |
| Hallucinated IDs (distinct per item, summed) | 0 | 0 | 0 |

### B0 diagnosis confusion

| Gold / predicted | RF | CG | PE | TD | OTHER |
| --- | --- | --- | --- | --- | --- |
| RF | 0 | 1 | 5 | 0 | 0 |
| CG | 0 | 3 | 6 | 0 | 0 |
| PE | 0 | 0 | 8 | 0 | 0 |
| TD | 0 | 2 | 5 | 0 | 0 |

### R1 diagnosis confusion

| Gold / predicted | RF | CG | PE | TD | OTHER |
| --- | --- | --- | --- | --- | --- |
| RF | 0 | 1 | 5 | 0 | 0 |
| CG | 0 | 4 | 5 | 0 | 0 |
| PE | 0 | 0 | 7 | 1 | 0 |
| TD | 0 | 2 | 5 | 0 | 0 |

### Recall Failure (RF) and Transfer Deficit (TD)

| Class | Metric | B0 | R1 | R1 − B0 |
| --- | --- | --- | --- | --- |
| RF | recall | 0.000 | 0.000 | +0.000000 |
| RF | f1 | 0.000 | 0.000 | +0.000000 |
| TD | recall | 0.000 | 0.000 | +0.000000 |
| TD | f1 | 0.000 | 0.000 | +0.000000 |

### Paired item outcomes

| Comparison | Metric | Win | Tie | Loss |
| --- | --- | --- | --- | --- |
| R1 vs B0 | diagnosis_correct | 1 | 28 | 1 |
| R1 vs B0 | diagnosis_exact | 1 | 28 | 1 |
| R1 vs B0 | MR | 2 | 27 | 1 |
| R2 vs B0 | history_score | 29 | 1 | 0 |
| R2 vs B0 | strategy_score | 25 | 4 | 1 |
| R2 vs B0 | comprehension_score | 15 | 10 | 5 |
| R2 vs B0 | T-Avg | 27 | 1 | 2 |
| R2 vs R1 | history_score | 29 | 1 | 0 |
| R2 vs R1 | strategy_score | 26 | 4 | 0 |
| R2 vs R1 | comprehension_score | 16 | 9 | 5 |
| R2 vs R1 | T-Avg | 28 | 1 | 1 |

## Clean subset (n = 28)

| Metric | B0 | R1 | R2 |
| --- | --- | --- | --- |
| IE accuracy (semantic) | 0.929 | 0.929 | 0.929 |
| MR accuracy (semantic) | 0.571 | 0.571 | 0.571 |
| HC accuracy (semantic) | 0.607 | 0.643 | 0.643 |
| Diagnosis accuracy (official) | 0.393 | 0.393 | 0.393 |
| Diagnosis accuracy (exact label) | 0.393 | 0.393 | 0.393 |
| Diagnosis macro F1 | 0.240 | 0.258 | 0.258 |
| history_score | 1.000 | 1.000 | 3.643 |
| strategy_score | 1.929 | 1.893 | 3.571 |
| coherence_score | 2.750 | 2.571 | 3.071 |
| comprehension_score | 2.250 | 2.071 | 2.679 |
| overall_score | 1.714 | 1.607 | 3.143 |
| T-Avg | 1.982 | 1.884 | 3.241 |
| valid_prior_qid_cited | 0/28 | 0/28 | 28/28 |
| hallucinated_qid_cited | 0/28 | 0/28 | 0/28 |
| cited_gold_anchor_overlap | 0/22 | 0/22 | 11/22 |
| algebra_or_formula_flag | 8/28 | 6/28 | 0/28 |
| Hallucinated IDs (distinct per item, summed) | 0 | 0 | 0 |

### B0 diagnosis confusion

| Gold / predicted | RF | CG | PE | TD | OTHER |
| --- | --- | --- | --- | --- | --- |
| RF | 0 | 1 | 5 | 0 | 0 |
| CG | 0 | 3 | 5 | 0 | 0 |
| PE | 0 | 0 | 8 | 0 | 0 |
| TD | 0 | 2 | 4 | 0 | 0 |

### R1 diagnosis confusion

| Gold / predicted | RF | CG | PE | TD | OTHER |
| --- | --- | --- | --- | --- | --- |
| RF | 0 | 1 | 5 | 0 | 0 |
| CG | 0 | 4 | 4 | 0 | 0 |
| PE | 0 | 0 | 7 | 1 | 0 |
| TD | 0 | 2 | 4 | 0 | 0 |

### Recall Failure (RF) and Transfer Deficit (TD)

| Class | Metric | B0 | R1 | R1 − B0 |
| --- | --- | --- | --- | --- |
| RF | recall | 0.000 | 0.000 | +0.000000 |
| RF | f1 | 0.000 | 0.000 | +0.000000 |
| TD | recall | 0.000 | 0.000 | +0.000000 |
| TD | f1 | 0.000 | 0.000 | +0.000000 |

### Paired item outcomes

| Comparison | Metric | Win | Tie | Loss |
| --- | --- | --- | --- | --- |
| R1 vs B0 | diagnosis_correct | 1 | 26 | 1 |
| R1 vs B0 | diagnosis_exact | 1 | 26 | 1 |
| R1 vs B0 | MR | 1 | 26 | 1 |
| R2 vs B0 | history_score | 27 | 1 | 0 |
| R2 vs B0 | strategy_score | 23 | 4 | 1 |
| R2 vs B0 | comprehension_score | 13 | 10 | 5 |
| R2 vs B0 | T-Avg | 25 | 1 | 2 |
| R2 vs R1 | history_score | 27 | 1 | 0 |
| R2 vs R1 | strategy_score | 24 | 4 | 0 |
| R2 vs R1 | comprehension_score | 14 | 9 | 5 |
| R2 vs R1 | T-Avg | 26 | 1 | 1 |

## Top 10 remaining hard residual failures

> 公开版省略逐项记录。

