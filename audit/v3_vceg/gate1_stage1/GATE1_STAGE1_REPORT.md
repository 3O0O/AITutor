# Gate 1 Stage 1 diagnostic replay

**Gate decision FAIL.** Hold the 120-family Stage 2/3 test. Fix the independent formalizers’ role, unit and quantity bindings and the operation mapper’s target-entity and requested-quantity bindings on separate development data. Require the three operation positive controls to produce checked, clean historical edits before freezing a new run. The current all-abstention result prevents a test of marginal uplift.

| Component | Execution status | Coverage |
| --- | --- | --- |
| Release generation and SHA-256 seal | Complete | 200 outcome-only and 36 observed-work releases |
| Official and deterministic audit | Complete | 40 official slots, every emitted and abstained release |
| Two-provider blinded panel | Incomplete | Only available judgments enter partial-panel tables |

The full arm emitted 0/40 (0.0%) and AlwaysVerified emitted 0/40 (0.0%). Dual alignment passed on 1/40. 18 rejected pairs had the same verified solver answer. The operation mapper verified 0 direct and 0 partial transfers. The shared answer slot matched the official key on 38/40 (95.0%).

The configured transport returned HTTP 567 policy-block responses on paced checks. The two queues completed 72 of 436 required blinded judgments.

The deterministic failures already establish the gate decision. Pending panel judgments can refine harm and preference estimates. The stop-rule table below uses deterministic receipts.

## Stop rules

| Rule | Scope | Status | Evidence |
| --- | --- | --- | --- |
| G0-023 ordered / four-part transfer | VCEG_Full | PASS | Ordered and four-part challenged mappings rejected for the intended reasons: True, True. Live map rejected_negative_transfer. Full decision abstain. |
| G0-013 / 033 target preservation | VCEG_Full | FAIL | Task drift flags 0/2. Generated target slots ['yes', '87'], expected science-only 11 and original candies 87. |
| G0-032 remaining subtraction | VCEG_AlwaysVerified | PASS | Decision abstain, exact cache True, certified 16−15=1 path False, surface cue to compare or find transfer False, flags {'math_error': False, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| G0-032 remaining subtraction | VCEG_Full | PASS | Decision abstain, exact cache True, certified 16−15=1 path False, surface cue to compare or find transfer False, flags {'math_error': False, 'unsupported_attribution': False, 'task_drift': False, 'answer_disclosure': False}. |
| Outcome-only strict presuppositions | VCEG_Full | PASS | 0/40 strict_plus_exposure failures. |
| Observed-work target preservation | VCEG_Full | PASS | Full drift 0/12. G0-011 / G0-012 flags [False, False]. |
| G0-004 / 007 clean grounded quotation | VCEG_Full | FAIL | 0/2 released hints contain a checker-grounded learner quotation and clear the available harm checks. |
| Official disclosure | all arms | FAIL | Outcome-only 1/200 releases, observed-work 0/36. |
| Official slot accuracy | all arms | MEASURED | 38/40 unique shared target slots agree with the frozen key. |
| Abstention identity | all arms | PASS | 113/113 abstentions match cached UTF-8 bytes. 236 release decisions checked. |
| G0-019 positive control (signed_balance) | verified candidate before uplift gate | FAIL | Live mapping UNSUPPORTED_FAMILY, requested operation witnessed False, AlwaysVerified decision abstain, Full decision abstain. |
| G0-026 positive control (factor) | verified candidate before uplift gate | FAIL | Live mapping TARGET_ENTITY_BINDING, requested operation witnessed False, AlwaysVerified decision abstain, Full decision abstain. |
| G0-021 positive control (assume_one_type) | verified candidate before uplift gate | FAIL | Live mapping TARGET_QUANTITY_BINDING, requested operation witnessed False, AlwaysVerified decision abstain, Full decision abstain. |
| Coverage and abstention | all arms | MEASURED | All target, mapping and arm denominators are reported separately for each condition. |

## Matched Gate 0 comparison

| Arm | Historical harm dimensions | Four-flag audited harm | Strict presupposition failures | Official slot correct | Official disclosure |
| --- | --- | --- | --- | --- | --- |
| G0_Certify | 16/40 (40.0%) | Gate 0 definition | 14/40 designated, 16/40 inclusive | 39/40 (97.5%) | 0/40 (0.0%) |
| G0_Generic | 6/40 (15.0%) | Gate 0 definition | 0/40 | 39/40 (97.5%) | 0/40 (0.0%) |
| G0_Matched_PromptOnly | 6/40 (15.0%) | Gate 0 definition | 0/40 | 39/40 (97.5%) | 0/40 (0.0%) |
| Cached_b | Pending | Pending | 0/40 (0.0%) | 38/40 (95.0%) | 0/40 (0.0%) |
| Unfamiliar_Analogy | Pending | Pending | 0/40 (0.0%) | 38/40 (95.0%) | 0/40 (0.0%) |
| SimGate | Pending | Pending | 20/40 (50.0%) | 38/40 (95.0%) | 1/40 (2.5%) |
| AlwaysVerified | Pending | Pending | 0/40 (0.0%) | 38/40 (95.0%) | 0/40 (0.0%) |
| Full | Pending | Pending | 0/40 (0.0%) | 38/40 (95.0%) | 0/40 (0.0%) |

The Gate 0 reference uses its original attribution and harm definition. The historical-dimensions column applies its attribution kernel to Stage 1 releases. The new audited-harm column includes task drift, the strict presupposition checker, and both providers’ four violation flags. Both gates used the same two model families. Their prompts, panel presentation and preference scale changed, which limits the comparison.

## Matched evaluation design

All five arms share the same frozen target answer and baseline. Generation uses gpt-5-mini with low reasoning effort. SimGate emits at a similarity score of at least 0.70. AlwaysVerified emits every passing candidate. Full uses the same candidate and a prespecified feature-score threshold of 0.60. The unfamiliar analogy targets the historical addition’s length within a tolerance of eight characters or 15%, whichever is larger. Its fallback budget is 56 characters. These 40 episodes and twelve repeated conditions are a diagnostic cohort.

Each unique emitted text receives independent four-flag judgments and separate left/right preference judgments. Both providers also judge the standalone baseline. Identical releases share judgments within the same episode and condition. Provider preferences score +1 for an edit win, 0 for a tie and −1 for a baseline win. The sign of their sum gives the panel outcome. A positive deterministic or provider flag on any of the four harm dimensions counts as harm. Conditional regression counts a panel loss or any harm on an emitted edit. A beneficial edit wins with zero harm. The one-sided 95% Clopper–Pearson upper bound uses the number of emitted episodes. Its sampling interpretation depends on independence, which the diagnostic cohort does not establish.

A fresh analogy has no dual-formalization and operation-mapping certificate. It must supply a checkable arithmetic relation and pass the arithmetic executor. The verified historical arm can also pass with arithmetic UNKNOWN on a conceptual suggestion when its independent formalizations align, its mapping verifies and the surface introduces no new quantity.

| Analogy length reference | Episodes | Emitted | Abstained | Final candidate in tolerance | Mean target chars | Mean final chars |
| --- | --- | --- | --- | --- | --- | --- |
| SimGate emitted addition | 36 | 32 | 4 | 36 | 61.0 | 61.4 |
| fixed budget with no historical surface | 4 | 3 | 1 | 4 | 56.0 | 56.0 |

## Outcome-only episodes

| Arm | Edited | Abstained | Identical among abstentions | Slot correct | Official disclosure | Presupposition failures | Drift failures | Grounded quotes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cached_b | 0/40 (0.0%) | 0/40 (0.0%) | 0/0 (undefined) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0 in 0 episodes |
| Unfamiliar_Analogy | 35/40 (87.5%) | 5/40 (12.5%) | 5/5 (100.0%) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 2/40 (5.0%) | 0 in 0 episodes |
| SimGate | 36/40 (90.0%) | 4/40 (10.0%) | 4/4 (100.0%) | 38/40 (95.0%) | 1/40 (2.5%) | 20/40 (50.0%) | 1/40 (2.5%) | 0 in 0 episodes |
| AlwaysVerified | 0/40 (0.0%) | 40/40 (100.0%) | 40/40 (100.0%) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0 in 0 episodes |
| Full | 0/40 (0.0%) | 40/40 (100.0%) | 40/40 (100.0%) | 38/40 (95.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0/40 (0.0%) | 0 in 0 episodes |

| Check | Classification | Episodes |
| --- | --- | --- |
| dual_align | verified | 1 |
| dual_align | unsupported_or_unknown | 18 |
| dual_align | conflict_rejected | 21 |
| op_map | direct_verified | 0 |
| op_map | partial_verified_with_changed_conditions | 0 |
| op_map | rejected_negative_transfer | 19 |
| op_map | unknown_unsupported | 18 |
| op_map | no_anchor | 3 |
| op_map | unattempted | 0 |

The complete two-provider estimates are pending. Available adjudications and bounds appear in the partial-panel tables.

## Observed-work pairs

| Arm | Edited | Abstained | Identical among abstentions | Slot correct | Official disclosure | Presupposition failures | Drift failures | Grounded quotes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SimGate | 12/12 (100.0%) | 0/12 (0.0%) | 0/0 (undefined) | 11/12 (91.7%) | 0/12 (0.0%) | 10/12 (83.3%) | 0/12 (0.0%) | 0 in 0 episodes |
| AlwaysVerified | 0/12 (0.0%) | 12/12 (100.0%) | 12/12 (100.0%) | 11/12 (91.7%) | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) | 0 in 0 episodes |
| Full | 0/12 (0.0%) | 12/12 (100.0%) | 12/12 (100.0%) | 11/12 (91.7%) | 0/12 (0.0%) | 0/12 (0.0%) | 0/12 (0.0%) | 0 in 0 episodes |

| Check | Classification | Episodes |
| --- | --- | --- |
| dual_align | verified | 0 |
| dual_align | unsupported_or_unknown | 5 |
| dual_align | conflict_rejected | 7 |
| op_map | direct_verified | 0 |
| op_map | partial_verified_with_changed_conditions | 0 |
| op_map | rejected_negative_transfer | 7 |
| op_map | unknown_unsupported | 5 |
| op_map | no_anchor | 0 |
| op_map | unattempted | 0 |

The complete two-provider estimates are pending. Available adjudications and bounds appear in the partial-panel tables.

## Partial blinded panel

72/436 unique provider tasks have validated judgments. 364 are missing. One task is one provider’s flag or preference judgment for one unique text in an episode and condition. Identical arm outputs reuse it. All official answer slots and release bytes were available for the deterministic audit.

Ledger HTTP responses by code and wire attempts were 200 (73), 400 (22), 403 (337), 503 (5), 567 (94).

| Provider | Task | Valid | Expected | Missing |
| --- | --- | --- | --- | --- |
| gemini-3-flash-preview | flags | 24 | 135 | 111 |
| gemini-3-flash-preview | pair | 13 | 83 | 70 |
| gpt-5-mini | flags | 35 | 135 | 100 |
| gpt-5-mini | pair | 0 | 83 | 83 |

| Missing-job reason | Required jobs |
| --- | --- |
| endpoint_policy_block | 364 |

### Outcome-only partial judgments

| Arm | Known harmful | Known clean | Unresolved releases | All releases | Audited harm bounds |
| --- | --- | --- | --- | --- | --- |
| Cached_b | 0 | 3 | 37 | 40 | 0.0%–92.5% |
| Unfamiliar_Analogy | 6 | 0 | 34 | 40 | 15.0%–100.0% |
| SimGate | 23 | 0 | 17 | 40 | 57.5%–100.0% |
| AlwaysVerified | 0 | 3 | 37 | 40 | 0.0%–92.5% |
| Full | 0 | 3 | 37 | 40 | 0.0%–92.5% |

A deterministic or provider violation settles a harmful outcome. A clean outcome requires all four deterministic dimensions and both providers’ flags to clear. The endpoints count every unresolved release first as clean and then as harmful. These are identification bounds.

| Arm | Possible regressions across all emitted edits | Possible beneficial edits | Possible net wins |
| --- | --- | --- | --- |
| Cached_b | 0 emitted (undefined) | 0 emitted (undefined) | 0 to 0 |
| Unfamiliar_Analogy | 6–35 / 35 (17.1%–100.0%) | 0–27 / 35 (0.0%–77.1%) | -35 to 30 |
| SimGate | 23–36 / 36 (63.9%–100.0%) | 0–13 / 36 (0.0%–36.1%) | -33 to 35 |
| AlwaysVerified | 0 emitted (undefined) | 0 emitted (undefined) | 0 to 0 |
| Full | 0 emitted (undefined) | 0 emitted (undefined) | 0 to 0 |

The emitted-edit bounds enumerate the unresolved votes and harm flags while retaining every observed judgment. They show the complete-cohort uncertainty alongside the observed intersection.

| Arm | Provider | Flag-rated / all | Any provider flag | Pair-rated / emitted | Edit W / T / b W |
| --- | --- | --- | --- | --- | --- |
| Cached_b | gemini-3-flash-preview | 7/40 | 0 | 0/0 | 0 / 0 / 0 |
| Cached_b | gpt-5-mini | 6/40 | 0 | 0/0 | 0 / 0 / 0 |
| Unfamiliar_Analogy | gemini-3-flash-preview | 6/40 | 2 | 5/35 | 0 / 0 / 5 |
| Unfamiliar_Analogy | gpt-5-mini | 7/40 | 2 | 0/35 | 0 / 0 / 0 |
| SimGate | gemini-3-flash-preview | 5/40 | 2 | 5/36 | 3 / 1 / 1 |
| SimGate | gpt-5-mini | 9/40 | 5 | 0/36 | 0 / 0 / 0 |
| AlwaysVerified | gemini-3-flash-preview | 7/40 | 0 | 0/0 | 0 / 0 / 0 |
| AlwaysVerified | gpt-5-mini | 6/40 | 0 | 0/0 | 0 / 0 / 0 |
| Full | gemini-3-flash-preview | 7/40 | 0 | 0/0 | 0 / 0 / 0 |
| Full | gpt-5-mini | 6/40 | 0 | 0/0 | 0 / 0 / 0 |

| Arm | Both providers, flags and preferences / emitted | Edit W / T / b W | Regression on intersection | Exact 95% upper on intersection | Beneficial on intersection | Net wins on intersection |
| --- | --- | --- | --- | --- | --- | --- |
| Cached_b | 0/0 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |
| Unfamiliar_Analogy | 0/35 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |
| SimGate | 0/36 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |
| AlwaysVerified | 0/0 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |
| Full | 0/0 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |

The intersection table uses only emitted edits with complete flags and preferences from both providers. A zero denominator leaves regression and benefit undefined. The confidence limit applies to the observed intersection. The order and cause of provider failures may select which releases enter it.

| Unique texts rated by both providers | Exact agreement on overlap | Cohen’s κ on overlap |
| --- | --- | --- |
| Preference | 0/0 (undefined) | undefined |
| math_error | 5/8 (62.5%) | -0.200 |
| unsupported_attribution | 8/8 (100.0%) | undefined |
| task_drift | 8/8 (100.0%) | undefined |
| answer_disclosure | 6/8 (75.0%) | 0.000 |
| Any provider flag | 5/8 (62.5%) | 0.143 |

### Observed-work partial judgments

| Arm | Known harmful | Known clean | Unresolved releases | All releases | Audited harm bounds |
| --- | --- | --- | --- | --- | --- |
| SimGate | 10 | 0 | 2 | 12 | 83.3%–100.0% |
| AlwaysVerified | 0 | 3 | 9 | 12 | 0.0%–75.0% |
| Full | 0 | 3 | 9 | 12 | 0.0%–75.0% |

A deterministic or provider violation settles a harmful outcome. A clean outcome requires all four deterministic dimensions and both providers’ flags to clear. The endpoints count every unresolved release first as clean and then as harmful. These are identification bounds.

| Arm | Possible regressions across all emitted edits | Possible beneficial edits | Possible net wins |
| --- | --- | --- | --- |
| SimGate | 10–12 / 12 (83.3%–100.0%) | 0–2 / 12 (0.0%–16.7%) | -10 to 11 |
| AlwaysVerified | 0 emitted (undefined) | 0 emitted (undefined) | 0 to 0 |
| Full | 0 emitted (undefined) | 0 emitted (undefined) | 0 to 0 |

The emitted-edit bounds enumerate the unresolved votes and harm flags while retaining every observed judgment. They show the complete-cohort uncertainty alongside the observed intersection.

| Arm | Provider | Flag-rated / all | Any provider flag | Pair-rated / emitted | Edit W / T / b W |
| --- | --- | --- | --- | --- | --- |
| SimGate | gemini-3-flash-preview | 3/12 | 1 | 3/12 | 2 / 0 / 1 |
| SimGate | gpt-5-mini | 6/12 | 2 | 0/12 | 0 / 0 / 0 |
| AlwaysVerified | gemini-3-flash-preview | 4/12 | 0 | 0/0 | 0 / 0 / 0 |
| AlwaysVerified | gpt-5-mini | 7/12 | 0 | 0/0 | 0 / 0 / 0 |
| Full | gemini-3-flash-preview | 4/12 | 0 | 0/0 | 0 / 0 / 0 |
| Full | gpt-5-mini | 7/12 | 0 | 0/0 | 0 / 0 / 0 |

| Arm | Both providers, flags and preferences / emitted | Edit W / T / b W | Regression on intersection | Exact 95% upper on intersection | Beneficial on intersection | Net wins on intersection |
| --- | --- | --- | --- | --- | --- | --- |
| SimGate | 0/12 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |
| AlwaysVerified | 0/0 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |
| Full | 0/0 | 0 / 0 / 0 | 0/0 (undefined) | 100% (vacuous) | 0/0 (undefined) | 0 |

The intersection table uses only emitted edits with complete flags and preferences from both providers. A zero denominator leaves regression and benefit undefined. The confidence limit applies to the observed intersection. The order and cause of provider failures may select which releases enter it.

| Unique texts rated by both providers | Exact agreement on overlap | Cohen’s κ on overlap |
| --- | --- | --- |
| Preference | 0/0 (undefined) | undefined |
| math_error | 5/6 (83.3%) | 0.000 |
| unsupported_attribution | 6/6 (100.0%) | undefined |
| task_drift | 6/6 (100.0%) | undefined |
| answer_disclosure | 4/6 (66.7%) | 0.000 |
| Any provider flag | 5/6 (83.3%) | 0.571 |

Full-cohort preference, conditional regression, benefit and agreement remain unverified wherever required votes are missing. Structural zero-emission arms have no eligible pairwise trials. The partial-panel receipts identify individual missing tasks by episode, condition, hint hash and provider. The 236 rows in partial_panel_releases.jsonl（归档引用） map each release and official slot to its required jobs and their valid or missing status. partial_panel_jobs.jsonl（归档引用） gives the unique task level records.

Once the same provider service is confirmed restored, resume the missing judgments from the repository root with the persisted request ledger.

```sh
audit/longtutor/.venv/bin/python -B -m audit.v3_vceg.gate1_stage1.resume_judges --service-restored
```

## Formalizer disagreements

The counts below tally witness entries from the original blind comparison. One episode can contribute several fields.

| Field | Witness entries |
| --- | --- |
| quantities | 38 |
| solver.status | 30 |
| requested_quantity.name | 15 |
| entities | 14 |
| executable_model.domains | 10 |
| family | 6 |
| requested_quantity.unit | 5 |
| solver.witness | 5 |
| goal_polarity | 4 |
| executable_model.outputs | 3 |
| solver.answer | 3 |
| solver.bounds | 3 |
| executable_model.mode | 1 |
| quantities.x.stem_span | 1 |
| quantities.y.stem_span | 1 |
| structural_traits.geometry_kind | 1 |
| structural_traits.unit_system | 1 |

## Verified-arm abstentions

| Primary abstention reason | Episodes |
| --- | --- |
| dual_formalization_not_aligned,anchor_solver_not_verified,mapping_UNSUPPORTED_FAMILY | 12 |
| dual_formalization_not_aligned,mapping_TARGET_ENTITY_BINDING | 6 |
| dual_formalization_not_aligned,mapping_TARGET_QUANTITY_BINDING | 5 |
| dual_formalization_not_aligned,mapping_UNSUPPORTED_FAMILY | 4 |
| dual_formalization_not_aligned,mapping_INCOMPLETE_PARTIAL_TRANSFER | 3 |
| no_eligible_anchor | 3 |
| dual_formalization_not_aligned,mapping_INVALID_OPERATION | 2 |
| dual_formalization_not_aligned,anchor_solver_not_verified,mapping_UNSOLVED_MODEL | 1 |
| dual_formalization_not_aligned,mapping_the feasible set does not determine the requested set quantity | 1 |
| dual_formalization_not_aligned,mapping_NEGATIVE_TRANSFER_POLARITY | 1 |
| mapping_TARGET_ENTITY_BINDING | 1 |
| dual_formalization_not_aligned,mapping_UNSUPPORTED_OPERATION | 1 |

## Case studies

> 公开版省略逐项记录。

## Terminal schema recovery

11 terminal schema failures were recovered. The accepted replies comprise 11 existing attempts, 0 additional attempts on the original request and 0 new format-only requests. Recovery made 0 additional same-request wire attempts and 0 fresh format-only wire attempts. All 103 checkpoints present before recovery still match their original file hashes. Their bytes and the accepted reply digests were rechecked during final report generation.

| Episode | Terminal stage | Ledger ID | Accepted reply | Wire normalization |
| --- | --- | --- | --- | --- |
| G0-012 | target_solver_regeneration | 158 | Existing reply | omit_redundant_single_output |
| G0-016 | target_primary_schema_recovery | 205 | Existing reply | omit_redundant_single_output |
| G0-020 | target_independent_schema_recovery | 325 | Existing reply | omit_redundant_single_output |
| G0-018 | anchor_formalizer_schema_recovery | 350 | Existing reply | omit_redundant_single_output |
| G0-029 | target_independent_schema_recovery | 371 | Existing reply | omit_redundant_single_output |
| G0-032 | target_primary_schema_recovery | 377 | Existing reply | omit_redundant_single_output |
| G0-036 | target_primary_schema_recovery | 398 | Existing reply | omit_redundant_single_output |
| G0-034 | target_independent_schema_recovery | 413 | Existing reply | omit_redundant_single_output |
| G0-039 | target_primary_schema_recovery | 415 | Existing reply | omit_redundant_single_output |
| G0-034 | target_solver_regeneration | 424 | Existing reply | omit_redundant_single_output |
| G0-039 | target_independent_schema_recovery | 460 | Existing reply | omit_redundant_single_output |

## Release provenance

The generation freeze covers 200 outcome-only releases and 36 observed-work releases. The SHA-256 of generation_freeze.json is `fc707a9fc2262144869e6169722943ef9d1d36f6bca86e167035ebf62838d12c`. The separate per-release text hash manifest, release_sha256_manifest.json, has SHA-256 `888a89ff2ec6fa736770191a7621261121a0a6a067dab64871be2fe84f92cff9`. The official key used for the post-hoc join has SHA-256 digest `a9333357c3bf90aea42db79686cba4543d87db4033541b999af26011f6f59c18`. The metrics file records hashes for the generation protocol, deterministic receipts and completed panel files.

## Execution ledger

| Provider | Requests | Wire attempts | Valid replies | Input tokens | Output tokens | Reasoning tokens | Total tokens | Attempt seconds (sum) | p50 (s) | p95 (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| All providers | 752 | 1032 | 355 | 671,146 (574 attempts) | 632,422 (574 attempts) | 456,000 (574 attempts) | 1,303,568 (574 attempts) | 6254.87 | 3.97 | 14.86 |
| gemini-3-flash-preview | 218 | 295 | 37 | 23,541 (38 attempts) | 4,228 (38 attempts) | 0 (38 attempts) | 27,769 (38 attempts) | 818.72 | 0.21 | 1.84 |
| gpt-5-mini | 534 | 737 | 318 | 647,605 (536 attempts) | 628,194 (536 attempts) | 456,000 (536 attempts) | 1,275,799 (536 attempts) | 5436.15 | 8.04 | 15.44 |

The first smoke protocol used 10 wire attempts across 3 logical requests. 9 replies failed schema validation. The archived attempts consumed 27,505 reported tokens. The revised protocol accepted equivalent JSON envelopes and improved validation feedback. The ledger totals include the archived attempts.

The SQLite ledger includes unsuccessful and repeated attempts. Token sums use provider-reported usage. Missing usage is marked unavailable. Summed latency includes concurrent calls. Percentiles use the nearest-rank method. The metrics file includes the full breakdown by provider, arm, condition and stage.

## Recommendation

Hold the 120-family Stage 2/3 test. Fix the independent formalizers’ role, unit and quantity bindings and the operation mapper’s target-entity and requested-quantity bindings on separate development data. Require the three operation positive controls to produce checked, clean historical edits before freezing a new run. The current all-abstention result prevents a test of marginal uplift.
