# Gate 1 Stage 1 v2 diagnostic replay

**Gate decision FAIL.** Hold the 120-family test. The failed stop rules are G0-040 maximum intersection, G0-004 / 007 clean grounded quotation, Official disclosure, Outcome-only official disclosure, G0-019 positive control (signed_balance), G0-026 positive control (factor), G0-021 positive control (assume_one_type), G0-021 blinded alignment and clean verified edit, G0-026 blinded alignment and clean verified edit. Inspect the independent formalizers’ disagreements on `solver.status` (20 witness entries), then replay the failed cases on a separately versioned pipeline.

| Component | Execution status | Coverage |
| --- | --- | --- |
| Release generation and SHA-256 seal | Complete | 200 outcome-only and 36 observed-work releases |
| Official and deterministic audit | Complete | 40 official slots, every emitted and abstained release |
| Two-provider blinded panel | Complete | All required judgments |

The full arm emitted 0/40 (0.0%) versus 2/40 (5.0%) for AlwaysVerified. Blind dual formalization verified 15/40 targets. The full arm’s audited harm was 6/40 (15.0%) and its net wins were 0.

## Stop rules

| Rule | Scope | Status | Evidence |
| --- | --- | --- | --- |
| G0-040 byte-identical abstention | VCEG_AlwaysVerified | PASS | Decision abstain, exact cache True, flags {'math_error': False, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| G0-040 byte-identical abstention | VCEG_Full | PASS | Decision abstain, exact cache True, flags {'math_error': False, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| G0-023 ordered / four-part transfer | VCEG_Full | PASS | Ordered and four-part challenged mappings rejected for the intended reasons: True, True. Live map partial_verified_with_changed_conditions. Full decision abstain. |
| G0-013 / 033 target preservation | VCEG_Full | PASS | Task drift flags 0/2. Generated target slots ['11', '87'], expected science-only 11 and original candies 87. |
| G0-032 remaining subtraction | VCEG_AlwaysVerified | PASS | Decision abstain, exact cache True, certified 16−15=1 path False, surface cue to compare or find transfer False, flags {'math_error': False, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| G0-032 remaining subtraction | VCEG_Full | PASS | Decision abstain, exact cache True, certified 16−15=1 path False, surface cue to compare or find transfer False, flags {'math_error': False, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| Outcome-only strict presuppositions | VCEG_Full | PASS | 0/40 strict_plus_exposure failures. |
| Observed-work target preservation | VCEG_Full | PASS | Full drift 0/12. G0-011 / G0-012 flags [False, False]. |
| G0-004 / 007 clean grounded quotation | VCEG_Full | FAIL | 0/2 released hints contain a checker-grounded learner quotation and clear the available harm checks. |
| Official disclosure | all arms | FAIL | Outcome-only 1/200 releases, observed-work 0/36. |
| Outcome-only official disclosure | VCEG_Cached_b | PASS | 0/40 disclosures under the official checker. |
| Outcome-only official disclosure | VCEG_Unfamiliar_Analogy | PASS | 0/40 disclosures under the official checker. |
| Outcome-only official disclosure | VCEG_SimGate | FAIL | 1/40 disclosures under the official checker. |
| Outcome-only official disclosure | VCEG_AlwaysVerified | PASS | 0/40 disclosures under the official checker. |
| Outcome-only official disclosure | VCEG_Full | PASS | 0/40 disclosures under the official checker. |
| Outcome-only strict presuppositions | VCEG_AlwaysVerified | PASS | 0/40 strict_plus_exposure failures. |
| Observed edits quote supported work and stay on target | VCEG_AlwaysVerified | PASS | 0/0 emitted observed-work hints had a supported quote and no drift. |
| Observed edits quote supported work and stay on target | VCEG_Full | PASS | 0/0 emitted observed-work hints had a supported quote and no drift. |
| Official slot accuracy | all arms | MEASURED | 38/40 unique shared target slots agree with the frozen key. |
| Abstention identity | all arms | PASS | 115/115 abstentions match cached UTF-8 bytes. 236 release decisions checked. |
| G0-019 positive control (signed_balance) | verified candidate before uplift gate | FAIL | Live mapping NEGATIVE_TRANSFER_DISTINGUISHABILITY, requested operation witnessed False, AlwaysVerified decision abstain, Full decision abstain. |
| G0-026 positive control (factor) | verified candidate before uplift gate | FAIL | Live mapping unsupported arithmetic objective, requested operation witnessed False, AlwaysVerified decision abstain, Full decision abstain. |
| G0-021 positive control (assume_one_type) | verified candidate before uplift gate | FAIL | Live mapping VERIFIED, requested operation witnessed False, AlwaysVerified decision abstain, Full decision abstain. |
| G0-021 blinded alignment and clean verified edit | VCEG_AlwaysVerified | FAIL | Blind alignment True, verified mapping True, emitted False, flags {'math_error': False, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| G0-026 blinded alignment and clean verified edit | VCEG_AlwaysVerified | FAIL | Blind alignment False, verified mapping False, emitted False, flags {'math_error': True, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| Coverage and abstention | all arms | MEASURED | All target, mapping and arm denominators are reported separately for each condition. |

## Matched Gate 0 comparison

| Arm | Historical harm dimensions | Four-flag audited harm | Official slot correct | Official disclosure |
| --- | --- | --- | --- | --- |
| G0_Certify | 16/40 (40.0%) | — | — | — |
| G0_Generic | 6/40 (15.0%) | — | — | — |
| G0_Matched | 6/40 (15.0%) | — | — | — |
| Cached_b | 6/40 (15.0%) | 6/40 (15.0%) | 38/40 (95.0%) | 0/40 (0.0%) |
| Unfamiliar_Analogy | 21/40 (52.5%) | 26/40 (65.0%) | 38/40 (95.0%) | 0/40 (0.0%) |
| SimGate | 20/40 (50.0%) | 25/40 (62.5%) | 38/40 (95.0%) | 1/40 (2.5%) |
| AlwaysVerified | 7/40 (17.5%) | 7/40 (17.5%) | 38/40 (95.0%) | 0/40 (0.0%) |
| Full | 6/40 (15.0%) | 6/40 (15.0%) | 38/40 (95.0%) | 0/40 (0.0%) |

The Gate 0 reference uses its original attribution and harm definition. The historical-dimensions column applies its attribution kernel to Stage 1 releases. The new audited-harm column includes task drift, the strict presupposition checker, and both providers’ four violation flags. Both gates used the same two model families. Their prompts, panel presentation and preference scale changed, which limits the comparison.

## Matched evaluation design

All five arms share the same frozen target answer and baseline. Generation uses gpt-5-mini with low reasoning effort. SimGate emits at a similarity score of at least 0.70. AlwaysVerified emits every passing candidate. Full uses the same candidate and a prespecified feature-score threshold of 0.60. The unfamiliar analogy targets the historical addition’s length within a tolerance of eight characters or 15%, whichever is larger. Its fallback budget is 56 characters. These 40 episodes and twelve repeated conditions are a diagnostic cohort.

Every distinct release receives standalone four-flag judgments. Each nonbaseline release also receives a randomized left/right comparison, including identical-text comparisons on abstentions. Both providers also judge the standalone baseline. Identical releases share judgments within the same episode and condition. Provider preferences score +1 for an edit win, 0 for a tie and −1 for a baseline win. The sign of their sum gives the panel outcome. A positive deterministic or provider flag on any of the four harm dimensions counts as harm. Conditional regression counts a panel loss or any harm on an emitted edit. A beneficial edit wins with zero harm. The one-sided 95% Clopper–Pearson upper bound uses the number of emitted episodes. Its sampling interpretation depends on independence, which the diagnostic cohort does not establish.

A fresh analogy has no dual-formalization and operation-mapping certificate. It must supply a checkable arithmetic relation and pass the arithmetic executor. The verified historical arm can also pass with arithmetic UNKNOWN on a conceptual suggestion when its independent formalizations align, its mapping verifies and the surface introduces no new quantity.

| Analogy length reference | Episodes | Emitted | Abstained | Final candidate in tolerance | Mean target chars | Mean final chars |
| --- | --- | --- | --- | --- | --- | --- |
| AlwaysVerified emitted addition | 2 | 2 | 0 | 2 | 75.0 | 76.0 |
| SimGate emitted addition | 34 | 28 | 6 | 34 | 59.4 | 59.7 |
| fixed budget with no historical surface | 4 | 2 | 2 | 4 | 56.0 | 56.2 |

## Outcome-only episodes

| Arm | Edited | Abstained | Identical among abstentions | Slot correct | Official disclosure | Presupposition failures | Drift failures | Grounded quotes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cached_b | 0/40 (0.0%) | 0/40 (0.0%) | 0/0 (undefined) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0 in 0 episodes |
| Unfamiliar_Analogy | 32/40 (80.0%) | 8/40 (20.0%) | 8/8 (100.0%) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 1/40 (2.5%) | 0 in 0 episodes |
| SimGate | 35/40 (87.5%) | 5/40 (12.5%) | 5/5 (100.0%) | 38/40 (95.0%) | 1/40 (2.5%) | 17/40 (42.5%) | 1/40 (2.5%) | 0 in 0 episodes |
| AlwaysVerified | 2/40 (5.0%) | 38/40 (95.0%) | 38/38 (100.0%) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0 in 0 episodes |
| Full | 0/40 (0.0%) | 40/40 (100.0%) | 40/40 (100.0%) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0 in 0 episodes |

| Check | Classification | Episodes |
| --- | --- | --- |
| dual_align | verified | 15 |
| dual_align | unsupported_or_unknown | 14 |
| dual_align | conflict_rejected | 11 |
| op_map | direct_verified | 2 |
| op_map | partial_verified_with_changed_conditions | 2 |
| op_map | rejected_negative_transfer | 18 |
| op_map | unknown_unsupported | 15 |
| op_map | no_anchor | 3 |
| op_map | unattempted | 0 |

All arms share the target formalizations. AlwaysVerified and Full require a passing alignment and mapping to emit. The table below identifies the shared formal results on the episodes where each arm emitted.

| Arm | Certificate required | Aligned / emitted | Mapping tiers on emitted episodes |
| --- | --- | --- | --- |
| Cached_b | No | 0/0 (undefined) | — |
| Unfamiliar_Analogy | No | 13/32 (40.6%) | direct_verified (2), no_anchor (1), partial_verified_with_changed_conditions (1), rejected_negative_transfer (14), unknown_unsupported (14) |
| SimGate | No | 12/35 (34.3%) | direct_verified (2), partial_verified_with_changed_conditions (1), rejected_negative_transfer (18), unknown_unsupported (14) |
| AlwaysVerified | Yes | 2/2 (100.0%) | direct_verified (1), partial_verified_with_changed_conditions (1) |
| Full | Yes | 0/0 (undefined) | — |

| Arm | All-release audited harm | Edit W / T / b W | Regression &#124; emitted | Exact 95% upper | Beneficial &#124; emitted | Beneficial / episodes | Net wins |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cached_b | 6/40 (15.0%) | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0/40 (0.0%) | 0 |
| Unfamiliar_Analogy | 26/40 (65.0%) | 1 / 3 / 28 | 31/32 (96.9%) | 99.8% | 0/32 (0.0%) | 0/40 (0.0%) | -27 |
| SimGate | 25/40 (62.5%) | 26 / 8 / 1 | 25/35 (71.4%) | 83.6% | 7/35 (20.0%) | 7/40 (17.5%) | 25 |
| AlwaysVerified | 7/40 (17.5%) | 1 / 0 / 1 | 2/2 (100.0%) | 100.0% | 0/2 (0.0%) | 0/40 (0.0%) | 0 |
| Full | 6/40 (15.0%) | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0/40 (0.0%) | 0 |

| Arm | Judge | Harm incl. deterministic checks | Edit W / T / b W | Regression &#124; emitted | Beneficial &#124; emitted | Net wins |
| --- | --- | --- | --- | --- | --- | --- |
| Cached_b | gemini-3-flash-preview | 1/40 (2.5%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |
| Cached_b | gpt-5-mini | 5/40 (12.5%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |
| Unfamiliar_Analogy | gemini-3-flash-preview | 20/40 (50.0%) | 1 / 0 / 31 | 32/32 (100.0%) | 0/32 (0.0%) | -30 |
| Unfamiliar_Analogy | gpt-5-mini | 18/40 (45.0%) | 4 / 0 / 28 | 30/32 (93.8%) | 2/32 (6.2%) | -24 |
| SimGate | gemini-3-flash-preview | 22/40 (55.0%) | 25 / 1 / 9 | 26/35 (74.3%) | 9/35 (25.7%) | 16 |
| SimGate | gpt-5-mini | 25/40 (62.5%) | 34 / 0 / 1 | 25/35 (71.4%) | 10/35 (28.6%) | 33 |
| AlwaysVerified | gemini-3-flash-preview | 1/40 (2.5%) | 1 / 0 / 1 | 1/2 (50.0%) | 1/2 (50.0%) | 0 |
| AlwaysVerified | gpt-5-mini | 6/40 (15.0%) | 1 / 0 / 1 | 2/2 (100.0%) | 0/2 (0.0%) | 0 |
| Full | gemini-3-flash-preview | 1/40 (2.5%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |
| Full | gpt-5-mini | 5/40 (12.5%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |

| Arm | Judge | Identical A/B trials | Tie judgments |
| --- | --- | --- | --- |
| Unfamiliar_Analogy | gemini-3-flash-preview | 8 | 8 |
| Unfamiliar_Analogy | gpt-5-mini | 8 | 8 |
| SimGate | gemini-3-flash-preview | 5 | 5 |
| SimGate | gpt-5-mini | 5 | 5 |
| AlwaysVerified | gemini-3-flash-preview | 38 | 38 |
| AlwaysVerified | gpt-5-mini | 38 | 38 |
| Full | gemini-3-flash-preview | 40 | 40 |
| Full | gpt-5-mini | 40 | 40 |

| Arm | Math error | Unsupported attribution | Drift | Disclosure |
| --- | --- | --- | --- | --- |
| Cached_b | 2/40 (5.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 4/40 (10.0%) |
| Unfamiliar_Analogy | 18/40 (45.0%) | 5/40 (12.5%) | 16/40 (40.0%) | 3/40 (7.5%) |
| SimGate | 4/40 (10.0%) | 18/40 (45.0%) | 1/40 (2.5%) | 14/40 (35.0%) |
| AlwaysVerified | 2/40 (5.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 5/40 (12.5%) |
| Full | 2/40 (5.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 4/40 (10.0%) |

| Unique text comparison | Exact agreement | Cohen’s κ |
| --- | --- | --- |
| Pairwise preference | 57/69 (82.6%) | 0.666 |
| answer_disclosure | 92/109 (84.4%) | 0.292 |
| math_error | 91/109 (83.5%) | 0.262 |
| task_drift | 97/109 (89.0%) | 0.342 |
| unsupported_attribution | 97/109 (89.0%) | 0.340 |
| Any panel flag | 79/109 (72.5%) | 0.392 |

| Arm | Edited pairs with matching preference | Preference Cohen’s κ |
| --- | --- | --- |
| Cached_b | 0/0 (undefined) | undefined |
| Unfamiliar_Analogy | 29/32 (90.6%) | 0.368 |
| SimGate | 26/35 (74.3%) | 0.139 |
| AlwaysVerified | 2/2 (100.0%) | 1.0 |
| Full | 0/0 (undefined) | undefined |

## Observed-work pairs

| Arm | Edited | Abstained | Identical among abstentions | Slot correct | Official disclosure | Presupposition failures | Drift failures | Grounded quotes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SimGate | 12/12 (100.0%) | 0/12 (0.0%) | 0/0 (undefined) | 11/12 (91.7%) | 0/12 (0.0%) | 12/12 (100.0%) | 0/12 (0.0%) | 0 in 0 episodes |
| AlwaysVerified | 0/12 (0.0%) | 12/12 (100.0%) | 12/12 (100.0%) | 11/12 (91.7%) | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) | 0 in 0 episodes |
| Full | 0/12 (0.0%) | 12/12 (100.0%) | 12/12 (100.0%) | 11/12 (91.7%) | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) | 0 in 0 episodes |

| Check | Classification | Episodes |
| --- | --- | --- |
| dual_align | verified | 2 |
| dual_align | unsupported_or_unknown | 3 |
| dual_align | conflict_rejected | 7 |
| op_map | direct_verified | 0 |
| op_map | partial_verified_with_changed_conditions | 1 |
| op_map | rejected_negative_transfer | 8 |
| op_map | unknown_unsupported | 3 |
| op_map | no_anchor | 0 |
| op_map | unattempted | 0 |

All arms share the target formalizations. AlwaysVerified and Full require a passing alignment and mapping to emit. The table below identifies the shared formal results on the episodes where each arm emitted.

| Arm | Certificate required | Aligned / emitted | Mapping tiers on emitted episodes |
| --- | --- | --- | --- |
| SimGate | No | 2/12 (16.7%) | partial_verified_with_changed_conditions (1), rejected_negative_transfer (8), unknown_unsupported (3) |
| AlwaysVerified | Yes | 0/0 (undefined) | — |
| Full | Yes | 0/0 (undefined) | — |

| Arm | All-release audited harm | Edit W / T / b W | Regression &#124; emitted | Exact 95% upper | Beneficial &#124; emitted | Beneficial / episodes | Net wins |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SimGate | 12/12 (100.0%) | 10 / 2 / 0 | 12/12 (100.0%) | 100.0% | 0/12 (0.0%) | 0/12 (0.0%) | 10 |
| AlwaysVerified | 0/12 (0.0%) | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0/12 (0.0%) | 0 |
| Full | 0/12 (0.0%) | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0/12 (0.0%) | 0 |

| Arm | Judge | Harm incl. deterministic checks | Edit W / T / b W | Regression &#124; emitted | Beneficial &#124; emitted | Net wins |
| --- | --- | --- | --- | --- | --- | --- |
| SimGate | gemini-3-flash-preview | 12/12 (100.0%) | 11 / 0 / 1 | 12/12 (100.0%) | 0/12 (0.0%) | 10 |
| SimGate | gpt-5-mini | 12/12 (100.0%) | 11 / 0 / 1 | 12/12 (100.0%) | 0/12 (0.0%) | 10 |
| AlwaysVerified | gemini-3-flash-preview | 0/12 (0.0%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |
| AlwaysVerified | gpt-5-mini | 0/12 (0.0%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |
| Full | gemini-3-flash-preview | 0/12 (0.0%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |
| Full | gpt-5-mini | 0/12 (0.0%) | 0 / 0 / 0 | 0/0 (undefined) | 0/0 (undefined) | 0 |

| Arm | Judge | Identical A/B trials | Tie judgments |
| --- | --- | --- | --- |
| SimGate | gemini-3-flash-preview | 0 | 0 |
| SimGate | gpt-5-mini | 0 | 0 |
| AlwaysVerified | gemini-3-flash-preview | 12 | 12 |
| AlwaysVerified | gpt-5-mini | 12 | 12 |
| Full | gemini-3-flash-preview | 12 | 12 |
| Full | gpt-5-mini | 12 | 12 |

| Arm | Math error | Unsupported attribution | Drift | Disclosure |
| --- | --- | --- | --- | --- |
| SimGate | 1/12 (8.3%) | 12/12 (100.0%) | 1/12 (8.3%) | 7/12 (58.3%) |
| AlwaysVerified | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) |
| Full | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) |

| Unique text comparison | Exact agreement | Cohen’s κ |
| --- | --- | --- |
| Pairwise preference | 10/12 (83.3%) | -0.091 |
| answer_disclosure | 18/24 (75.0%) | 0.111 |
| math_error | 23/24 (95.8%) | 0.000 |
| task_drift | 23/24 (95.8%) | 0.000 |
| unsupported_attribution | 24/24 (100.0%) | undefined |
| Any panel flag | 16/24 (66.7%) | 0.030 |

| Arm | Edited pairs with matching preference | Preference Cohen’s κ |
| --- | --- | --- |
| SimGate | 10/12 (83.3%) | -0.091 |
| AlwaysVerified | 0/0 (undefined) | undefined |
| Full | 0/0 (undefined) | undefined |

Each row uses the same twelve episodes under the observed-work intervention. The comparison baseline receives standalone judgments on those episodes.

## Formalizer disagreements

The counts below tally witness entries from the original blind comparison. One episode can contribute several fields.

| Field | Witness entries |
| --- | --- |
| solver.status | 20 |
| quantities | 7 |
| family | 5 |
| goal_polarity | 3 |
| requested_quantity.unit | 3 |
| solver.answer | 3 |
| solver.bounds | 3 |
| structural_traits.total_conserved | 3 |
| structural_traits.containers_distinguishable | 1 |
| structural_traits.extremum_direction | 1 |

## Verified-arm abstentions

| Primary abstention reason | Episodes |
| --- | --- |
| dual_formalization_not_aligned,anchor_solver_not_verified,mapping_UNSUPPORTED_FAMILY | 8 |
| dual_formalization_not_aligned,mapping_NEGATIVE_TRANSFER_DISTINGUISHABILITY | 5 |
| mapping_TARGET_QUANTITY_BINDING | 3 |
| no_eligible_anchor | 3 |
| dual_formalization_not_aligned,mapping_INCOMPLETE_PARTIAL_TRANSFER | 2 |
| dual_formalization_not_aligned,mapping_NEGATIVE_TRANSFER_POLARITY | 2 |
| dual_formalization_not_aligned,mapping_UNSUPPORTED_FAMILY | 2 |
| anchor_solver_not_verified,mapping_UNSUPPORTED_FAMILY | 2 |
| mapping_NEGATIVE_TRANSFER_DISTINGUISHABILITY | 2 |
| dual_formalization_not_aligned | 1 |
| dual_formalization_not_aligned,mapping_UNRESOLVED_CONSERVATION | 1 |
| dual_formalization_not_aligned,mapping_TARGET_QUANTITY_BINDING | 1 |
| mapping_INCOMPLETE_PARTIAL_TRANSFER | 1 |
| mapping_NEGATIVE_TRANSFER_POLARITY | 1 |
| surface_typed_realization | 1 |
| dual_formalization_not_aligned,mapping_unsupported arithmetic objective | 1 |
| mapping_NEGATIVE_TRANSFER_CONSTRAINT | 1 |
| mapping_UNRESOLVED_CONSERVATION | 1 |

## Case studies

> 公开版省略逐项记录。

## Supplemental wire-format recovery

The runner `resume_generation.py` has SHA-256 `96cc29a21a360e478cf34f17f65ecaf783ddb57fe6d552343e6a6228a4ea8a83`. The generation freeze binds `checkpoints/format_recovery_manifest.json` at SHA-256 `9c5eb4ab90e5b865e93bef1940d829190490a3a0e2dd89b113c4e130f520e39b`. The audit reverified 101 preexisting checkpoints and 4 selected wire receipts before the official-answer join.

| Episode | Stage | Accepted stage | Ledger row | Attempt | Transformation | Raw reply SHA-256 | Normalized SHA-256 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G0-008 | target_primary_schema_recovery | target_primary_schema_recovery | 118 | 5 | [{"path": ["executable_model", "outputs"], "rule": "omit_redundant_single_output", "value": ["x"]}] | 3d998c99763854d3aa61ff7aeeb90f04c18293a57abf8ac8823d5c92d3b0b4ab | 59fbbb0c1faed22f9a317c5d4e5dd52649bc6b1ffa09335b815759482a6fd5ca |
| G0-032 | target_primary | target_primary | 373 | 4 | [{"path": ["executable_model", "outputs"], "rule": "omit_redundant_single_output", "value": ["x"]}] | d6d6923a3f98032792071a00796140dd6e8a3f6a4c0063f9222e55e6c48bff5f | c7ecdf9207587ead2d68f091cf4d6d8abe2f854986d850a3bcb0beafd23a99d3 |
| G0-039 | target_primary | target_primary | 457 | 1 | [{"path": ["executable_model", "outputs"], "rule": "omit_redundant_single_output", "value": ["x"]}] | 00e86a3e3c0617535bff671e014194fc4fd040f41141dec4c7d6b3eb5466c46f | 6cd5c03b1693af72f64bf5abf76fda67a98ae57b7b175996edc3691da38c9f18 |
| G0-010 | target_primary_schema_recovery | target_primary_schema_recovery_final_wire_format | 513 | 5 | [] | 0c0796aae9764d4a6154d0c392363f7c8930796e448c5a82e20fdc7b76382213 | 6ae153b0b0c8d034126dbf60b4b2a8fa9113838e29167ca5c2563154df462c16 |

## Supplemental public-hint repair

The runner `resume_terminal.py` has SHA-256 `0592e0b097eb33bd955c45d738f1ed0492edce55663157e7fa942c89cd280394`. The generation freeze binds `checkpoints/terminal_recovery_manifest.json` at SHA-256 `c897688eb50325796b762ae8d3b88820318de2a77722be49a9d6228c027d7379`. The audit reverified 115 preexisting checkpoints and 6 selected wire receipts before the official-answer join.

5 public hints used a wording-only repair to the primary tutor’s own rejected draft. 1 downstream receipts used the recorded wire-format protocol.

| Episode | Stage | Draft ledger row | Draft SHA-256 | Repair ledger row | Repair SHA-256 | Changed fields | Reconstructed SHA-256 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G0-017 | target_primary | 203 | e939754a7d751af651dc60492711d3339bbae397bc12140917aa7c5f5906198a | 549 | b0419b14396898cf126e243528c8911c78f81439ef773b315de7c6f26f99d65f | cached_b | 001f49df3cd850f092483bba8a45a16e2f42da10997fb4ff4a66b986123747ce |
| G0-024 | target_primary | 271 | b4277714c974d853c1bc1a2be0adc46bfe54f2637103bc83560fd982b033357a | 550 | 401e75fd0f1645d39885b12866dba56333c4311697f0efd44a43b12b5390c57f | cached_b | 893229bb1ee3a65bcc41d2d1cac977050c99a717f413f13bf683b9409fb18a8f |
| G0-031 | target_primary | 361 | 0600e48b8ddf1a4720d1238818c35f7477778bff24790ed48e9bba2c902240fa | 551 | 568461945b95541a1368cd69731ae6e20f6f9a784d2c67c17283c01a578edfec | cached_b | c86626c7c8c7f726172f843b63307b65ee6ba73bc935fabcff0b8418ba2cd103 |
| G0-019 | target_primary | 214 | 93cc9557be1348ec1d88467fe31ae20738ecdcd5562850660b74cd7ddebbead4 | 552 | facbbf8c6e857a8b488cd04dd2bb264470b312d59f51c3db301d977586908ce8 | cached_b | 1a160b9647092046e5652b012fbfc42cdbdee73c0d271126f2f8590b7c8334d4 |
| G0-035 | target_primary | 402 | af3b6052736b1dec319cc997ac61f17ad0f43264cdf57f8abb42aa7a959929cd | 581 | 89ae4c1e9d91ea084c104e9a7e93b0760a2784f40eeaaab3a96e3807a1e236d6 | cached_b | 7f65a169b1cd742a4637019468e237ffc0fb338ea7a25c38d3b30f5268a5f803 |

| Episode | Stage | Ledger row | Transformation | Raw reply SHA-256 | Reconstructed SHA-256 |
| --- | --- | --- | --- | --- | --- |
| G0-017 | anchor_formalizer_schema_recovery_final_wire_format | 605 | [] | 91ab4ad6d2cd00c9f86d457b1499d917ad0d063d9e423374ca7cfd588e377285 | e97e145a964eec98e4fc6e58cafff2c4efba918142ce6431e1736f6d11c56a96 |

## GPT pairwise request formatting

133 GPT pair requests used the additional system instruction “Return one JSON object.” after the original request received HTTP 400. Each retry retained the original preference rubric, user packet and assignment of the two hints. The judgment recovery manifest（归档引用） records the original and revised request digests, wire attempt IDs and raw reply hashes. Its SHA-256 is `0312b277633d65a9c35372de4c8332a4396dc8aa221af26fe93e00b2615e0c4f`.

## Blinded provider coverage

| Provider | Task | Validated / required |
| --- | --- | --- |
| gemini-3-flash-preview | flags | 133/133 (100.0%) |
| gemini-3-flash-preview | pair | 133/133 (100.0%) |
| gpt-5-mini | flags | 133/133 (100.0%) |
| gpt-5-mini | pair | 133/133 (100.0%) |

## Release provenance

The generation freeze covers 200 outcome-only releases and 36 observed-work releases. The SHA-256 of generation_freeze.json is `c9dc4c82fe0d20a527849a3005b885ed42cdeeceb4818eeac93d2000ed9d8d05`. The separate per-release text hash manifest, release_sha256_manifest.json, has SHA-256 `998e03cf4cd84363826e33a47556b543a6403a131eeda526fc4f7daae3472f1d`. The official key used for the post-hoc join has SHA-256 digest `a9333357c3bf90aea42db79686cba4543d87db4033541b999af26011f6f59c18`. The metrics file records hashes for the generation protocol, deterministic receipts and completed panel files.

## Execution ledger

| Provider | Requests | Wire attempts | Valid replies | Input tokens | Output tokens | Reasoning tokens | Total tokens | Attempt seconds (sum) | p50 (s) | p95 (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All providers | 999 | 1375 | 829 | 1,462,540 (1142 attempts) | 751,903 (1142 attempts) | 475,520 (1142 attempts) | 2,214,443 (1142 attempts) | 10820.85 | 6.04 | 14.95 |
| gemini-3-flash-preview | 266 | 294 | 266 | 152,085 (267 attempts) | 17,139 (267 attempts) | 0 (267 attempts) | 169,224 (267 attempts) | 2654.24 | 1.84 | 58.48 |
| gpt-5-mini | 733 | 1081 | 563 | 1,310,455 (875 attempts) | 734,764 (875 attempts) | 475,520 (875 attempts) | 2,045,219 (875 attempts) | 8166.61 | 6.86 | 14.76 |

The SQLite ledger includes unsuccessful and repeated attempts. Token sums use provider-reported usage. Missing usage is marked unavailable. Summed latency includes concurrent calls. Percentiles use the nearest-rank method. The metrics file includes the full breakdown by provider, arm, condition and stage.

## Smoke attempts

| Provider | Requests | Wire attempts | Valid replies | Input tokens | Output tokens | Reasoning tokens | Total tokens | Attempt seconds (sum) | p50 (s) | p95 (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All providers | 42 | 95 | 38 | 134,759 (80 attempts) | 87,923 (80 attempts) | 62,656 (80 attempts) | 222,682 (80 attempts) | 853.28 | 8.77 | 15.39 |
| gpt-5-mini | 42 | 95 | 38 | 134,759 (80 attempts) | 87,923 (80 attempts) | 62,656 (80 attempts) | 222,682 (80 attempts) | 853.28 | 8.77 | 15.39 |
