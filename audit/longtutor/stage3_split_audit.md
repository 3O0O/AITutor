# LongTutor Stage 3 split and offline evaluation

All 100 holdout episodes come from current-question families absent from the 840 fitting episodes. On this holdout, the learned gate made 32 symbolic diagnoses, all correct, and passed all 25 gold TD cases to the comparator. Teaching quality and the TD/PE comparator require future model outputs.

## Population and split

The source joins the first 1,000 aligned XES3G5M Gold and sequence lines by student and reconstructed episode key. The following counts exclude frozen dev60. RF means Recall Failure, CG Conceptual Gap, PE Procedural Error and TD Transfer Deficit. Image status uses only the current question.

| Current question | Diagnosis | N | KC clean | L1 only | Reviewed-L2 only | Both |
| --- | --- | --- | --- | --- | --- | --- |
| pure_text | RF | 121 | 120 | 1 | 0 | 0 |
| pure_text | CG | 102 | 78 | 23 | 1 | 0 |
| pure_text | PE | 320 | 315 | 2 | 3 | 0 |
| pure_text | TD | 38 | 37 | 0 | 1 | 0 |
| pure_text | total | 581 | 550 | 26 | 5 | 0 |
| image_placeholder | RF | 76 | 66 | 9 | 0 | 1 |
| image_placeholder | CG | 63 | 59 | 4 | 0 | 0 |
| image_placeholder | PE | 171 | 142 | 22 | 5 | 2 |
| image_placeholder | TD | 49 | 48 | 1 | 0 | 0 |
| image_placeholder | total | 359 | 315 | 36 | 5 | 3 |

The 581 pure-text episodes span 252 current QIDs and 118 normalized final visible KC segments. The JSON audit contains the full frequency distribution for each field. Three image cases triggered both KC mismatch levels. Manifests retain the complete level list and assign the higher level to the single-valued tag.

The remaining population has 38 pure-text TD episodes. Sampling 25 per class leaves 13 pure-text TD episodes available for fitting. The integer program selected whole QID families, minimized overlap with dev60, then broke ties using SHA-256 ranks seeded with 42. Each output retains source line order.

| Split | Students | RF | CG | PE | TD | Text | Clean | QIDs | Leaf KCs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dev60 | 60 | 15 | 15 | 15 | 15 | 30 | 54 | 45 | 27 |
| stage3_holdout | 100 | 25 | 25 | 25 | 25 | 100 | 98 | 47 | 36 |
| train_fit | 840 | 172 | 140 | 466 | 62 | 481 | 767 | 337 | 156 |

| Split pair | Shared students | Shared keys | Shared current QIDs | Shared leaves |
| --- | --- | --- | --- | --- |
| dev60__stage3_holdout | 0 | 0 | 2 | 7 |
| dev60__train_fit | 0 | 0 | 33 | 25 |
| stage3_holdout__train_fit | 0 | 0 | 0 | 25 |

All 47 holdout QIDs are unseen in fitting. Four holdout episodes share two QIDs with dev60. Only 23 pure-text TD episodes had QIDs outside dev60. Eighty holdout episodes have a leaf KC seen in fitting. A QID overlap check compares current questions across splits. The 199 prior turns remain visible per protocol.

The earlier diagnosis_separability audit analyzed all 1,000 labels, including both new partitions, and earlier train940 diagnostics included these holdout episodes. The current split establishes isolation for new train_fit-only fitting and prospective runs. Fitting and evaluation were verified in the same local workspace.

## Training and gate qualification

Archived S1 pipelines refit on train_fit only, using training-median imputation and training missing indicators. Balanced RF, 100 estimators, n_jobs=1; balanced CART depth 3. Both use seed 42. The separate gate consumes only related count, two-decimal accuracy and days since the last correct related attempt. Missing accuracy and age use −1. Neither gate fitting nor S1 fitting reads target labels outside the training manifest. Training-median imputation applies to S1.

One fixed candidate per binary tree: largest leaf with in-fit target precision >= 0.95 (ties by purity, then smaller node id). For each target try depth 2 and 3. Choose the depth with largest OOF coverage at pooled precision >= 0.95 (shallower wins ties). Conflicting matches always defer. Enable the full-train refit's candidate only if its induction procedure achieves >= 0.95 pooled out-of-fold target precision in five stratified shuffled folds, seed 42. Nested 5x5 folds evaluate the full qualification procedure independently.

**RF bypass** uses fitted leaf 12 at depth 3. The path is `related_days_since_last_correct > 4.5 AND related_acc > 0.574999988079071 AND related_acc > 0.7950000166893005`.

**CG bypass** uses fitted leaf 2 at depth 2. The path is `related_acc <= 0.5149999856948853 AND related_acc <= 0.48999999463558197`.

An exclusive, qualified RF or CG leaf bypasses the comparator. Other available-history episodes with an eligible positive anchor use the TD/PE comparator. Remaining episodes use four-way fallback. The audited comparator retains the existing rounded-accuracy and day predicates.

| Validation | Coverage | RF precision | CG precision | Combined precision |
| --- | --- | --- | --- | --- |
| Five-fold qualification | 174/840 | 121/123 | 50/51 | 171/174 |
| Nested 5 × 5 | 165/840 | 121/123 | 41/42 | 162/165 |

### Exact fitted trees

```text
RF
|--- related_days_since_last_correct <= 4.50000000000000000
|   |--- related_count <= 47.50000000000000000
|   |   |--- related_count <= 34.50000000000000000
|   |   |   |--- weights: [422.00000000000000000, 4.00000000000000000] class: False
|   |   |--- related_count >  34.50000000000000000
|   |   |   |--- weights: [70.00000000000000000, 3.00000000000000000] class: False
|   |--- related_count >  47.50000000000000000
|   |   |--- weights: [116.00000000000000000, 0.00000000000000000] class: False
|--- related_days_since_last_correct >  4.50000000000000000
|   |--- related_acc <= 0.57499998807907104
|   |   |--- related_acc <= 0.54500001668930054
|   |   |   |--- weights: [31.00000000000000000, 0.00000000000000000] class: False
|   |   |--- related_acc >  0.54500001668930054
|   |   |   |--- weights: [10.00000000000000000, 1.00000000000000000] class: False
|   |--- related_acc >  0.57499998807907104
|   |   |--- related_acc <= 0.79500001668930054
|   |   |   |--- weights: [19.00000000000000000, 43.00000000000000000] class: True
|   |   |--- related_acc >  0.79500001668930054
|   |   |   |--- weights: [0.00000000000000000, 121.00000000000000000] class: True
```

```text
CG
|--- related_acc <= 0.51499998569488525
|   |--- related_acc <= 0.48999999463558197
|   |   |--- weights: [1.00000000000000000, 56.00000000000000000] class: True
|   |--- related_acc >  0.48999999463558197
|   |   |--- weights: [7.00000000000000000, 14.00000000000000000] class: True
|--- related_acc >  0.51499998569488525
|   |--- related_count <= 5.50000000000000000
|   |   |--- weights: [70.00000000000000000, 27.00000000000000000] class: False
|   |--- related_count >  5.50000000000000000
|   |   |--- weights: [622.00000000000000000, 43.00000000000000000] class: False
```

## Offline diagnosis and routing

Each cell gives exact diagnoses / episodes and four-class macro-F1. Each S2 gate assigns its bypass class. All neural routes take the train_fit majority (PE) only for four-class offline scoring. TD lost counts all gold TD outside the TD/PE comparator, including four-way fallback. All and unseen-QID refer to the same 100 holdout students. The JSON includes keyed predictions, confusion matrices and class-specific results for each method and slice.

| Split | Slice | S1-RandomForest | S1-Tree d=3 | S2-AuditedRules | S2-LearnedGate |
| --- | --- | --- | --- | --- | --- |
| dev30 | all | 21/30 · 0.6288 | 20/30 · 0.5975 | 19/30 · 0.5754 | 19/30 · 0.5754 |
| dev30 | clean | 20/28 · 0.6310 | 20/28 · 0.6239 | 19/28 · 0.6016 | 19/28 · 0.6016 |
| dev30 | unseen_qid | 8/12 · 0.5208 | 8/12 · 0.5208 | 7/12 · 0.4732 | 7/12 · 0.4732 |
| stage3_holdout | all | 68/100 · 0.6074 | 70/100 · 0.6237 | 56/100 · 0.5156 | 57/100 · 0.5247 |
| stage3_holdout | clean | 67/98 · 0.6075 | 69/98 · 0.6246 | 55/98 · 0.5142 | 56/98 · 0.5233 |
| stage3_holdout | unseen_qid | 68/100 · 0.6074 | 70/100 · 0.6237 | 56/100 · 0.5156 | 57/100 · 0.5247 |

| Split | Slice | Gate | RF | CG | Compare | 4-way | Bypass coverage | Bypass precision | TD lost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dev30 | all | S2-AuditedRules | 5 | 6 | 18 | 1 | 11/30 | 11/11 | 0/7 |
| dev30 | all | S2-LearnedGate | 5 | 6 | 19 | 0 | 11/30 | 11/11 | 0/7 |
| dev30 | clean | S2-AuditedRules | 5 | 6 | 16 | 1 | 11/28 | 11/11 | 0/6 |
| dev30 | clean | S2-LearnedGate | 5 | 6 | 17 | 0 | 11/28 | 11/11 | 0/6 |
| dev30 | unseen_qid | S2-AuditedRules | 3 | 3 | 5 | 1 | 6/12 | 6/6 | 0/2 |
| dev30 | unseen_qid | S2-LearnedGate | 3 | 3 | 6 | 0 | 6/12 | 6/6 | 0/2 |
| stage3_holdout | all | S2-AuditedRules | 15 | 16 | 56 | 13 | 31/100 | 31/31 | 0/25 |
| stage3_holdout | all | S2-LearnedGate | 16 | 16 | 68 | 0 | 32/100 | 32/32 | 0/25 |
| stage3_holdout | clean | S2-AuditedRules | 15 | 15 | 55 | 13 | 30/98 | 30/30 | 0/24 |
| stage3_holdout | clean | S2-LearnedGate | 16 | 15 | 67 | 0 | 31/98 | 31/31 | 0/24 |
| stage3_holdout | unseen_qid | S2-AuditedRules | 15 | 16 | 56 | 13 | 31/100 | 31/31 | 0/25 |
| stage3_holdout | unseen_qid | S2-LearnedGate | 16 | 16 | 68 | 0 | 32/100 | 32/32 | 0/25 |

The held-out depth-three S1 tree recovered 70/100 diagnoses, including 0/25 TD. The learned gate kept all 25 TD cases available for neural comparison. The offline PE majority completion recovers zero TD diagnoses by construction.

## Locked arms and projected budgets

B0 uses the official 199-turn prompt. R2 shares its R1 diagnosis and memory with its retrieval-guided teaching stage. M2-v1.0 uses R1 for Task 1, the fitted gate, the seven-field operational comparator, and the archived mastery-adaptive teaching prompt. The validator requires the exact selected citation set. Response-format fallback only follows an explicit provider rejection of JSON mode.

M2-no-provenance removes the two-sentence provenance clause and fixes the full arm’s diagnosis and actual teaching anchor. The paired swap changes TD/PE and the corresponding strategy while preserving the question, comparison and anchor. It records within-item character-bigram distance, comparison and checking cues, and changes in method-attribution flags. These are descriptive proxies. The dev30 check replays only teaching against the archived M2 diagnoses.

Each row gives one exact deterministic cold-cache projection before retries. The two paired rows are incremental to a completed full arm. Input counts tokenize the actual prompt builders with local o200k_base. Unknown generated fields use a fixed PE diagnosis, first eligible anchor and fixed local response texts. Provider message framing and hidden reasoning are excluded. The output proxy and configured maximum completion allowance are reported separately. A real swap can range from zero to 68 eligible pairs. The live token count, semantic-match skips and validation retries depend on the generated replies.

| Arm | Items | Tutor + judge | Possible calls | Prompt tokens | Output proxy | Output cap | Input + cap |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 100 | 100 + 475 | 200–600 | 2,458,865 | 26,775 | 1,597,100 | 4,055,965 |
| R2 | 100 | 200 + 475 | 300–700 | 2,616,597 | 41,224 | 1,801,900 | 4,418,497 |
| M2-v1.0 | 100 | 268 + 443 | 386–736 | 2,691,847 | 46,400 | 2,205,228 | 4,897,075 |
| M2-no-provenance | 100 | 100 + 100 | 200–200 | 143,942 | 17,002 | 659,600 | 803,542 |
| M2-td-pe-swap | 68 | 68 + 68 | 0–136 | 99,599 | 11,602 | 448,528 | 548,127 |
| M2-dev30-teach-check | 30 | 30 + 0 | 30–30 | 31,847 | 3,959 | 122,880 | 154,727 |

The JSON provides per-stage counts and allowances, possible completion-cap ranges and conditional incremental budgets when identical R1 and memory-judge calls have already been cached.

| Arm | Stage | Calls | Prompt tokens | Output cap |
| --- | --- | --- | --- | --- |
| B0 | B0 | 100 | 2,339,514 | 409,600 |
| B0 | diagnosis_judge | 75 | 10,100 | 187,500 |
| B0 | memory_judge | 300 | 51,112 | 750,000 |
| B0 | teaching_judge | 100 | 58,139 | 250,000 |
| R2 | R1 | 100 | 2,377,191 | 409,600 |
| R2 | R2 | 100 | 119,682 | 204,800 |
| R2 | diagnosis_judge | 75 | 10,100 | 187,500 |
| R2 | memory_judge | 300 | 51,112 | 750,000 |
| R2 | teaching_judge | 100 | 58,512 | 250,000 |
| M2-v1.0 | M2-Diag | 68 | 106,706 | 278,528 |
| M2-v1.0 | M2-Teach | 100 | 92,567 | 409,600 |
| M2-v1.0 | R1 | 100 | 2,377,191 | 409,600 |
| M2-v1.0 | diagnosis_judge | 43 | 5,796 | 107,500 |
| M2-v1.0 | memory_judge | 300 | 51,112 | 750,000 |
| M2-v1.0 | teaching_judge | 100 | 58,475 | 250,000 |
| M2-no-provenance | M2-Teach | 100 | 85,467 | 409,600 |
| M2-no-provenance | teaching_judge | 100 | 58,475 | 250,000 |
| M2-td-pe-swap | M2-Teach | 68 | 59,494 | 278,528 |
| M2-td-pe-swap | teaching_judge | 68 | 40,105 | 170,000 |
| M2-dev30-teach-check | M2-Teach | 30 | 31,847 | 122,880 |

## Offline verification

The local suite passed 32 tests. All five holdout CLI dry runs and the archived dev30 teach check completed with zero provider requests. The split regenerated byte-for-byte. An independent in-memory refit and evaluation reproduced the frozen gate and all 130 keyed score rows.

Run from the workspace root with the pinned interpreter. The report builder repeats the tests, CLI projections and fingerprint checks. Stage 3 execution documents the explicit live switch in its help.

```sh
PYTHONHASHSEED=42 audit/longtutor/.venv/bin/python3 -B audit/longtutor/scripts/audit_and_build_stage3_split.py --check
PYTHONHASHSEED=42 audit/longtutor/.venv/bin/python3 -B -m unittest -v audit/longtutor/scripts/test_stage3_longtutor.py
PYTHONHASHSEED=42 audit/longtutor/.venv/bin/python3 -B audit/longtutor/scripts/run_stage3_longtutor.py --split stage3_holdout --arm M2-v1.0 --dry-run
PYTHONHASHSEED=42 audit/longtutor/.venv/bin/python3 -B audit/longtutor/scripts/stage3_report.py
```

| Protected path | Files | Matches reference fingerprint |
| --- | --- | --- |
| audit/longtutor/frozen | 6 | True |
| audit/longtutor/scripts | 16 | True |
| audit/longtutor/runs | 431 | True |
| third_party/LongTutor | 44 | True |

The upstream reference includes file and directory metadata from the archived separability audit. The three protected LongTutor audit paths use a snapshot taken during preparation. During that interval, a separate MathTutorBench checkout and audit were visible in the shared workspace. The whole-workspace inventory changed there. Stage 3 writes were confined to the listed LongTutor artifacts.
