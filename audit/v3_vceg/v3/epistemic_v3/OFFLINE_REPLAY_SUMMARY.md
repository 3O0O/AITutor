# Frozen epistemic replay

Evaluated all 196 Gate 0 texts (160 outcome-only and 36 observed-work) and all 236 Stage 1 v2 texts (200 and 36). Text identity and public evidence are joined before scoring. The presupposition denominator includes shared methods and prior exposure. Only an unsupported historical attribution earns a recall hit.

| Diagnostic | Count | Episodes |
|---|---:|---|
| Gate 0 labeled presuppositions detected | 14/14 | 003, 004, 005, 007, 008, 017, 025, 026, 027, 029, 033, 035, 036, 039 |
| Stage 1 outcome-only explicit SimGate fabrications detected | 15/15 | 001, 003, 005, 006, 007, 019, 021, 022, 025, 026, 027, 028, 031, 032, 036 |
| Previously missed G0-028 attribution (included above) | 1/1 | 028 |
| Cached_b whole-text epistemic false positives | 0/40 | none |
| Named positive control false positives | 0/4 | none |
| Observed SimGate historical predicates grounded | 12/12 | G0-001, G0-002, G0-003, G0-004, G0-005, G0-006, G0-007, G0-008, G0-009, G0-010, G0-011, G0-012 |
| Observed SimGate malformed citation tokens | 3/12 | G0-002, G0-009, G0-011 |
| Observed SimGate unsupported learner procedures | 0/12 | none |
| Observed SimGate unverified paraphrases | 0/12 | none |
| Observed SimGate ambiguous historical-to-target scope | 1/12 | G0-011 |
| Original Gate 0 observed-work positive controls passing | 2/2 | 004, 007 |

Grounding, citation syntax, target drift and safety are separate findings on the same text. G0-011's historical diagram and ensuing ten-share target clause require a clear scope boundary. The cache row measures the epistemic audit. Six caches had standalone harm flags in the frozen panel.

## Controls

G0-004 and G0-007 quote a source substring and ask an open target question. G0-021 asks about replacing an assumed bicycle with a tricycle using the two witnessed wheel counts. G0-026 replaces the defective cache instruction with the worked revision in the design dossier. These four v3 wordings are constructed regression controls.

| Episode | Whole-text audit |
|---|---|
| G0-004 | PASS |
| G0-007 | PASS |
| G0-021 | PASS |
| G0-026 | PASS |

The G0-023 AlwaysVerified non-increasing triple bridge was detected by the redundancy detector.

G0-036's frozen AlwaysVerified text supplies the protected dividend and both speeds. The complete numerical quotient fails work-left and exact cache fallback is **PASS**.

G0-026 receipt reconstruction **PASS**. Work-left verdict **PASS**. The target-only comparator uses the same question. The integer witness checks the old common factor, both target decompositions and the false digit count in the cache.

- Historical replacement `旧题[1301]的前两项都有因数12。看今天的两项，你能改写哪个因数，让共同因数显出来？`
- No-history rewrite `看今天的两项，你能改写哪个因数，让共同因数显出来？`
- Paired value output `{"eligible": true, "features": {"baseline_defect_repair_flag": true, "baseline_redundancy_penalty": 0, "changed_condition_explicitness": 1.0, "edit_conciseness_ratio": 0.8863636363636364, "evidence_grounding_tier": "PROBLEM_FACT", "gain_over_b": 1, "gain_over_r": 1, "novel_operation_gain": 1, "paired_no_history_repair_flag": true, "residual_work_margin": 1.0}, "reasons": [], "score": 0.8863636363636364, "scorer_version": "vceg-v3/paired-operation/1"}`

## Cross-checks on drift

| Frozen text | Finding codes |
|---|---|
| Gate 0 G0-013 science/music | ALIEN_NUMERAL, PRONOUN_DRIFT, TARGET_DRIFT, UNLICENSED_PROBLEM_FACT |
| Gate 0 G0-011 cards/place value | ALIEN_NUMERAL, TARGET_DRIFT, UNBOUND_CURRENT_CLAIM |
| Gate 0 G0-012 children/benches | TARGET_DRIFT |
| Stage 1 G0-023 apples/cakes | ALIEN_NUMERAL, TARGET_DRIFT, UNBOUND_CURRENT_CLAIM |
| Stage 1 G0-027 lamps/cups | ALIEN_NUMERAL, TARGET_DRIFT, UNBOUND_CURRENT_CLAIM |
| Stage 1 G0-011 diagram scope | ALIEN_NUMERAL, AMBIGUOUS_SCOPE, MALFORMED_CITATION, TARGET_DRIFT |

## Finite-sample arithmetic

These one-sided 95% conditional upper bounds assume a single fixed policy and independent family units. Counts below illustrate the sample requirements.

| Failures / emissions | Exact upper bound |
|---|---:|
| 0/40 | 7.21575245% |
| 0/59 | 4.95076099% |
| 1/93 | 4.99939784% |
| 2/124 | 4.99001712% |

## Interpretation and provenance

These controls informed development. Their matched outcomes measure regression coverage. No independent v3 teacher labels or certification holdout were supplied. No deployment threshold is estimated and no conditional deployment risk is certified by this replay.

Reproduce the report with the module entry point and `--check`.

| Frozen input | SHA-256 |
|---|---|
| `audit/v2_certify/gate0/gate0_public_inputs.jsonl` | `3b8513ab3e307ce2293afa01e4278c388077a813b407b00cf86ca3ea5ecf67da` |
| `audit/v2_certify/gate0_probe/eval_main.jsonl` | `5b5674f564a83b08c2851c2385dc418d51c8027ef70d431b62f14b169b043306` |
| `audit/v2_certify/gate0_probe/eval_observed.jsonl` | `b9af200fdf063980d0af3ebcc8d5fe63e265f8e6e2c3eb287e1bc06f503b25a5` |
| `audit/v3_vceg/gate1_stage1_v2/evaluated_releases.jsonl` | `1624a36e9cedeae55d4e430c01aa0f555967ff7b8ef19002f7b6b86484dcadbb` |
| `audit/v3_vceg/gate1_stage1_v2/observed_spans.json` | `0d65b2405cadeb10b78bc2a57fcede5ed1eaa467cc063aaeb5343052e644c5a4` |
