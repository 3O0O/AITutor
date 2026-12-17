# LongTutor Gold diagnosis and teaching-anchor audit

**Gold labels closely follow two published rules.** All 138 students meeting the official high-accuracy, long-gap predicate received RF. This covers 138/212 RF labels. The low-accuracy or cold-start predicate identified CG in 97/98 cases and covered 97/180 CG labels. All 212 RF reasons give a duration in days. The explicit four-day cutoff pattern matched 84 of them.

**Four-way separation is partial.** On the balanced 60-student holdout, the L1 student-only forest scored 39/60 with macro-F1 0.621, compared with 0.682 on pooled train-set cross-validation. Its dev60 recall was RF 0.87, CG 0.73, PE 0.87 and TD 0.13. The forest classified 12 of the 15 TD cases as PE. These scores measure how well tabular features reproduce released labels. They leave the student’s underlying cause of error unverified.

**The global error rate adds little to the shallow tree.** Both depth-3 exports split first at 4.5 days, equivalent to five or more whole days on the upper branch. On dev60 the L1 student-only tree scored 37/60, and the official tree scored 42/60 both with and without the cohort rate (macro-F1 0.689). Archived B0 scored 18/60 (macro-F1 0.175). The cohort rate changed official random-forest macro-F1 by +0.037 in cross-validation and +0.029 on dev60. The depth-5 privileged official tree reached 48/60 on dev60, with pooled training macro-F1 0.646.

**Gold favors successful prior items.** 797/1,000 responses cite a verified prior question. Of 932 distinct response–QID pairs, 835 (89.59%) were previously correct. Uniform draws from the same students’ histories, holding the official KC mix fixed, give 78.68% in expectation. On dev30, R2’s mean history scores were 3.87 / 3.14 for responses citing only correct / only wrong items (n=23 / 7). These are associations with judged teaching quality. The records provide no measure of subsequent learning.

## Population and split

RF = Recall Failure, CG = Conceptual Gap, PE = Procedural Error, and TD = Transfer Deficit. The final XES Gold answers come from `human_an_updated.jsonl`. Every row joins to one student’s 199 earlier attempts and current incorrect question by its reconstructed LongTutor key.

| Population | N | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- |
| All Gold | 1000 | 212 | 180 | 506 | 102 |
| train940 | 940 | 197 | 165 | 491 | 87 |
| dev60 | 60 | 15 | 15 | 15 | 15 |
| dev30_pure_text | 30 | 6 | 9 | 8 | 7 |
| clean28 | 28 | 6 | 8 | 8 | 6 |

Train940 is the complement of the frozen dev60 manifest. The two sets have 0 shared rows and 0 shared students. On 48/60 held-out rows the current QID also appears as a current question in train940. This holdout measures generalization to other students, with some familiar questions. Student IDs, QIDs, final diagnoses, rationales, teaching text and judge outputs are excluded from model inputs.

The pure-text subset filters frozen current questions using the saved image-marker definition. Clean28 also removes any episode where L1 matching or the reviewed L2 extension adds a prior attempt to the official count. The excluded UIDs are 6690, 6083. Dev60 balances the four classes, while the 940-row complement retains their uneven frequencies. Comparisons across these nested slices share observations.

## Diagnosis separability

Each fold fits on 752 students and predicts the other 188. The pooled five-fold score counts everyone in train940 once. Each configuration refits on all 940 students and predicts the three held-out slices. All configurations use the same shuffled stratified folds and seed 42. Training students alone determine fitted parameters, imputation medians and scaling statistics. The privileged sets separately use all attempts, including held-out students, to compute the official cohort error rate.

The trees use balanced class weights at depths 3, 4 and 5. The balanced logistic model uses standardized inputs and up to 2,000 iterations. The balanced random forest has 100 trees. All models median-impute within each fit and include a missingness indicator for the last-correct interval. Surface similarity shares its eligibility. Other estimator settings use scikit-learn 1.9.1 defaults.

| Set | Model inputs |
| --- | --- |
| S1 | L1 per-student |
| S2 | Official per-student |
| S3 | Official + cohort error |
| S4 | L1 + cohort error |

B0 dev60 comes from the complete saved GPT-5-mini low-effort run with Gemini 2.5 Flash. Its diagnosis decisions agree with the 30-item Gemini 3 Flash regrade. Dev30 and clean28 use the saved comparison. R2 reused R1’s diagnoses. All comparisons score exact diagnosis labels. Macro-F1 averages the four class F1s equally. Class columns show recall / F1. Tables display six decimals. The JSON preserves unrounded scores, confusion counts, ordered predictions, validation folds and per-fold scores.

### Strongest shortcut models by training-set cross-validation

Within each feature set, choose the highest pooled training macro-F1 among the five prespecified models. The next columns evaluate that choice on untouched students. These are empirical results for the tested classifiers. Other functions of the same features could perform better.

| Set | CV-selected model | CV macro-F1 | dev60 correct | dev60 macro-F1 | dev30 macro-F1 | clean28 macro-F1 |
| --- | --- | --- | --- | --- | --- | --- |
| S1 | Random forest | 0.682025 | 39/60 | 0.620925 | 0.692295 | 0.623913 |
| S2 | Random forest | 0.674155 | 40/60 | 0.633556 | 0.692295 | 0.623913 |
| S3 | Random forest | 0.710821 | 42/60 | 0.662922 | 0.692295 | 0.623913 |
| S4 | Random forest | 0.721430 | 42/60 | 0.677078 | 0.692295 | 0.623913 |

### Train940, five-fold out-of-fold

| Classifier | Correct / N | Accuracy | Macro-F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | unavailable | — | — | — | — | — | — |
| R1 | unavailable | — | — | — | — | — | — |
| R2 | unavailable | — | — | — | — | — | — |
| S1 Tree d=3 | 411/940 | 0.437234 | 0.500540 | 0.934010 / 0.915423 | 0.672727 / 0.693750 | 0.079430 / 0.145794 | 0.885057 / 0.247191 |
| S1 Tree d=4 | 535/940 | 0.569149 | 0.605134 | 0.918782 / 0.907268 | 0.733333 / 0.749226 | 0.344196 / 0.493431 | 0.735632 / 0.270613 |
| S1 Tree d=5 | 560/940 | 0.595745 | 0.634593 | 0.923858 / 0.926209 | 0.769697 / 0.803797 | 0.376782 / 0.526316 | 0.758621 / 0.282051 |
| S1 Logistic | 574/940 | 0.610638 | 0.590093 | 0.700508 / 0.790831 | 0.709091 / 0.672414 | 0.568228 / 0.661137 | 0.459770 / 0.235988 |
| S1 Random forest | 747/940 | 0.794681 | 0.682025 | 0.928934 / 0.917293 | 0.763636 / 0.789969 | 0.863544 / 0.848000 | 0.160920 / 0.172840 |
| S2 Tree d=3 | 503/940 | 0.535106 | 0.594695 | 0.959391 / 0.931034 | 0.696970 / 0.777027 | 0.242363 / 0.384491 | 0.919540 / 0.286225 |
| S2 Tree d=4 | 536/940 | 0.570213 | 0.609255 | 0.944162 / 0.925373 | 0.721212 / 0.753165 | 0.336049 / 0.481752 | 0.758621 / 0.276730 |
| S2 Tree d=5 | 610/940 | 0.648936 | 0.665745 | 0.949239 / 0.937343 | 0.775758 / 0.807571 | 0.476578 / 0.619048 | 0.701149 / 0.299020 |
| S2 Logistic | 601/940 | 0.639362 | 0.623051 | 0.715736 / 0.801136 | 0.769697 / 0.747059 | 0.586558 / 0.680851 | 0.517241 / 0.263158 |
| S2 Random forest | 748/940 | 0.795745 | 0.674155 | 0.944162 / 0.932331 | 0.787879 / 0.787879 | 0.859470 / 0.845691 | 0.114943 / 0.130719 |
| S3 Tree d=3 | 463/940 | 0.492553 | 0.561928 | 0.959391 / 0.931034 | 0.696970 / 0.777027 | 0.154786 / 0.262522 | 0.954023 / 0.277129 |
| S3 Tree d=4 | 558/940 | 0.593617 | 0.635011 | 0.954315 / 0.933002 | 0.775758 / 0.815287 | 0.354379 / 0.503618 | 0.781609 / 0.288136 |
| S3 Tree d=5 | 567/940 | 0.603191 | 0.646143 | 0.954315 / 0.942356 | 0.818182 / 0.841121 | 0.356415 / 0.508721 | 0.793103 / 0.292373 |
| S3 Logistic | 590/940 | 0.627660 | 0.618523 | 0.715736 / 0.803419 | 0.781818 / 0.752187 | 0.558045 / 0.657863 | 0.528736 / 0.260623 |
| S3 Random forest | 769/940 | 0.818085 | 0.710821 | 0.944162 / 0.932331 | 0.806061 / 0.810976 | 0.879837 / 0.863137 | 0.206897 / 0.236842 |
| S4 Tree d=3 | 391/940 | 0.415957 | 0.481503 | 0.934010 / 0.915423 | 0.733333 / 0.751553 | 0.000000 / 0.000000 | 0.988506 / 0.259036 |
| S4 Tree d=4 | 534/940 | 0.568085 | 0.617663 | 0.939086 / 0.918114 | 0.739394 / 0.807947 | 0.321792 / 0.470238 | 0.793103 / 0.274354 |
| S4 Tree d=5 | 560/940 | 0.595745 | 0.637124 | 0.928934 / 0.926582 | 0.769697 / 0.819355 | 0.374745 / 0.520509 | 0.758621 / 0.282051 |
| S4 Logistic | 569/940 | 0.605319 | 0.594173 | 0.705584 / 0.794286 | 0.745455 / 0.698864 | 0.537678 / 0.639225 | 0.494253 / 0.244318 |
| S4 Random forest | 774/940 | 0.823404 | 0.721430 | 0.913706 / 0.911392 | 0.800000 / 0.804878 | 0.896130 / 0.872151 | 0.252874 / 0.297297 |

### Frozen dev60

| Classifier | Correct / N | Accuracy | Macro-F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 18/60 | 0.300000 | 0.175385 | 0.000000 / 0.000000 | 0.200000 / 0.240000 | 1.000000 / 0.461538 | 0.000000 / 0.000000 |
| R1 | unavailable | — | — | — | — | — | — |
| R2 | unavailable | — | — | — | — | — | — |
| S1 Tree d=3 | 37/60 | 0.616667 | 0.549290 | 0.933333 / 0.903226 | 0.666667 / 0.740741 | 0.000000 / 0.000000 | 0.866667 / 0.553191 |
| S1 Tree d=4 | 39/60 | 0.650000 | 0.649133 | 0.800000 / 0.857143 | 0.733333 / 0.758621 | 0.333333 / 0.416667 | 0.733333 / 0.564103 |
| S1 Tree d=5 | 41/60 | 0.683333 | 0.690263 | 0.866667 / 0.896552 | 0.733333 / 0.785714 | 0.533333 / 0.533333 | 0.600000 / 0.545455 |
| S1 Logistic | 34/60 | 0.566667 | 0.580000 | 0.600000 / 0.720000 | 0.733333 / 0.733333 | 0.466667 / 0.466667 | 0.466667 / 0.400000 |
| S1 Random forest | 39/60 | 0.650000 | 0.620925 | 0.866667 / 0.896552 | 0.733333 / 0.785714 | 0.866667 / 0.590909 | 0.133333 / 0.210526 |
| S2 Tree d=3 | 42/60 | 0.700000 | 0.689224 | 1.000000 / 0.937500 | 0.666667 / 0.769231 | 0.333333 / 0.434783 | 0.800000 / 0.615385 |
| S2 Tree d=4 | 41/60 | 0.683333 | 0.676335 | 0.866667 / 0.896552 | 0.733333 / 0.758621 | 0.333333 / 0.434783 | 0.800000 / 0.615385 |
| S2 Tree d=5 | 41/60 | 0.683333 | 0.681230 | 0.933333 / 0.933333 | 0.733333 / 0.758621 | 0.400000 / 0.461538 | 0.666667 / 0.571429 |
| S2 Logistic | 34/60 | 0.566667 | 0.579453 | 0.666667 / 0.769231 | 0.733333 / 0.733333 | 0.466667 / 0.451613 | 0.400000 / 0.363636 |
| S2 Random forest | 40/60 | 0.666667 | 0.633556 | 0.933333 / 0.933333 | 0.733333 / 0.785714 | 0.866667 / 0.604651 | 0.133333 / 0.210526 |
| S3 Tree d=3 | 42/60 | 0.700000 | 0.689224 | 1.000000 / 0.937500 | 0.666667 / 0.769231 | 0.333333 / 0.434783 | 0.800000 / 0.615385 |
| S3 Tree d=4 | 42/60 | 0.700000 | 0.690728 | 0.866667 / 0.896552 | 0.800000 / 0.800000 | 0.333333 / 0.434783 | 0.800000 / 0.631579 |
| S3 Tree d=5 | 48/60 | 0.800000 | 0.800595 | 0.933333 / 0.933333 | 0.733333 / 0.785714 | 0.733333 / 0.733333 | 0.800000 / 0.750000 |
| S3 Logistic | 37/60 | 0.616667 | 0.625691 | 0.666667 / 0.800000 | 0.800000 / 0.774194 | 0.400000 / 0.428571 | 0.600000 / 0.500000 |
| S3 Random forest | 42/60 | 0.700000 | 0.662922 | 0.933333 / 0.965517 | 0.800000 / 0.827586 | 0.933333 / 0.636364 | 0.133333 / 0.222222 |
| S4 Tree d=3 | 39/60 | 0.650000 | 0.578446 | 0.933333 / 0.903226 | 0.733333 / 0.814815 | 0.000000 / 0.000000 | 0.933333 / 0.595745 |
| S4 Tree d=4 | 40/60 | 0.666667 | 0.662637 | 0.800000 / 0.857143 | 0.733333 / 0.758621 | 0.333333 / 0.434783 | 0.800000 / 0.600000 |
| S4 Tree d=5 | 47/60 | 0.783333 | 0.785718 | 0.866667 / 0.896552 | 0.733333 / 0.785714 | 0.733333 / 0.733333 | 0.800000 / 0.727273 |
| S4 Logistic | 39/60 | 0.650000 | 0.652988 | 0.600000 / 0.750000 | 0.866667 / 0.787879 | 0.466667 / 0.518519 | 0.666667 / 0.555556 |
| S4 Random forest | 42/60 | 0.700000 | 0.677078 | 0.866667 / 0.928571 | 0.800000 / 0.827586 | 0.933333 / 0.636364 | 0.200000 / 0.315789 |

### Frozen dev30 pure text

| Classifier | Correct / N | Accuracy | Macro-F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 11/30 | 0.366667 | 0.225000 | 0.000000 / 0.000000 | 0.333333 / 0.400000 | 1.000000 / 0.500000 | 0.000000 / 0.000000 |
| R1 | 11/30 | 0.366667 | 0.241667 | 0.000000 / 0.000000 | 0.444444 / 0.500000 | 0.875000 / 0.466667 | 0.000000 / 0.000000 |
| R2 | 11/30 | 0.366667 | 0.241667 | 0.000000 / 0.000000 | 0.444444 / 0.500000 | 0.875000 / 0.466667 | 0.000000 / 0.000000 |
| S1 Tree d=3 | 18/30 | 0.600000 | 0.558081 | 1.000000 / 1.000000 | 0.777778 / 0.777778 | 0.000000 / 0.000000 | 0.714286 / 0.454545 |
| S1 Tree d=4 | 20/30 | 0.666667 | 0.675919 | 0.833333 / 0.909091 | 0.777778 / 0.777778 | 0.625000 / 0.588235 | 0.428571 / 0.428571 |
| S1 Tree d=5 | 22/30 | 0.733333 | 0.692295 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 1.000000 / 0.695652 | 0.142857 / 0.250000 |
| S1 Logistic | 20/30 | 0.666667 | 0.636364 | 0.833333 / 0.909091 | 0.777778 / 0.777778 | 0.875000 / 0.636364 | 0.142857 / 0.222222 |
| S1 Random forest | 22/30 | 0.733333 | 0.692295 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 1.000000 / 0.695652 | 0.142857 / 0.250000 |
| S2 Tree d=3 | 22/30 | 0.733333 | 0.745466 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 0.625000 / 0.625000 | 0.571429 / 0.533333 |
| S2 Tree d=4 | 21/30 | 0.700000 | 0.711301 | 0.833333 / 0.909091 | 0.777778 / 0.777778 | 0.625000 / 0.625000 | 0.571429 / 0.533333 |
| S2 Tree d=5 | 21/30 | 0.700000 | 0.693248 | 1.000000 / 1.000000 | 0.777778 / 0.777778 | 0.750000 / 0.631579 | 0.285714 / 0.363636 |
| S2 Logistic | 19/30 | 0.633333 | 0.573891 | 0.833333 / 0.909091 | 0.777778 / 0.777778 | 0.875000 / 0.608696 | 0.000000 / 0.000000 |
| S2 Random forest | 22/30 | 0.733333 | 0.692295 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 1.000000 / 0.695652 | 0.142857 / 0.250000 |
| S3 Tree d=3 | 22/30 | 0.733333 | 0.745466 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 0.625000 / 0.625000 | 0.571429 / 0.533333 |
| S3 Tree d=4 | 22/30 | 0.733333 | 0.736906 | 0.833333 / 0.909091 | 0.888889 / 0.842105 | 0.625000 / 0.625000 | 0.571429 / 0.571429 |
| S3 Tree d=5 | 24/30 | 0.800000 | 0.806760 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 0.875000 / 0.736842 | 0.571429 / 0.666667 |
| S3 Logistic | 20/30 | 0.666667 | 0.661483 | 0.833333 / 0.909091 | 0.777778 / 0.736842 | 0.750000 / 0.600000 | 0.285714 / 0.400000 |
| S3 Random forest | 22/30 | 0.733333 | 0.692295 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 1.000000 / 0.695652 | 0.142857 / 0.250000 |
| S4 Tree d=3 | 20/30 | 0.666667 | 0.608586 | 1.000000 / 1.000000 | 0.888889 / 0.888889 | 0.000000 / 0.000000 | 0.857143 / 0.545455 |
| S4 Tree d=4 | 21/30 | 0.700000 | 0.711301 | 0.833333 / 0.909091 | 0.777778 / 0.777778 | 0.625000 / 0.625000 | 0.571429 / 0.533333 |
| S4 Tree d=5 | 24/30 | 0.800000 | 0.806760 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 0.875000 / 0.736842 | 0.571429 / 0.666667 |
| S4 Logistic | 22/30 | 0.733333 | 0.730303 | 0.833333 / 0.909091 | 0.888889 / 0.800000 | 0.750000 / 0.666667 | 0.428571 / 0.545455 |
| S4 Random forest | 22/30 | 0.733333 | 0.692295 | 1.000000 / 1.000000 | 0.777778 / 0.823529 | 1.000000 / 0.695652 | 0.142857 / 0.250000 |

### Frozen clean28

| Classifier | Correct / N | Accuracy | Macro-F1 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 11/28 | 0.392857 | 0.240476 | 0.000000 / 0.000000 | 0.375000 / 0.428571 | 1.000000 / 0.533333 | 0.000000 / 0.000000 |
| R1 | 11/28 | 0.392857 | 0.258333 | 0.000000 / 0.000000 | 0.500000 / 0.533333 | 0.875000 / 0.500000 | 0.000000 / 0.000000 |
| R2 | 11/28 | 0.392857 | 0.258333 | 0.000000 / 0.000000 | 0.500000 / 0.533333 | 0.875000 / 0.500000 | 0.000000 / 0.000000 |
| S1 Tree d=3 | 17/28 | 0.607143 | 0.569048 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 0.000000 / 0.000000 | 0.833333 / 0.476190 |
| S1 Tree d=4 | 19/28 | 0.678571 | 0.686407 | 0.833333 / 0.909091 | 0.750000 / 0.750000 | 0.625000 / 0.625000 | 0.500000 / 0.461538 |
| S1 Tree d=5 | 20/28 | 0.714286 | 0.623913 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 1.000000 / 0.695652 | 0.000000 / 0.000000 |
| S1 Logistic | 18/28 | 0.642857 | 0.573864 | 0.833333 / 0.909091 | 0.750000 / 0.750000 | 0.875000 / 0.636364 | 0.000000 / 0.000000 |
| S1 Random forest | 20/28 | 0.714286 | 0.623913 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 1.000000 / 0.695652 | 0.000000 / 0.000000 |
| S2 Tree d=3 | 20/28 | 0.714286 | 0.721635 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 0.625000 / 0.625000 | 0.500000 / 0.461538 |
| S2 Tree d=4 | 19/28 | 0.678571 | 0.686407 | 0.833333 / 0.909091 | 0.750000 / 0.750000 | 0.625000 / 0.625000 | 0.500000 / 0.461538 |
| S2 Tree d=5 | 20/28 | 0.714286 | 0.707895 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 0.750000 / 0.631579 | 0.333333 / 0.400000 |
| S2 Logistic | 18/28 | 0.642857 | 0.573864 | 0.833333 / 0.909091 | 0.750000 / 0.750000 | 0.875000 / 0.636364 | 0.000000 / 0.000000 |
| S2 Random forest | 20/28 | 0.714286 | 0.623913 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 1.000000 / 0.695652 | 0.000000 / 0.000000 |
| S3 Tree d=3 | 20/28 | 0.714286 | 0.721635 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 0.625000 / 0.625000 | 0.500000 / 0.461538 |
| S3 Tree d=4 | 20/28 | 0.714286 | 0.714405 | 0.833333 / 0.909091 | 0.875000 / 0.823529 | 0.625000 / 0.625000 | 0.500000 / 0.500000 |
| S3 Tree d=5 | 22/28 | 0.785714 | 0.784211 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 0.875000 / 0.736842 | 0.500000 / 0.600000 |
| S3 Logistic | 18/28 | 0.642857 | 0.616243 | 0.833333 / 0.909091 | 0.750000 / 0.705882 | 0.750000 / 0.600000 | 0.166667 / 0.250000 |
| S3 Random forest | 20/28 | 0.714286 | 0.623913 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 1.000000 / 0.695652 | 0.000000 / 0.000000 |
| S4 Tree d=3 | 18/28 | 0.642857 | 0.593750 | 1.000000 / 1.000000 | 0.875000 / 0.875000 | 0.000000 / 0.000000 | 0.833333 / 0.500000 |
| S4 Tree d=4 | 19/28 | 0.678571 | 0.686407 | 0.833333 / 0.909091 | 0.750000 / 0.750000 | 0.625000 / 0.625000 | 0.500000 / 0.461538 |
| S4 Tree d=5 | 22/28 | 0.785714 | 0.784211 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 0.875000 / 0.736842 | 0.500000 / 0.600000 |
| S4 Logistic | 20/28 | 0.714286 | 0.699495 | 0.833333 / 0.909091 | 0.875000 / 0.777778 | 0.750000 / 0.666667 | 0.333333 / 0.444444 |
| S4 Random forest | 20/28 | 0.714286 | 0.623913 | 1.000000 / 1.000000 | 0.750000 / 0.800000 | 1.000000 / 0.695652 | 0.000000 / 0.000000 |

### Change in macro-F1 from adding the cohort error rate

Each cell subtracts the same estimator’s score without the cohort rate from its score with that rate. Both configurations use identical rows, labels and KC matching.

| Pair and model | CV train940 | dev60 | dev30 pure text | clean28 |
| --- | --- | --- | --- | --- |
| S3-S2 Tree d=3 | -0.032767 | +0.000000 | +0.000000 | +0.000000 |
| S3-S2 Tree d=4 | +0.025756 | +0.014393 | +0.025606 | +0.027998 |
| S3-S2 Tree d=5 | -0.019603 | +0.119365 | +0.113511 | +0.076316 |
| S3-S2 Logistic | -0.004528 | +0.046238 | +0.087592 | +0.042380 |
| S3-S2 Random forest | +0.036666 | +0.029366 | +0.000000 | +0.000000 |
| S4-S1 Tree d=3 | -0.019037 | +0.029157 | +0.050505 | +0.024702 |
| S4-S1 Tree d=4 | +0.012529 | +0.013503 | +0.035382 | +0.000000 |
| S4-S1 Tree d=5 | +0.002531 | +0.095455 | +0.114464 | +0.160297 |
| S4-S1 Logistic | +0.004081 | +0.072988 | +0.093939 | +0.125631 |
| S4-S1 Random forest | +0.039404 | +0.056152 | +0.000000 | +0.000000 |

### Depth-3 decision rules

The following are the full scikit-learn exports from the 940-row fits, including every leaf and 17 decimal places on each split threshold.

**S1 · L1 per-student**

```text
|--- L1_related_last_correct_interval_days <= 4.50000000000000000
|   |--- L1_related_concept_acc <= 0.50999999046325684
|   |   |--- L1_recent_same_kc_streak <= 4.50000000000000000
|   |   |   |--- class: CG
|   |   |--- L1_recent_same_kc_streak >  4.50000000000000000
|   |   |   |--- class: PE
|   |--- L1_related_concept_acc >  0.50999999046325684
|   |   |--- L1_related_concept_count <= 5.50000000000000000
|   |   |   |--- class: CG
|   |   |--- L1_related_concept_count >  5.50000000000000000
|   |   |   |--- class: TD
|--- L1_related_last_correct_interval_days >  4.50000000000000000
|   |--- L1_related_concept_acc <= 0.60500001907348633
|   |   |--- L1_related_concept_acc <= 0.56499999761581421
|   |   |   |--- class: CG
|   |   |--- L1_related_concept_acc >  0.56499999761581421
|   |   |   |--- class: CG
|   |--- L1_related_concept_acc >  0.60500001907348633
|   |   |--- L1_related_concept_acc <= 0.79500001668930054
|   |   |   |--- class: RF
|   |   |--- L1_related_concept_acc >  0.79500001668930054
|   |   |   |--- class: RF
```

**S3 · Official + cohort error**

```text
|--- official_related_last_correct_interval_days <= 4.50000000000000000
|   |--- official_related_concept_acc <= 0.50999999046325684
|   |   |--- official_surface_similarity_to_last_correct_same_kc <= 0.28689175844192505
|   |   |   |--- class: CG
|   |   |--- official_surface_similarity_to_last_correct_same_kc >  0.28689175844192505
|   |   |   |--- class: PE
|   |--- official_related_concept_acc >  0.50999999046325684
|   |   |--- official_related_concept_count <= 48.50000000000000000
|   |   |   |--- class: TD
|   |   |--- official_related_concept_count >  48.50000000000000000
|   |   |   |--- class: PE
|--- official_related_last_correct_interval_days >  4.50000000000000000
|   |--- official_related_concept_acc <= 0.60500001907348633
|   |   |--- official_related_concept_acc <= 0.56499999761581421
|   |   |   |--- class: CG
|   |   |--- official_related_concept_acc >  0.56499999761581421
|   |   |   |--- class: CG
|   |--- official_related_concept_acc >  0.60500001907348633
|   |   |--- official_related_concept_acc <= 0.79500001668930054
|   |   |   |--- class: RF
|   |   |--- official_related_concept_acc >  0.79500001668930054
|   |   |   |--- class: RF
```


## Explicit rules in Gold rationales

Each cell counts final Gold reasons containing the expression at least once and gives the percentage of that diagnosis. Patterns can overlap. A mention can describe, question or reject a condition. In particular, 未练习 can describe a gap after prior success. Numeric proximity records lexical evidence and can also catch a nearby number with a different referent. The JSON includes occurrence counts, row memberships and matched excerpts.

| Pattern | Matching rows / 1,000 | RF | CG | PE | TD |
| --- | --- | --- | --- | --- | --- |
| field_related_concept_acc | 180 | 31/212 (14.62%) | 42/180 (23.33%) | 85/506 (16.80%) | 22/102 (21.57%) |
| field_related_concept_count | 15 | 1/212 (0.47%) | 14/180 (7.78%) | 0/506 (0.00%) | 0/102 (0.00%) |
| field_recent_acc | 47 | 6/212 (2.83%) | 9/180 (5.00%) | 28/506 (5.53%) | 4/102 (3.92%) |
| field_cur_question_error_rate | 4 | 0/212 (0.00%) | 4/180 (2.22%) | 0/506 (0.00%) | 0/102 (0.00%) |
| field_related_last_correct_interval_days | 9 | 7/212 (3.30%) | 0/180 (0.00%) | 1/506 (0.20%) | 1/102 (0.98%) |
| field_overall_acc | 3 | 0/212 (0.00%) | 2/180 (1.11%) | 1/506 (0.20%) | 0/102 (0.00%) |
| literal_全局错误率 | 25 | 0/212 (0.00%) | 11/180 (6.11%) | 13/506 (2.57%) | 1/102 (0.98%) |
| literal_全网错误率 | 8 | 1/212 (0.47%) | 1/180 (0.56%) | 6/506 (1.19%) | 0/102 (0.00%) |
| accuracy_words | 834 | 203/212 (95.75%) | 138/180 (76.67%) | 421/506 (83.20%) | 72/102 (70.59%) |
| error_rate_words | 174 | 23/212 (10.85%) | 35/180 (19.44%) | 115/506 (22.73%) | 1/102 (0.98%) |
| cohort_error_words | 111 | 8/212 (3.77%) | 29/180 (16.11%) | 73/506 (14.43%) | 1/102 (0.98%) |
| practice_count_words | 34 | 2/212 (0.94%) | 32/180 (17.78%) | 0/506 (0.00%) | 0/102 (0.00%) |
| numbered_attempts | 39 | 19/212 (8.96%) | 9/180 (5.00%) | 10/506 (1.98%) | 1/102 (0.98%) |
| accuracy_with_number | 891 | 206/212 (97.17%) | 145/180 (80.56%) | 461/506 (91.11%) | 79/102 (77.45%) |
| error_rate_with_number | 166 | 22/212 (10.38%) | 33/180 (18.33%) | 110/506 (21.74%) | 1/102 (0.98%) |
| Cold Start | 17 | 0/212 (0.00%) | 17/180 (9.44%) | 0/506 (0.00%) | 0/102 (0.00%) |
| 冷启动 | 36 | 0/212 (0.00%) | 36/180 (20.00%) | 0/506 (0.00%) | 0/102 (0.00%) |
| 练习次数为0 | 8 | 0/212 (0.00%) | 8/180 (4.44%) | 0/506 (0.00%) | 0/102 (0.00%) |
| 第一次接触 | 2 | 0/212 (0.00%) | 2/180 (1.11%) | 0/506 (0.00%) | 0/102 (0.00%) |
| 首次接触 | 4 | 0/212 (0.00%) | 4/180 (2.22%) | 0/506 (0.00%) | 0/102 (0.00%) |
| 未练习 | 42 | 42/212 (19.81%) | 0/180 (0.00%) | 0/506 (0.00%) | 0/102 (0.00%) |
| zero_practice_count | 18 | 0/212 (0.00%) | 18/180 (10.00%) | 0/506 (0.00%) | 0/102 (0.00%) |
| numeric_days | 279 | 212/212 (100.00%) | 10/180 (5.56%) | 46/506 (9.09%) | 11/102 (10.78%) |
| 天前 | 42 | 13/212 (6.13%) | 3/180 (1.67%) | 21/506 (4.15%) | 5/102 (4.90%) |
| elapsed_numeric_days | 151 | 147/212 (69.34%) | 4/180 (2.22%) | 0/506 (0.00%) | 0/102 (0.00%) |
| 超过_any_context | 33 | 29/212 (13.68%) | 2/180 (1.11%) | 1/506 (0.20%) | 1/102 (0.98%) |
| literal_greater_than_4_days | 39 | 37/212 (17.45%) | 0/180 (0.00%) | 2/506 (0.40%) | 0/102 (0.00%) |
| explicit_four_day_cutoff | 86 | 84/212 (39.62%) | 0/180 (0.00%) | 2/506 (0.40%) | 0/102 (0.00%) |
| explicit_accuracy_cutoff | 18 | 1/212 (0.47%) | 11/180 (6.11%) | 5/506 (0.99%) | 1/102 (0.98%) |
| rule_language | 25 | 19/212 (8.96%) | 6/180 (3.33%) | 0/506 (0.00%) | 0/102 (0.00%) |
| any_named_feature | 236 | 42/212 (19.81%) | 61/180 (33.89%) | 106/506 (20.95%) | 27/102 (26.47%) |
| any_requested_cold_phrase | 96 | 42/212 (19.81%) | 54/180 (30.00%) | 0/506 (0.00%) | 0/102 (0.00%) |
| any_documented_cutoff | 103 | 84/212 (39.62%) | 11/180 (6.11%) | 7/506 (1.38%) | 1/102 (0.98%) |

### Rationale search expressions

Expressions use Python Unicode case-insensitive search on the original text. The three unions at the end combine the named component expressions.

```text
field_related_concept_acc    (?<![A-Za-z0-9_])related_concept_acc(?![A-Za-z0-9_])
field_related_concept_count    (?<![A-Za-z0-9_])related_concept_count(?![A-Za-z0-9_])
field_recent_acc    (?<![A-Za-z0-9_])recent_acc(?![A-Za-z0-9_])
field_cur_question_error_rate    (?<![A-Za-z0-9_])cur_question_error_rate(?![A-Za-z0-9_])
field_related_last_correct_interval_days    (?<![A-Za-z0-9_])related_last_correct_interval_days(?![A-Za-z0-9_])
field_overall_acc    (?<![A-Za-z0-9_])overall_acc(?![A-Za-z0-9_])
literal_全局错误率    全局错误率
literal_全网错误率    全网错误率
accuracy_words    正确率|准确率|命中率|accuracy
error_rate_words    错误率|出错率|错题率|error[_\s-]*rate
cohort_error_words    (?:全局|全网|全站|全球|全员|全平台|全体)(?:的|学生|用户|平均|高|低){0,3}(?:错误率|出错率)|cur_question_error_rate
practice_count_words    (?:练习|尝试|作答|答题|训练|做题)(?:总)?次数|related_concept_count
numbered_attempts    (?:共|累计|练习|尝试|作答|训练|历史|总计|一共)\s*(?:了|过|有|为)?\s*\d+\s*(?:次|道|题)|\d+\s*次(?:练习|尝试|作答|训练)
accuracy_with_number    (?:正确率|准确率|related_concept_acc|recent_acc|overall_acc)[^\d。！？；\n]{0,14}\d+(?:\.\d+)?\s*[%％]?
error_rate_with_number    (?:错误率|出错率|错题率|error[_\s-]*rate)[^\d。！？；\n]{0,14}\d+(?:\.\d+)?\s*[%％]?
Cold Start    cold\s*start
冷启动    冷启动
练习次数为0    练习次数为\s*0零（归档引用）
第一次接触    第一次接触
首次接触    首次接触
未练习    未练习
zero_practice_count    (?:练习|作答|尝试|训练|答题)(?:总)?次数\s*(?:为|是|等于|[:：=])?\s*0零（归档引用）
numeric_days    \d+\s*天
天前    天前
elapsed_numeric_days    已过去(?:了)?\s*\d+\s*天
超过_any_context    超过
literal_greater_than_4_days    [>＞]\s*4\s*天
explicit_four_day_cutoff    (?:[><≥≤＞＜]=?|超过|远超|超出|大于|小于|低于|少于|不足|长于|短于)\s*了?\s*(?:4|四)\s*天|(?<!\d)(?:4|四)\s*天[的以内外长短间隔遗忘记忆]{0,6}(?:阈值|临界)|(?:阈值|临界值)[（(：:\s]*(?:4|四)\s*天
explicit_accuracy_cutoff    (?:[><≥≤＞＜]=?|超过|高于|低于|小于|大于|不足)\s*(?:50\s*[%％]|80\s*[%％]|0\.58（归档引用）)|(?:50|80)\s*[%％](?:的)?阈值
rule_language    决策矩阵|判定矩阵|决策规则|诊断规则|阈值|临界值|decision\s+matrix|threshold
any_named_feature    (?:(?<![A-Za-z0-9_])related_concept_acc(?![A-Za-z0-9_]))|(?:(?<![A-Za-z0-9_])related_concept_count(?![A-Za-z0-9_]))|(?:(?<![A-Za-z0-9_])recent_acc(?![A-Za-z0-9_]))|(?:(?<![A-Za-z0-9_])cur_question_error_rate(?![A-Za-z0-9_]))|(?:(?<![A-Za-z0-9_])related_last_correct_interval_days(?![A-Za-z0-9_]))|(?:(?<![A-Za-z0-9_])overall_acc(?![A-Za-z0-9_]))
any_requested_cold_phrase    (?:cold\s*start)|(?:冷启动)|(?:练习次数为\s*0零（归档引用）)|(?:第一次接触)|(?:首次接触)|(?:未练习)
any_documented_cutoff    (?:(?:[><≥≤＞＜]=?|超过|远超|超出|大于|小于|低于|少于|不足|长于|短于)\s*了?\s*(?:4|四)\s*天|(?<!\d)(?:4|四)\s*天[的以内外长短间隔遗忘记忆]{0,6}(?:阈值|临界)|(?:阈值|临界值)[（(：:\s]*(?:4|四)\s*天)|(?:(?:[><≥≤＞＜]=?|超过|高于|低于|小于|大于|不足)\s*(?:50\s*[%％]|80\s*[%％]|0\.58（归档引用）)|(?:50|80)\s*[%％](?:的)?阈值)
```

### Examples of matched text

> 公开版省略逐项记录。

### Concordance with the annotation decision matrix

The released annotation prompt specifies RF when prior accuracy exceeds 80% and the interval exceeds four days, and CG when prior accuracy is below 50% or the KC is new. We apply these strict inequalities to the rounded related accuracy and integer interval, taking zero prior related attempts as a new KC. The two predicates are disjoint. The table shows agreement without fitting a classifier. PE and TD additionally depend on question attributes in the prompt. [LongTutor annotation decision matrix](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/gpt_memory_diagnose.py)

| Sample | KC | Predicate | Triggered | Gold in class | True positives | Precision | Recall |
| --- | --- | --- | --- | --- | --- | --- | --- |
| gold1000 | official | RF | 138 | 212 | 138 | 1.0000 | 0.6509 |
| gold1000 | official | CG | 98 | 180 | 97 | 0.9898 | 0.5389 |
| gold1000 | L1 | RF | 133 | 212 | 133 | 1.0000 | 0.6274 |
| gold1000 | L1 | CG | 82 | 180 | 81 | 0.9878 | 0.4500 |
| dev60 | official | RF | 10 | 15 | 10 | 1.0000 | 0.6667 |
| dev60 | official | CG | 10 | 15 | 10 | 1.0000 | 0.6667 |
| dev60 | L1 | RF | 10 | 15 | 10 | 1.0000 | 0.6667 |
| dev60 | L1 | CG | 9 | 15 | 9 | 1.0000 | 0.6000 |

## Teaching citations and positive transfer

The released Gold teaching and saved R2 teaching both use bracketed numeric IDs, such as `[1366]` and `[3812]`. The parser matches `\[(\d+)\]` in the teaching text. Bare numbers, memory answers, rationales and R2’s separate anchor selection field do not count. Each eligible QID must occur in the same student's preceding 199 turns.

The primary unit is a distinct QID within each response, following run_rivals_dev30.citation_metrics. Occurrence-weighted results retain every bracket mention. Latest sequence position for each cited QID across 199 prior turns. Exclude current QID, including if previously attempted. 1 turn ago = immediately preceding. Days are floored 24-hour elapsed intervals. Length is Python len(content), including whitespace.

### Response coverage and length

Percentages in this table use all responses in each row. A mixed response cites at least one correct and one wrong prior item. None/invalid includes responses with only the current QID.

| Group | N | ≥1 valid | Only correct | Only wrong | Mixed | None/invalid | Median characters |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Gold 1,000 | 1000 | 797 (79.70%) | 723 (72.30%) | 60 (6.00%) | 14 (1.40%) | 203 (20.30%) | 224 |
| RF | 212 | 148 (69.81%) | 142 (66.98%) | 6 (2.83%) | 0 (0.00%) | 64 (30.19%) | 202.5 |
| CG | 180 | 109 (60.56%) | 66 (36.67%) | 39 (21.67%) | 4 (2.22%) | 71 (39.44%) | 227.5 |
| PE | 506 | 443 (87.55%) | 422 (83.40%) | 11 (2.17%) | 10 (1.98%) | 63 (12.45%) | 234 |
| TD | 102 | 97 (95.10%) | 93 (91.18%) | 4 (3.92%) | 0 (0.00%) | 5 (4.90%) | 213 |
| Gold dev30 | 30 | 23 (76.67%) | 21 (70.00%) | 2 (6.67%) | 0 (0.00%) | 7 (23.33%) | 228 |
| R2 dev30 | 30 | 30 (100.00%) | 23 (76.67%) | 7 (23.33%) | 0 (0.00%) | 0 (0.00%) | 527 |

### Outcomes of cited prior items

| Group | Distinct valid | Correct | Wrong | Valid mentions | Correct mentions | Wrong mentions | Current mentions excluded | Invalid mentions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Gold 1,000 | 932 | 835 (89.59%) | 97 (10.41%) | 974 | 876 (89.94%) | 98 (10.06%) | 101 | 1 |
| RF | 183 | 176 (96.17%) | 7 (3.83%) | 184 | 177 (96.20%) | 7 (3.80%) | 17 | 1 |
| CG | 139 | 78 (56.12%) | 61 (43.88%) | 139 | 78 (56.12%) | 61 (43.88%) | 23 | 0 |
| PE | 506 | 481 (95.06%) | 25 (4.94%) | 511 | 486 (95.11%) | 25 (4.89%) | 49 | 0 |
| TD | 104 | 100 (96.15%) | 4 (3.85%) | 140 | 135 (96.43%) | 5 (3.57%) | 12 | 0 |
| Gold dev30 | 26 | 23 (88.46%) | 3 (11.54%) | 28 | 25 (89.29%) | 3 (10.71%) | 0 | 0 |
| R2 dev30 | 30 | 23 (76.67%) | 7 (23.33%) | 69 | 51 (73.91%) | 18 (26.09%) | 0 | 0 |

Gold contains 1,076 bracket mentions across 810 responses. Of 932 distinct valid anchors, 16 have multiple prior attempts and 4 have both prior outcomes. A citation identifies a question without necessarily identifying its attempt.

The released draft and optimization prompts display the officially related history and explicitly surface the most recent correct related problem. Among 953 Gold responses with an eligible noncurrent QID in that field, 544 (57.08%) cite it. This matches question identities even if a question was attempted more than once. The prompts also ask for a reference to past behavior. This construction helps explain why Gold anchors concentrate within the official KC match. [Annotation prompts](https://github.com/liano3/LongTutor/blob/ba40af3b9e976f5960c42a15a645c0e9c3a7d718/scripts/gpt_memory_diagnose.py)

### Correctness relative to available prior items

For each student, split distinct prior noncurrent QIDs into two pools by any official segment overlap with the current question. Use the latest student outcome for each QID. Within each pool with k distinct cited QIDs, uniform sampling of k QIDs without replacement gives expected correct count k × available correct / available. Sum expected counts and observed counts across the same pools and divide both by the same sum of k. Pools with zero selections contribute zero to both counts. Empty pools have zero selections. A group with no eligible selections has undefined percentages.

| Group | Official KC pool | Citing responses | Selected QIDs | Observed correct | Expected correct | Observed % | Expected % | Difference (pp) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Gold 1,000 | both | 797 | 932 | 835 | 733.314779 | 89.592275 | 78.681843 | 10.910431 |
| RF | both | 148 | 183 | 176 | 157.662449 | 96.174863 | 86.154344 | 10.020519 |
| CG | both | 109 | 139 | 78 | 67.398968 | 56.115108 | 48.488466 | 7.626642 |
| PE | both | 443 | 506 | 481 | 422.531686 | 95.059289 | 83.504286 | 11.555003 |
| TD | both | 97 | 104 | 100 | 85.721675 | 96.153846 | 82.424687 | 13.729159 |
| Gold dev30 | both | 23 | 26 | 23 | 19.569235 | 88.461538 | 75.266288 | 13.195251 |
| Gold dev30 | related | 23 | 26 | 23 | 19.569235 | 88.461538 | 75.266288 | 13.195251 |
| Gold dev30 | different | 0 | 0 | 0 | 0 | — | — | — |
| R2 dev30 | both | 30 | 30 | 23 | 21.711993 | 76.666667 | 72.37331 | 4.293357 |
| R2 dev30 | related | 27 | 27 | 20 | 19.567013 | 74.074074 | 72.47042 | 1.603654 |
| R2 dev30 | different | 3 | 3 | 3 | 2.14498 | 100 | 71.499322 | 28.500678 |

The combined comparison holds each response’s citation count and its mix of related and different-KC anchors fixed. A positive difference means its selected anchors were more often correct than uniform selection from the corresponding histories would predict. This descriptive comparison does not control for recency, question content or instructional suitability.

### Recency and KC relationship of valid anchors

Exact leaf = any shared terminal tag from the bank paths. Other shared segment = at least one shared root-excluded segment with no shared leaf. Different = no such overlap. Run once on stripped raw segments and once with L1 applied separately to each nonempty tag.

| Group | Unit | Turns ago, median | Days ago, median | Official exact leaf | Official sibling/parent | Official different | L1 exact leaf | L1 sibling/parent | L1 different |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Gold 1,000 | Distinct QIDs | 2 | 0 | 492 (52.79%) | 440 (47.21%) | 0 (0.00%) | 492 (52.79%) | 440 (47.21%) | 0 (0.00%) |
| Gold 1,000 | Mentions | 2 | 0 | 518 (53.18%) | 456 (46.82%) | 0 (0.00%) | 518 (53.18%) | 456 (46.82%) | 0 (0.00%) |
| RF | Distinct QIDs | 25 | 29 | 68 (37.16%) | 115 (62.84%) | 0 (0.00%) | 68 (37.16%) | 115 (62.84%) | 0 (0.00%) |
| RF | Mentions | 26 | 29 | 69 (37.50%) | 115 (62.50%) | 0 (0.00%) | 69 (37.50%) | 115 (62.50%) | 0 (0.00%) |
| CG | Distinct QIDs | 3 | 0 | 60 (43.17%) | 79 (56.83%) | 0 (0.00%) | 60 (43.17%) | 79 (56.83%) | 0 (0.00%) |
| CG | Mentions | 3 | 0 | 60 (43.17%) | 79 (56.83%) | 0 (0.00%) | 60 (43.17%) | 79 (56.83%) | 0 (0.00%) |
| PE | Distinct QIDs | 2 | 0 | 308 (60.87%) | 198 (39.13%) | 0 (0.00%) | 308 (60.87%) | 198 (39.13%) | 0 (0.00%) |
| PE | Mentions | 2 | 0 | 310 (60.67%) | 201 (39.33%) | 0 (0.00%) | 310 (60.67%) | 201 (39.33%) | 0 (0.00%) |
| TD | Distinct QIDs | 1 | 0 | 56 (53.85%) | 48 (46.15%) | 0 (0.00%) | 56 (53.85%) | 48 (46.15%) | 0 (0.00%) |
| TD | Mentions | 1 | 0 | 79 (56.43%) | 61 (43.57%) | 0 (0.00%) | 79 (56.43%) | 61 (43.57%) | 0 (0.00%) |
| Gold dev30 | Distinct QIDs | 2 | 0 | 13 (50.00%) | 13 (50.00%) | 0 (0.00%) | 13 (50.00%) | 13 (50.00%) | 0 (0.00%) |
| Gold dev30 | Mentions | 1.5 | 0 | 15 (53.57%) | 13 (46.43%) | 0 (0.00%) | 15 (53.57%) | 13 (46.43%) | 0 (0.00%) |
| R2 dev30 | Distinct QIDs | 3 | 0 | 18 (60.00%) | 9 (30.00%) | 3 (10.00%) | 19 (63.33%) | 9 (30.00%) | 2 (6.67%) |
| R2 dev30 | Mentions | 3 | 0 | 46 (66.67%) | 18 (26.09%) | 5 (7.25%) | 48 (69.57%) | 18 (26.09%) | 3 (4.35%) |

### R2 judge scores by outcome of the cited prior item

Saved per-item judge dimensions on 1–5 scale. T-Avg is the arithmetic mean of history, strategy, coherence and comprehension. The saved overall_score is separate.

| Response stratum | N | History | Strategy | Coherence | Comprehension | Judge overall | T-Avg |
| --- | --- | --- | --- | --- | --- | --- | --- |
| only correct | 23 | 3.869565 | 3.652174 | 3.217391 | 2.956522 | 3.304348 | 3.423913 |
| only wrong | 7 | 3.142857 | 3.285714 | 2.857143 | 2.142857 | 2.857143 | 2.857143 |
| mixed | 0 | — | — | — | — | — | — |
| none or invalid | 0 | — | — | — | — | — | — |

Each judge mean gives equal weight to each response. The archive provides the five rubric fields above. T-Avg reproduces its four-dimension teaching average. The score differences describe these frozen items. Anchor correctness was not randomized, and topic, diagnosis and the rest of the teaching response can differ between the groups.

### Archived teaching baselines

Each mean uses the same Gemini 3 Flash Preview judge and the matching saved responses on the specified slice. The stored overall score and four-dimension teaching average are reported separately.

| Slice | Arm | N | History | Strategy | Judge overall | T-Avg |
| --- | --- | --- | --- | --- | --- | --- |
| dev30_pure_text | B0 | 30 | 1.0000 | 1.9667 | 1.7667 | 2.0167 |
| dev30_pure_text | R1 | 30 | 1.0000 | 1.9000 | 1.6333 | 1.8917 |
| dev30_pure_text | R2 | 30 | 3.7000 | 3.5667 | 3.2000 | 3.2917 |
| clean28 | B0 | 28 | 1.0000 | 1.9286 | 1.7143 | 1.9821 |
| clean28 | R1 | 28 | 1.0000 | 1.8929 | 1.6071 | 1.8839 |
| clean28 | R2 | 28 | 3.6429 | 3.5714 | 3.1429 | 3.2411 |

## Feature distributions across Gold

RF has a median interval of 23.5 days since the most recent official-KC success. PE and TD both have a median of zero and an interquartile range of 0–0 days. CG has median related accuracy 0.45, compared with 0.86 for PE and 0.85 for TD. All 46 missing official intervals occur in CG.

The official XES matcher splits each KC path on `----`, skips the root, strips each remaining segment, and accepts any shared segment at any depth. L1 applies the existing audit’s Unicode NFKC normalization to each segment, removing 的, whitespace and Unicode punctuation, then compares nonempty segments. Each of the 199 prior attempts can count once, including repeated QIDs. Recent accuracy uses the last 10 attempts. Accuracies and cohort error rates use the upstream two-decimal rounding. Accuracy is zero for an empty related history.

The interval counts whole elapsed days since the most recent correct related turn. Later positions break timestamp ties. The signed streak counts consecutive identical outcomes at the end of the related-attempt subsequence, positive for correct, negative for wrong and zero for no match. Three binary last-attempt indicators also give the categorical shares. Stem similarity is Jaccard over sets of character bigrams and trigrams after NFKC and whitespace collapsing. It compares current and last-correct related question content, including any literal LaTeX or image placeholders. Missing anchors or empty n-gram sets give null. The image flag uses `question_\d+-image_\d+` in the entire rendered current question, including options.

All percentiles use linear interpolation over non-null values. The final column gives the number and share of ones for binary indicators. Each class contributes its full Gold population before any split.

### Group A · Student history and current question

| Feature | Class | N | Non-null | Null % | Median | p25–p75 | p10–p90 | Ones (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| recent_acc | RF | 212 | 212 | 0.00% | 0.8 | 0.7–0.9 | 0.6–1 | — |
| recent_acc | CG | 180 | 180 | 0.00% | 0.6 | 0.4–0.8 | 0.2–0.9 | — |
| recent_acc | PE | 506 | 506 | 0.00% | 0.9 | 0.7–1 | 0.6–1 | — |
| recent_acc | TD | 102 | 102 | 0.00% | 0.8 | 0.7–1 | 0.6–1 | — |
| overall_acc | RF | 212 | 212 | 0.00% | 0.82 | 0.75–0.9 | 0.671–0.939 | — |
| overall_acc | CG | 180 | 180 | 0.00% | 0.68 | 0.58–0.795 | 0.439–0.88 | — |
| overall_acc | PE | 506 | 506 | 0.00% | 0.84 | 0.76–0.91 | 0.68–0.94 | — |
| overall_acc | TD | 102 | 102 | 0.00% | 0.83 | 0.74–0.88 | 0.671–0.92 | — |
| has_image_marker | RF | 212 | 212 | 0.00% | 0 | 0–1 | 0–1 | 85 (40.09%) |
| has_image_marker | CG | 180 | 180 | 0.00% | 0 | 0–1 | 0–1 | 69 (38.33%) |
| has_image_marker | PE | 506 | 506 | 0.00% | 0 | 0–1 | 0–1 | 178 (35.18%) |
| has_image_marker | TD | 102 | 102 | 0.00% | 1 | 0–1 | 0–1 | 57 (55.88%) |
| official_related_concept_count | RF | 212 | 212 | 0.00% | 22.5 | 11–42.5 | 3–63.9 | — |
| official_related_concept_count | CG | 180 | 180 | 0.00% | 8 | 2–20 | 0–36.3 | — |
| official_related_concept_count | PE | 506 | 506 | 0.00% | 24 | 11–45 | 6–65 | — |
| official_related_concept_count | TD | 102 | 102 | 0.00% | 21 | 11–32 | 7–44.9 | — |
| official_related_concept_acc | RF | 212 | 212 | 0.00% | 0.87 | 0.7775–0.98 | 0.67–1 | — |
| official_related_concept_acc | CG | 180 | 180 | 0.00% | 0.45 | 0–0.6425 | 0–0.812 | — |
| official_related_concept_acc | PE | 506 | 506 | 0.00% | 0.86 | 0.75–0.94 | 0.64–1 | — |
| official_related_concept_acc | TD | 102 | 102 | 0.00% | 0.85 | 0.7325–0.93 | 0.604–1 | — |
| official_related_last_correct_interval_days | RF | 212 | 212 | 0.00% | 23.5 | 7–54 | 6–109 | — |
| official_related_last_correct_interval_days | CG | 180 | 134 | 25.56% | 3 | 0–41 | 0–108.3 | — |
| official_related_last_correct_interval_days | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–0 | — |
| official_related_last_correct_interval_days | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–0 | — |
| official_recent_same_kc_streak | RF | 212 | 212 | 0.00% | 2 | -1–6.25 | -1–17 | — |
| official_recent_same_kc_streak | CG | 180 | 180 | 0.00% | -1 | -2–1 | -4–3 | — |
| official_recent_same_kc_streak | PE | 506 | 506 | 0.00% | 3 | 1–8 | -1–14 | — |
| official_recent_same_kc_streak | TD | 102 | 102 | 0.00% | 3 | 1–7 | -1–11.9 | — |
| official_last_attempt_correct | RF | 212 | 212 | 0.00% | 1 | 0–1 | 0–1 | 154 (72.64%) |
| official_last_attempt_correct | CG | 180 | 180 | 0.00% | 0 | 0–1 | 0–1 | 56 (31.11%) |
| official_last_attempt_correct | PE | 506 | 506 | 0.00% | 1 | 1–1 | 0–1 | 401 (79.25%) |
| official_last_attempt_correct | TD | 102 | 102 | 0.00% | 1 | 1–1 | 0–1 | 85 (83.33%) |
| official_last_attempt_wrong | RF | 212 | 212 | 0.00% | 0 | 0–1 | 0–1 | 58 (27.36%) |
| official_last_attempt_wrong | CG | 180 | 180 | 0.00% | 1 | 0–1 | 0–1 | 92 (51.11%) |
| official_last_attempt_wrong | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–1 | 105 (20.75%) |
| official_last_attempt_wrong | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–1 | 17 (16.67%) |
| official_last_attempt_none | RF | 212 | 212 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| official_last_attempt_none | CG | 180 | 180 | 0.00% | 0 | 0–0 | 0–1 | 32 (17.78%) |
| official_last_attempt_none | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| official_last_attempt_none | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| official_surface_similarity_to_last_correct_same_kc | RF | 212 | 212 | 0.00% | 0.042735 | 0.011648–0.13508 | 0.0041719–0.22174 | — |
| official_surface_similarity_to_last_correct_same_kc | CG | 180 | 134 | 25.56% | 0.044447 | 0.013944–0.13019 | 0.0066053–0.21047 | — |
| official_surface_similarity_to_last_correct_same_kc | PE | 506 | 506 | 0.00% | 0.10526 | 0.046464–0.20635 | 0.025316–0.33275 | — |
| official_surface_similarity_to_last_correct_same_kc | TD | 102 | 102 | 0.00% | 0.094661 | 0.034106–0.2079 | 0.021589–0.3302 | — |
| official_related_last_correct_interval_days_is_null | RF | 212 | 212 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| official_related_last_correct_interval_days_is_null | CG | 180 | 180 | 0.00% | 0 | 0–1 | 0–1 | 46 (25.56%) |
| official_related_last_correct_interval_days_is_null | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| official_related_last_correct_interval_days_is_null | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| L1_related_concept_count | RF | 212 | 212 | 0.00% | 22.5 | 11–42.5 | 3–63.9 | — |
| L1_related_concept_count | CG | 180 | 180 | 0.00% | 8 | 3–20 | 0.9–36.3 | — |
| L1_related_concept_count | PE | 506 | 506 | 0.00% | 24 | 12–45 | 7–65 | — |
| L1_related_concept_count | TD | 102 | 102 | 0.00% | 21 | 11–32 | 7–45 | — |
| L1_related_concept_acc | RF | 212 | 212 | 0.00% | 0.87 | 0.7775–0.97 | 0.67–1 | — |
| L1_related_concept_acc | CG | 180 | 180 | 0.00% | 0.5 | 0.28–0.7 | 0–1 | — |
| L1_related_concept_acc | PE | 506 | 506 | 0.00% | 0.855 | 0.75–0.94 | 0.645–1 | — |
| L1_related_concept_acc | TD | 102 | 102 | 0.00% | 0.85 | 0.7325–0.93 | 0.604–1 | — |
| L1_related_last_correct_interval_days | RF | 212 | 212 | 0.00% | 21.5 | 7–53.25 | 6–108.8 | — |
| L1_related_last_correct_interval_days | CG | 180 | 149 | 17.22% | 0 | 0–28 | 0–77 | — |
| L1_related_last_correct_interval_days | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–0 | — |
| L1_related_last_correct_interval_days | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–0 | — |
| L1_recent_same_kc_streak | RF | 212 | 212 | 0.00% | 2 | -1–6 | -1–16.9 | — |
| L1_recent_same_kc_streak | CG | 180 | 180 | 0.00% | -1 | -2–2 | -4–3 | — |
| L1_recent_same_kc_streak | PE | 506 | 506 | 0.00% | 3 | 1–8 | -1–14 | — |
| L1_recent_same_kc_streak | TD | 102 | 102 | 0.00% | 3 | 1–7 | -1–11.9 | — |
| L1_last_attempt_correct | RF | 212 | 212 | 0.00% | 1 | 0–1 | 0–1 | 151 (71.23%) |
| L1_last_attempt_correct | CG | 180 | 180 | 0.00% | 0 | 0–1 | 0–1 | 70 (38.89%) |
| L1_last_attempt_correct | PE | 506 | 506 | 0.00% | 1 | 1–1 | 0–1 | 400 (79.05%) |
| L1_last_attempt_correct | TD | 102 | 102 | 0.00% | 1 | 1–1 | 0–1 | 85 (83.33%) |
| L1_last_attempt_wrong | RF | 212 | 212 | 0.00% | 0 | 0–1 | 0–1 | 61 (28.77%) |
| L1_last_attempt_wrong | CG | 180 | 180 | 0.00% | 1 | 0–1 | 0–1 | 92 (51.11%) |
| L1_last_attempt_wrong | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–1 | 106 (20.95%) |
| L1_last_attempt_wrong | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–1 | 17 (16.67%) |
| L1_last_attempt_none | RF | 212 | 212 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| L1_last_attempt_none | CG | 180 | 180 | 0.00% | 0 | 0–0 | 0–0.1 | 18 (10.00%) |
| L1_last_attempt_none | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| L1_last_attempt_none | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| L1_surface_similarity_to_last_correct_same_kc | RF | 212 | 212 | 0.00% | 0.042735 | 0.0122–0.1416 | 0.0041719–0.22222 | — |
| L1_surface_similarity_to_last_correct_same_kc | CG | 180 | 149 | 17.22% | 0.039024 | 0.016393–0.12451 | 0.0068506–0.21488 | — |
| L1_surface_similarity_to_last_correct_same_kc | PE | 506 | 506 | 0.00% | 0.11484 | 0.05–0.21212 | 0.025526–0.35294 | — |
| L1_surface_similarity_to_last_correct_same_kc | TD | 102 | 102 | 0.00% | 0.094661 | 0.034106–0.2079 | 0.021589–0.32889 | — |
| L1_related_last_correct_interval_days_is_null | RF | 212 | 212 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| L1_related_last_correct_interval_days_is_null | CG | 180 | 180 | 0.00% | 0 | 0–0 | 0–1 | 31 (17.22%) |
| L1_related_last_correct_interval_days_is_null | PE | 506 | 506 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |
| L1_related_last_correct_interval_days_is_null | TD | 102 | 102 | 0.00% | 0 | 0–0 | 0–0 | 0 (0.00%) |

### Group B · Privileged global cohort

Global question error rate is wrong attempts divided by all attempts at the current QID across 3,437 XES sequences (687,400 turns), including the current outcome and held-out students. It is available only to privileged feature sets.

| Feature | Class | N | Non-null | Null % | Median | p25–p75 | p10–p90 | Ones (%) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cur_question_error_rate | RF | 212 | 212 | 0.00% | 0.37 | 0.2275–0.52 | 0.15–0.66 | — |
| cur_question_error_rate | CG | 180 | 180 | 0.00% | 0.4 | 0.22–0.7725 | 0.169–1 | — |
| cur_question_error_rate | PE | 506 | 506 | 0.00% | 0.37 | 0.22–0.5375 | 0.13–0.78 | — |
| cur_question_error_rate | TD | 102 | 102 | 0.00% | 0.36 | 0.225–0.43 | 0.15–0.568 | — |

## Reproduction and verification

From the workspace root run

```sh
audit/longtutor/.venv/bin/python -B audit/longtutor/scripts/audit_diagnosis_separability.py
```

The audit executed locally in Python 3.12.14 with NumPy 2.5.5 and scikit-learn 1.9.1. Paid API calls and spend were both zero. Archived tutor and judge outputs are inputs. The JSON contains the fitted-model evaluations, full fold membership, predictions, per-row features, anchor evidence, literal search patterns and hashes of the input files.

The run checked the 1,000 current keys and official history statistics, all 1,000 previously audited L1 counts, and every frozen dev60 history, feature, test label and manifest hash. It also checked file content and metadata fingerprints for the release, saved runs and frozen artifacts before and after analysis.

| Protected tree | Regular files | Content and metadata check |
| --- | --- | --- |
| third_party/LongTutor | 44 | Matched |
| audit/longtutor/runs | 265 | Matched |
| audit/longtutor/frozen | 6 | Matched |
