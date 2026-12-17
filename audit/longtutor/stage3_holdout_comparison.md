# Stage 3 holdout comparison

Task 1 gives the fraction of memory questions accepted by the official grader. Exact diagnosis accuracy and macro-F1 use the four diagnosis classes. Official diagnosis accuracy also includes accepted semantic matches. Teaching is the mean of the four official dimensions on a 1–5 scale.

Each S2 gate assigns its bypass class. All neural routes take the train_fit majority (PE) only for four-class offline scoring. TD lost counts all gold TD outside the TD/PE comparator, including four-way fallback.

S1 and S2 score diagnosis only. The TD/PE swap scores teaching on source episodes with an eligible anchor. Each row gives the number of episodes used for that arm and slice.

## all

| Arm | Episodes | Task 1 memory accuracy | Exact diagnosis accuracy | Diagnosis macro-F1 | Official diagnosis accuracy | Teaching mean |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 100 | 0.7167 | 0.2900 | 0.1875 | 0.2900 | 1.9150 |
| S1-RandomForest | 100 | — | 0.6800 | 0.6074 | — | — |
| S1-Tree d=3 | 100 | — | 0.7000 | 0.6237 | — | — |
| S2-AuditedRules | 100 | — | 0.5600 | 0.5156 | — | — |
| S2-LearnedGate | 100 | — | 0.5700 | 0.5247 | — | — |
| M2-v1.0 | 100 | skipped | 0.6100 | 0.6352 | 0.6100 | 3.6300 |
| M2-no-provenance | 100 | skipped | 0.6100 | 0.6352 | 0.6100 | 3.6500 |
| M2-td-pe-swap | 62 | skipped | — | — | — | 3.9073 |

## clean

| Arm | Episodes | Task 1 memory accuracy | Exact diagnosis accuracy | Diagnosis macro-F1 | Official diagnosis accuracy | Teaching mean |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 98 | 0.7211 | 0.2959 | 0.1916 | 0.2959 | 1.9158 |
| S1-RandomForest | 98 | — | 0.6837 | 0.6075 | — | — |
| S1-Tree d=3 | 98 | — | 0.7041 | 0.6246 | — | — |
| S2-AuditedRules | 98 | — | 0.5612 | 0.5142 | — | — |
| S2-LearnedGate | 98 | — | 0.5714 | 0.5233 | — | — |
| M2-v1.0 | 98 | skipped | 0.6122 | 0.6367 | 0.6122 | 3.6429 |
| M2-no-provenance | 98 | skipped | 0.6122 | 0.6367 | 0.6122 | 3.6684 |
| M2-td-pe-swap | 61 | skipped | — | — | — | 3.9262 |

## unseen_qid

| Arm | Episodes | Task 1 memory accuracy | Exact diagnosis accuracy | Diagnosis macro-F1 | Official diagnosis accuracy | Teaching mean |
| --- | --- | --- | --- | --- | --- | --- |
| B0 | 100 | 0.7167 | 0.2900 | 0.1875 | 0.2900 | 1.9150 |
| S1-RandomForest | 100 | — | 0.6800 | 0.6074 | — | — |
| S1-Tree d=3 | 100 | — | 0.7000 | 0.6237 | — | — |
| S2-AuditedRules | 100 | — | 0.5600 | 0.5156 | — | — |
| S2-LearnedGate | 100 | — | 0.5700 | 0.5247 | — | — |
| M2-v1.0 | 100 | skipped | 0.6100 | 0.6352 | 0.6100 | 3.6300 |
| M2-no-provenance | 100 | skipped | 0.6100 | 0.6352 | 0.6100 | 3.6500 |
| M2-td-pe-swap | 62 | skipped | — | — | — | 3.9073 |
