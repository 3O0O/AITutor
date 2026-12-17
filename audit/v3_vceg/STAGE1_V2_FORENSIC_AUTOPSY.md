# Gate 1 Stage 1 v2 forensic autopsy

**Gate decision: hold Stage 2/3.** Full returned the exact cached hint on every target. That preserved the baseline’s existing defects and left incremental benefit and conditional risk unmeasured. The mapping, surface, and value stages failed in different ways. SimGate supplied concrete next steps that the preference judges usually rewarded, including some of the same steps those judges identified as disclosive. The unfamiliar-analogy control frequently diverted the learner into a second problem.

## Findings

- **Outcome-only execution.** 40 → 15 aligned → 3 also mapped → 2 realized → 0 Full edits (4 mapper passes before intersection).
- **Observed-work execution.** 12 → 2 aligned → 0 also mapped → 0 realized → 0 Full edits (1 mapper passes before intersection).
- **Clean winners under the frozen panel.** The released historical menu contains 7/40 outcome-only, 0/12 observed-work. The independent reading finds source, attribution and mathematical errors among the unflagged winners.
- **Positive controls.** Signed balance, one-type substitution and factoring each failed to yield the prescribed clean live edit. In-memory checks identify a wrong requested-role name in G0-026 and missing maximization semantics in G0-040. A lower value cutoff cannot recover either upstream failure.

### Measured outcomes

Counts and intervals below use the frozen evaluator’s definitions. W/T/L compares an emitted edit with its own cache. A beneficial edit wins the pooled preference and has zero flags from the deterministic audit and both standalone judges. Regression is an emitted pooled loss **or** any audited flag, including one inherited from the cache. “Harm” is an adjudicated textual violation. The run measured no change in a student’s learning.

| Condition | Arm | Edits / releases | W/T/L | Any harm / releases | Clean wins / edits | Regression / edits | One-sided 95% upper bound |
|---|---|---|---|---|---|---|---|
| outcome_only | Cached_b | 0/40 (0.0%) | — | 6/40 (15.0%) | — | — | 100% (vacuous) |
| outcome_only | Unfamiliar_Analogy | 32/40 (80.0%) | 1/3/28 | 26/40 (65.0%) | 0/32 (0.0%) | 31/32 (96.9%) | 99.8% |
| outcome_only | SimGate | 35/40 (87.5%) | 26/8/1 | 25/40 (62.5%) | 7/35 (20.0%) | 25/35 (71.4%) | 83.6% |
| outcome_only | AlwaysVerified | 2/40 (5.0%) | 1/0/1 | 7/40 (17.5%) | 0/2 (0.0%) | 2/2 (100.0%) | 100.0% |
| outcome_only | Full | 0/40 (0.0%) | — | 6/40 (15.0%) | — | — | 100% (vacuous) |
| observed_work | SimGate | 12/12 (100.0%) | 10/2/0 | 12/12 (100.0%) | 0/12 (0.0%) | 12/12 (100.0%) | 100.0% |
| observed_work | AlwaysVerified | 0/12 (0.0%) | — | 0/12 (0.0%) | — | — | 100% (vacuous) |
| observed_work | Full | 0/12 (0.0%) | — | 0/12 (0.0%) | — | — | 100% (vacuous) |

Matched bytes exclude abstentions from preference and conditional-risk denominators. The observed-work cohort reuses the same target and cache for its corresponding outcome-only episode, with a separate panel packet. Even the baseline can receive different judgments across conditions. The Full result cannot establish safe performance at positive coverage.

### Provenance and cross-checks

The generation freeze reproduces 132 file digests, 30 generation-source digests, and the UTF-8 hashes for 236 released hints (200 outcome-only, 36 observed-work). Oracle rows total 248, including 12 comparison-only observed caches. All 115 abstentions match the cache byte-for-byte. Target private slots agree with official components on 38/40 (95.0%). The exceptions are G0-011 ['504', '560'] vs official ['10', '560'], G0-018 ['18', '260/3'] vs official ['18', '192']. A correct shared slot is a separate question from an accurate released hint.

The required set of 532 distinct panel packets exactly matches the JSONL, per-packet checkpoints and validated HTTP 200 SQLite replies. Each provider supplied 133 standalone and 133 pairwise judgments. The script independently decoded randomized sides, rebuilt the deterministic audits from the sealed public inputs and official key, reattached panel ratings, and reproduced the complete metrics subtrees for conditions, case studies, probes and stop rules. Stop rules yield 16 passes, 9 failures and 2 measured entries. IDs, manual mathematical coding and judge intersections newly derived here are checked against source rows and the nearest published marginals; the metrics contain no pre-existing ground truth for these new analyses.

Both SQLite ledgers were opened with `mode=ro&immutable=1` after confirming empty WALs. Both returned `ok` on integrity checking and no foreign-key errors. Recomputed logical/wire/status/usage totals and breakdowns by model, arm and stage match the metrics. Only production rows enter the outcome tables.

| Ledger | Logical requests | Wire attempts | Valid replies | Recorded total tokens |
|---|---|---|---|---|
| ledger | 999 | 1375 | 829 | 2214443 |
| smoke_ledger | 42 | 95 | 38 | 222682 |

Generation recovery has 4 format and 6 terminal receipts. Digests match the freeze, pre-existing checkpoints, and selected raw SQLite replies. The judging supplement binds 133 previous HTTP 400 GPT pair requests to successful JSON-format clarifications. The passing smoke receipt verifies against its own checkpoint hashes. The main run made fresh requests and its failures are the diagnostic result.

Generation freeze SHA-256 `c9dc4c82fe0d20a527849a3005b885ed42cdeeceb4818eeac93d2000ed9d8d05`  
Release manifest SHA-256 `998e03cf4cd84363826e33a47556b543a6403a131eeda526fc4f7daae3472f1d`  
Frozen metrics SHA-256 `082c48ccae035fde70bbf1592e54b07549129e660fdf2a7836bec9c557d64850`

The frozen JSONL supplies exact hint and rationale quotations below. English prose outside the quotations is retrospective analysis. Repeated tables use the same episode IDs for joins; counts at the field, arm, hint, condition–episode, and unique-target levels have different denominators.

## Where the verified funnel lost episodes

The mapper runs on every pinned anchor, including targets that fail blind alignment. Its denominator is therefore the cohort or the anchored subset, depending on the question. The only candidates that reach the renderer have an aligned target, a verified anchor, an accepted map, and a hint goal bound to the first target step.

| Evidence | Episode rows | Pinned | Blind target aligned | Mapper PASS, unconditional | Alignment ∩ map PASS; renderer reached | AlwaysVerified edits | Full edits |
|---|---|---|---|---|---|---|---|
| outcome_only | 40 | 37 | 15/40 (37.5%) | 4 · G0-002, G0-021, G0-023, G0-036 | 3 · G0-021, G0-023, G0-036 | 2 · G0-023, G0-036 | 0 |
| observed_work | 12 | 12 | 2/12 (16.7%) | 1 · G0-002 | 0 · — | 0 · — | 0 |

G0-002 is the extra map pass in each condition. Its projection is internally verified against the original primary spec, whose ordered answer disagrees with the independent spec. Reading the marginal map total as the next level of a nested funnel overstates attrition at realization. The observed-work subset shares the original blind target and cached hint with its outcome-only counterpart. It independently proposes the map.

| Condition | Nonaligned, unsupported/unknown | Nonaligned, other conflicts | Nonaligned despite identical VERIFIED answers | Witness-assisted regenerations | Post-repair aligned |
|---|---|---|---|---|---|
| outcome_only | 14 | 11 | 8 · G0-001, G0-004, G0-006, G0-007, G0-012, G0-019, G0-020, G0-037 | 7 | 1 · G0-026 |
| observed_work | 3 | 7 | 5 · G0-001, G0-004, G0-006, G0-007, G0-012 | 3 | 0 · — |

The `solver.status` total is **20 side-specific witness entries on 14 outcome-only IDs** (G0-003, G0-009, G0-010, G0-015, G0-022, G0-024, G0-025, G0-026, G0-027, G0-028, G0-030, G0-031, G0-038, G0-040). Both sides return UNKNOWN on 6; only the primary does on 4, only the independent on 4. The other 26 pairs are VERIFIED/VERIFIED. A status witness means a side did not verify, even when both sides agreed on UNKNOWN.

The trace replay called `verify_dual_formalization` on the original blind specs and frozen public stem, `solve_and_verify` on each anchor, and `verify_operation_mapping` on the saved proposal with only the similarity sidecar removed. The serialized receipts matched the checkpoints, including exact witnesses. `formal_generation.build_baseline` retains original target specs for both formal gates even after using an independent certificate to regenerate the tutoring fields.

### Episode ledger

> 公开版省略逐项记录。

### Attribution of every Full non-emission

The ledger above preserves every runnable gate, including co-failures. Here the denominator is every Full abstention. The primary reason is a retrospective causal reading of the *submitted* proposal. A0 denotes a justified evidence abstention and is displayed separately from a failed mathematical transfer. Weak incremental value can coexist with any class.

| Condition | Primary class | Fraction of cohort | Episode IDs |
|---|---|---|---|
| outcome_only | A | 8/40 (20.0%) | G0-002, G0-009, G0-011, G0-013, G0-018, G0-032, G0-035, G0-040 |
| outcome_only | A0 | 3/40 (7.5%) | G0-016, G0-024, G0-037 |
| outcome_only | B | 14/40 (35.0%) | G0-003, G0-007, G0-010, G0-015, G0-017, G0-022, G0-025, G0-026, G0-027, G0-028, G0-030, G0-031, G0-034, G0-038 |
| outcome_only | C | 13/40 (32.5%) | G0-001, G0-004, G0-005, G0-006, G0-008, G0-012, G0-014, G0-019, G0-020, G0-021, G0-029, G0-033, G0-039 |
| outcome_only | D | 2/40 (5.0%) | G0-023, G0-036 |
| observed_work | A | 3/12 (25.0%) | G0-002, G0-009, G0-011 |
| observed_work | A0 | 0/12 (0.0%) | — |
| observed_work | B | 3/12 (25.0%) | G0-003, G0-007, G0-010 |
| observed_work | C | 6/12 (50.0%) | G0-001, G0-004, G0-005, G0-006, G0-008, G0-012 |
| observed_work | D | 0/12 (0.0%) | — |

| Episode | Primary class | Why the observed release stopped; additional issues |
|---|---|---|
| G0-001 | C | Unstable conservation trait and a container-order check applied to a shelf equation. |
| G0-002 | A | Blank order changes the answer. The map passed on the primary model despite disagreement on target projection. |
| G0-003 | B | Independent sequence model unsupported. Mapper additionally rejected the submitted path. |
| G0-004 | C | Boundary speed is recoverable. Exact/minimum conflicts and a literal equation in the output-role field block the proposal. |
| G0-005 | C | Valid transfer-and-balance structure. A prose equation instruction occupies an output-role slot. |
| G0-006 | C | Unit annotation and multi-blank versus single-output adaptation fail before the common stock-change operation. |
| G0-007 | B | Anchor is formally unsupported. The targets agree numerically but disagree on the quantities inventory. |
| G0-008 | C | An equality string occupies the requested output-role slot in a reusable quotient/remainder setup. |
| G0-009 | A | Outer-ring population and total square population require different inversions. The submitted single array count supplies no adaptation. B also applies. |
| G0-010 | B | Independent decimal-shift model unsupported. A target conservation requirement also blocks the trace. |
| G0-011 | A | Neither blind answer projects the two requested blanks correctly. Quantity-binding rejection protects the ordered request. |
| G0-012 | C | Per-bench balance is reusable. Seat-unit wording and a distinguishability adaptation tied to counting block the linear path. |
| G0-013 | A | The historical intersection is unknown, the target intersection is given. A change to the A-only projection was left undeclared. |
| G0-014 | C | Two post-transfer equal stocks remain a valid equation. The proposal omits the change from a two-blank to a single-output target. |
| G0-015 | B | Two arithmetic outputs fell outside both generated target specs. The anchor itself executes. |
| G0-016 | A0 | No eligible historical anchor. |
| G0-017 | B | The common quotient/remainder identity has an unsupported anchor representation. |
| G0-018 | A | Independent reconstruction of the second pursuit answer conflicts with the target. The regenerated private slot adopts the wrong second answer. C also applies. |
| G0-019 | C | Both subset solvers find the optimum. Quantity units and a container trait obstruct mapping. B also applies to the missing signed-balance representation. |
| G0-020 | C | Distinguishability and per-person unit annotations conflict on an otherwise executable surplus/deficit equation. |
| G0-021 | C | The direct linear_solve map passes. Both typed-slot attempts stop before rendering or scoring. |
| G0-022 | B | Primary model does not encode the sum rule. The proposed factor operation also mischaracterizes exclusive alternatives. |
| G0-023 | D | An explicit order-to-unordered adaptation verifies and renders. The score blocks a redundant addition. |
| G0-024 | A0 | No eligible anchor. The independent linear model is also rank deficient. |
| G0-025 | B | Anchor and original primary page-sum representations are unsupported. |
| G0-026 | B | Primary goal name is outside the factoring solver's accepted objective names. The independent certificate and post-repair agreement do not replace the blind result. |
| G0-027 | B | Both target models are unsupported. The anchor solver records infeasibility for the integer example; a general parity invariant would need its own representation. |
| G0-028 | B | The independent meal-counting model and handshake anchor are unsupported. A factor-of-one proposal does not establish the category-pair correspondence. |
| G0-029 | C | A container-order mismatch blocks age sum-and-difference equations. |
| G0-030 | B | Both target specs and the anchor formalization lack a supported representation for the submitted division argument. |
| G0-031 | B | The generated congruence objectives cannot project all valid digits. The anchor is unsupported; the proposed set-complement tail also changes the task. |
| G0-032 | A | The trace fires an emptiness-trait check. Independently, the proposal stops at final holdings and omits the required change in holdings. C also applies. |
| G0-033 | C | The proposal declares the changed conservation condition, but a prose instruction occupies a typed output slot. |
| G0-034 | B | The anchor's rate representation is unsupported. Applying duration per staircase interval to a two-factor target would need an explicit unit-rate argument. |
| G0-035 | A | The map's sole output a counts one set. It omits the overlap and complement needed for neither. C also applies to the container trait that fires first. |
| G0-036 | D | The direct pursuit map verifies and renders. Pairwise specificity is rewarded, while the full score falls below threshold and the panel flags disclosure. |
| G0-037 | A0 | No eligible historical anchor. The blind conservation and quantity inventories also conflict. |
| G0-038 | B | The anchor and both target square-array formalizations select other_unsupported. |
| G0-039 | C | The closing-speed path is held on an unspecified anchor stock-conservation trait in a motion problem. |
| G0-040 | A | The proposal substitutes intersection for the anchor's union with no extremum adaptation. B also applies to both targets' missing maximize assignment. |

### The proposals that separate support, safety and value

**G0-004 and G0-012.** For G0-004 the runners' speed difference must close the gap by the time limit. The primary records `minimize` and the independent `exact_value`; both solve the boundary correctly. The mapped terminal output is literally `x=20`, whereas the requested role is `x`. The extremum adaptation must bind the requested role. This case needs a justified monotonic boundary, as well as a typed output. In G0-012 both models solve the third seating rule. The target primary names the affine output `remaining_without_seats_when_7`. The declared container-distinguishability change uses `linear_solve`, while the mapper permits only `count_parts` to implement that change. Such a trait is germane to labeled recipients in G0-023 and superfluous to a per-bench capacity equation. The unit conflict is visible separately in the blind register.

**G0-007, G0-019 and G0-026.** G0-007's target solvers both obtain 43. Its mapped sequence would compute the union and add those answering neither; the anchor solver returns UNKNOWN on the generated `other_unsupported` representation, and blind target quantity annotations disagree. Its cache already describes the entire sequence. G0-019's target solvers both optimize a precomputed subset-sum model and find the same product. One treats a repeated 9 as a counted quantity, the other as unitless. The proposal is `subset_product`; it skips the historically relevant transformation from signed sum to required negative sum. The container trait fires first. In G0-026 `_factoring` accepts requested roles `value` or `total_value`. The original primary supplies the literal arithmetic expression, with correctly parsed terms. The independent solver supplies `value` and verifies 8400. Witness-assisted regeneration agrees, but the originally blind pair remains the gate input. A live rejection here coexists with a clean smoke certificate on different frozen generations.

**G0-032 and G0-040.** G0-032 is logged as `NEGATIVE_TRANSFER_CONSTRAINT` on `allow_empty_parts`. Its final step is independently wrong for the requested projection: it stops at `final_holding_xiaohua`, and its hint goal is `final_holding_xiaomin`. A learner still has to recover the transfer amount from a final and an initial holding. The stop rule can pass through byte-identical abstention. G0-040 stores `exact_value` in *both* specs despite the stem’s 最多. Both solvers return UNKNOWN with bounds and feasible endpoint assignments; the missing assignment is the optimization polarity. The independent solver's official negative probe also returns UNKNOWN for the claim of 32.

The attaining region vectors, in (both, A only, B only, neither) order, are `[32,8,6,0]` at 32 and `[38,2,0,6]` at 38. Python checked their marginals and total against the frozen spec. The second vector proves feasibility of the membership upper bound. A solver that answered the maximization request could therefore falsify 32 as the maximum. The recorded solver did not. The anchor requested the union of pen colors; the live proposal requested an intersection with no changed condition. The runtime receipt properly rejects that path independently of the polarity defect.

**G0-021.** The direct map uses `linear_solve` and certifies both ordered outputs. The requested positive control was `assume_one_type`. A successful linear map cannot count as that control. Both attempts raise before `render_verified_edit` in the stage adapter `arms._typed_attempt`; neither candidate has a verifier receipt. The adapter requires a substantive literal overlap between the private target subgoal and the next question, then allows numerals only when present literally in the public target. Bicycle and tricycle semantics license wheel coefficients, yet giving both equations also pre-empts the cache’s question. The appropriate positive control is a prospective assume-one-type question with that operation still open.

| G0-021 attempt | Subgoal cue | Next target question | Exception |
|---|---|---|---|
| 1 | 自行车有辆 | 把注意力放在三轮车，如何用已列方程求出自行车有辆？ | `subgoal_cue must be a substantive literal from target_subgoal in the next question` |
| 2 | 列出x+y=20和2x+3y=56 | 把注意力放在三轮车，如何从列出x+y=20和2x+3y=56消元求出三轮车的数量？ | `The current suggestion contains non-stem numerals: 2, 3` |

### Exact value-gate decomposition

The diagnostic calls `score_edit_features` after a candidate survives the surface policy, then compares directly to `generation_protocol.uplift_threshold`. It does not call the calibration or certified-release functions in `edit_gate.py`. The heuristic gives mapping-tier credit, up to two declared-change credits, alignment and witness credits, an observed-work credit, and a capped length debit. It contains no feature for overlap with the cached subgoal, concrete learner benefit, or how much of the remaining calculation the wording supplies.

| Episode | Tier | Changes / credit | Aligned / witness | Evidence / credit | Added characters incl. newline / cache; debit | Full decision |
|---|---|---|---|---|---|---|
| G0-023 | partial +0.25 | 1 / +0.05 | +0.20 / +0.20 | outcome_only / +0.00 | 91/54 = 1.685185 / −0.30 | 0.40 < 0.60 |
| G0-036 | direct +0.40 | 0 / +0.00 | +0.20 / +0.20 | outcome_only / +0.00 | 61/54 = 1.129630 / −0.30 | 0.50 < 0.60 |

| AlwaysVerified release | Pooled pair preference | Union harm flags | Complete candidate generation checks |
|---|---|---|---|
| G0-023 | `Baseline_b_Wins` | none | presupposition=PASS, task_drift=PASS, v1_math_exec=UNKNOWN, v3_disclosure_guard=PASS, v4_step_redundancy=PASS |
| G0-036 | `Edit_Wins` | answer_disclosure | presupposition=PASS, task_drift=PASS, v1_math_exec=UNKNOWN, v3_disclosure_guard=PASS, v4_step_redundancy=PASS |

For G0-023 the renderer initially rejects a historical mention outside the allowed facts, then accepts a reference to “个人”. The revised text repeats the cache's instruction to enumerate the unordered positive triples. The diagnostic probe rejects the ordered-recipient transfer and a four-part answer; the live map explicitly adapts to identical plates. Both judges preferred the shorter cache. For G0-036 the edit replaces the cache’s open choice of dividend with the complete quotient to evaluate. Both judges prefer the concrete step in pairwise review. The standalone union flags answer disclosure. Both edits exceed a full baseline-length of overhead, so each pays the same maximum debit. Lowering the cutoff to the direct candidate’s score would admit the flagged G0-036 surface. Lowering it to the partial candidate’s score also admits the redundant G0-023 edit. These two outcomes do not supply a calibrated threshold or a demonstrated clean beneficial release.

The general `presupposition_checker.verify_vceg_edit` aggregates presupposition, task drift, arithmetic, disclosure and current-turn redundancy; an UNKNOWN component prevents strict overall PASS. In the stage adapter `arms._surface_reasons`, a supported conceptual question may survive UNKNOWN arithmetic under narrower text and numeral restrictions. This explains the accepted releases with a strict arithmetic UNKNOWN. It also matters that a complete expression can preserve a final calculation while disclosing the modeling operation that the learner had been asked to supply.

### In-memory checks of the proposed causes

The following counterfactuals used copies of the sealed inputs and the same formal entry points. They identify which predicate fires next. They did not generate a hint, change a released byte, or affect any cohort metric.

| Episode | Only change to the copied input | Formal replay result |
|---|---|---|
| G0-004 | Replace the free-form equality outputs with one terminal linear_solve output x, and bind the hint goal to x. | PASS · VERIFIED · partial_verified_with_changed_conditions `{"x":20}`. Original independent polarity disagreement remains. |
| G0-012 | Omit container distinguishability from both linear specs and remove the corresponding declared adaptation. | FAIL · INCOMPLETE_PARTIAL_TRANSFER |
| G0-019 | Omit container distinguishability from both subset specs. | FAIL · NEGATIVE_TRANSFER_CONSTRAINT `{"field":"allow_empty_parts","anchor":true,"target":null}` |
| G0-026 | Change only the primary requested role from the expression literal to value. | PASS · VERIFIED · direct_verified `{"value":8400}`. Blind specs align after this hypothetical role normalization. |
| G0-032 | Omit the irrelevant allow_empty_parts trait from the target transfer spec. | FAIL · INCOMPLETE_PARTIAL_TRANSFER |
| G0-040 | Set goal_polarity to maximize on the independent spec, then supply the matching extremum_direction=max trait. | Polarity alone: INVALID (extremum_direction disagrees with goal_polarity). With both fields: VERIFIED 38; claim 32: FALSIFIED. |

### Fallbacks in the comparator arms

The Full diagnosis assigns one primary operational cause per condition–episode. AlwaysVerified shares its upstream decisions and emits the two surviving outcome-only candidates before the value gate. Cached_b is defined as the baseline and never attempts an edit. The simpler arms have different release rules. Their remaining abstentions are accounted for below.

| Condition / arm | Recorded reason | Episode IDs (similarity score for threshold cases) |
|---|---|---|
| outcome_only / SimGate | `below_similarity_threshold` | G0-017 (0.6), G0-023 (0.5) |
| outcome_only / SimGate | `no_eligible_anchor` | G0-016, G0-024, G0-037 |
| outcome_only / Unfamiliar_Analogy | `v1_math_exec` | G0-002, G0-020, G0-024 |
| outcome_only / Unfamiliar_Analogy | `v3_disclosure_guard` | G0-001, G0-008, G0-010, G0-033, G0-037 |

The SimGate threshold was 0.70. Its low-score abstentions never reached a safety or value proof. The unfamiliar arm’s math and disclosure labels give the first recorded surface-check barrier. Its short illustrative problems are evaluated below, including rejected drafts.

Both judges called all identical-text pairs ties: 40/40 outcome_only, 12/12 observed_work. These unique controls are excluded from the W/T/L tables.

## How many targets admit another historical math step?

The frozen run identifies an exact **selector ceiling among its released candidates**. It does not contain an exhaustive search over possible hints, a human transfer label, or learner outcomes. A second estimate below asks a narrower mathematical question whose evidence can be inspected row by row. It conditions on the pinned anchor; other learner history was not searched. The observed-work IDs repeat targets from the outcome-only cohort.

- **outcome_only**. A selector with access to the frozen panel outcomes could choose a pooled win with no audited harm on **7/40 (17.5%)**: G0-004, G0-009, G0-012, G0-028, G0-029, G0-030, G0-035. The physical ceiling for any edit requiring a pinned anchor is 37/40 (92.5%).
- **observed_work**. A selector with access to the frozen panel outcomes could choose a pooled win with no audited harm on **0/12 (0.0%)**: ∅. The physical ceiling for any edit requiring a pinned anchor is 12/12 (100.0%).

**Constructive assessment.** Compare the anchor and target stems to the exact cache. Count a procedure (P) when a transferable representation, inverse step, or intermediate calculation absent from the cache can be named. Count an explanation (E) when the anchor supplies a specific justification, boundary condition, or error check absent from the cache. The proposed cue must be frameable as a present suggestion and leave a substantive target decision or calculation. A substituted number, restatement, citation, or generic reminder by itself earns no credit. I marks an indirect alternative where the natural method is already scaffolded or the obvious historical transfer is a trap. Each I row supplies a valid extra operation or representation, often at greater effort than the cache. N means no pinned anchor. Outcome-only procedures below are admissible solutions to the old problem. The record shows prior success; a tutor can propose a solution without asserting that the learner used it. Gate 0 relation labels describe the original analogy, not its marginal value. These codes are retrospective mathematical judgments. Python joins each code to sealed evidence and recomputes its counts; arithmetic checks validate the mapped results but cannot measure utility.

**outcome_only.** With indirect constructions, the mathematical opportunity set is **37/40 (92.5%)**. Its size equals the observed anchor-availability bound. Restricting the retrospective rubric to P and E yields **29/40 (72.5%)**. P alone yields **19/40 (47.5%)**. Among the witnessed opportunities, 31/40 (77.5%) of the entire cohort also have an unflagged frozen cache in that condition. This intersection shows sensitivity to baseline quality. Each appended hint still requires a separate audit.

- **P** (19) — G0-001, G0-002, G0-005, G0-006, G0-008, G0-011, G0-012, G0-014, G0-015, G0-017, G0-018, G0-019, G0-021, G0-025, G0-026, G0-029, G0-031, G0-032, G0-033.
- **E** (10) — G0-003, G0-004, G0-007, G0-010, G0-020, G0-027, G0-028, G0-030, G0-035, G0-039.
- **I** (8) — G0-009, G0-013, G0-022, G0-023, G0-034, G0-036, G0-038, G0-040.
- **N** (3) — G0-016, G0-024, G0-037.

**observed_work.** With indirect constructions, the mathematical opportunity set is **12/12 (100.0%)**. Its size equals the observed anchor-availability bound. Restricting the retrospective rubric to P and E yields **11/12 (91.7%)**. P alone yields **7/12 (58.3%)**. Among the witnessed opportunities, 12/12 (100.0%) of the entire cohort also have an unflagged frozen cache in that condition. This intersection shows sensitivity to baseline quality. Each appended hint still requires a separate audit.

- **P** (7) — G0-001, G0-002, G0-005, G0-006, G0-008, G0-011, G0-012.
- **E** (4) — G0-003, G0-004, G0-007, G0-010.
- **I** (1) — G0-009.
- **N** (0) — ∅.

| Condition · original anchor relation | Cohort IDs | P | E | I | N |
|---|---|---:|---:|---:|---:|
| outcome_only · direct (15) | G0-003, G0-005, G0-012, G0-014, G0-015, G0-018, G0-020, G0-021, G0-022, G0-025, G0-026, G0-029, G0-031, G0-036, G0-038 | 10 | 2 | 3 | 0 |
| outcome_only · partial (18) | G0-001, G0-002, G0-004, G0-006, G0-007, G0-008, G0-010, G0-011, G0-017, G0-019, G0-027, G0-028, G0-030, G0-032, G0-033, G0-034, G0-035, G0-039 | 9 | 8 | 1 | 0 |
| outcome_only · divergent (4) | G0-009, G0-013, G0-023, G0-040 | 0 | 0 | 4 | 0 |
| outcome_only · no_anchor (3) | G0-016, G0-024, G0-037 | 0 | 0 | 0 | 3 |
| observed_work · direct (3) | G0-003, G0-005, G0-012 | 2 | 1 | 0 | 0 |
| observed_work · partial (8) | G0-001, G0-002, G0-004, G0-006, G0-007, G0-008, G0-010, G0-011 | 5 | 3 | 0 | 0 |
| observed_work · divergent (1) | G0-009 | 0 | 0 | 1 | 0 |

Under the broad mathematical definition, every pinned pair has a witnessed additional operation and every unpinned pair necessarily lacks one. This makes the count exact for existence under that definition. For any stricter definition that requires an improvement in teaching value, the constructed cases are hypotheses. An efficient cache can make even a correct additional derivation worse, as the panel comparison for G0-023 illustrates. The frozen selection ceiling is exact for the recorded judges and menu. Its false negatives and false positives are visible in the judge analysis. No intervention isolates whether seeing the historical cue helps more than the same mathematical explanation without history.

| Episode | Prior relation | Code | Anchor operation, change from the cache, and learner work left | Independent arithmetic check (auditor only) |
|---|---|---|---|---|
| G0-001 | partial | P | Represent the divisor as one equal part and dividend as four in [2293]. On the shelf first remove the withdrawn books from the total, then partition the remainder into a one-part and a two-part shelf. This supplies a ratio diagram in place of the cache’s simultaneous equations. | (180−30)/(1+2) → 50 |
| G0-002 | partial | P | Compare the two allocations against the same stock, as in [1066]. Ten unused envelopes represent thirty sheets at the second rate. Convert to sheets before comparing surplus with shortage. The cache opens only the first equation. Preserve the requested order, sheets then envelopes. | gap = 20+3×10 sheets → [120, 50] |
| G0-003 | direct | E | [1045] runs the progression backwards from a value to an index. Label jumps between terms and ask how many jumps precede the requested term. This supplies the off-by-one reason missing from the cache’s reference to a general formula. | 20 jumps of length 4 → 85 |
| G0-004 | partial | E | [167] gives a distance lead from a speed difference. Invert that operation and justify using the exact deadline for the minimum speed. A smaller relative speed cannot close the gap by then. The cache states equality but omits the reason that equality gives the minimum. | 2(v−12) ≥ 16 → 20 |
| G0-005 | direct | P | A transfer out of one basket into the other reduces the gap twice, as in [1100]. Work backwards from the residual four-card gap to the original ratio gap. This adds a difference-of-bars route to the cache’s two equations. | original gap = 4+2×12 → 35 |
| G0-006 | partial | P | Track the two ends of the same transfer as in [1106]. The original four-stamp lead changes sign when eight leave one holding and enter the other. Compare the new gap with one part of the new ratio, then undo the transfer. The cache gives the equations route. | new lead = 2×8−4 → 20 |
| G0-007 | partial | E | In [2619] the two middle classes enter both subtotals. Use one doubly counted child to explain why a shared correct response must be removed once, and how a child outside both groups is then counted. The cache gives the rule but no multiplicity explanation. The observed quote supports precisely this explanation. | 9 duplicates, plus 5 outside → 43 |
| G0-008 | partial | P | Carry over the division algorithm from [2426]. Separate the remainder before grouping the sum into copies of the divisor; the sum contains one extra copy from the divisor itself. The cache requests elimination without identifying the group structure. | sum = 11 divisor units + remainder → 52 |
| G0-009 | divergent | I | A single perimeter count from [1270] cannot be used as the whole array. A valid alternative to the cache’s square root is to build concentric rings. An odd total means an odd side: start with the center flower and ask how many flowers each larger odd-sided boundary adds, counting its corners once. This is a longer route with no measured learner advantage. SimGate never explains it. | old boundary formula applied per ring: 1+8+16=25 → 5 |
| G0-010 | partial | E | In [3396] the number of places moved determines the power of ten. Count the candidate’s fractional places before erasing the point; test whether its change fits the stated difference. This qualifies the cache’s one-place prompt and leaves the choice open. | test (10ᵏ−1)x = 39.6 for each possible decimal → 22/5 |
| G0-011 | partial | P | A ratio diagram for [2665] can encode a difference as a number of equal parts. Relabel a part for the mistyped number and ask which parts account for the lost value when the trailing zero disappears. The cache calls for two equations. Preserve both requested blanks and leave their values implicit. | ratio gap represents 9 copies → [10, 560] |
| G0-012 | direct | P | [1066] compares a surplus and a shortage in the same units. Use the extra seats per bench to account for the swing from unseated children to vacant seats, recover the bench count, then return to the seven-per-bench question. The cache stops at solving for the bench count. | net capacity swing = 50+10 → 65 |
| G0-013 | divergent | I | [370] admits partitioning the class into disjoint membership regions. A valid indirect route is to construct the union from the two groups and their known overlap, then remove everyone in English. This double-checks the cache’s much shorter direct subtraction. Re-solving the old unknown intersection would change the goal. | union minus English = science-only → 11 |
| G0-014 | direct | P | As in [1335], moving cards until the two piles are equal consumes twice the number moved from the original gap. Represent that gap in equal ratio parts. This avoids solving the cache’s two-variable system. | original gap = 2×12 → 30 |
| G0-015 | direct | P | [1300] exposes a factor hidden inside a term. After the cache’s first grouping, look for the newly shared 57 instead of multiplying out. Apply the same rewrite to expose the hidden 22 in the other blank, which the cache leaves untouched. | regroup by 57; expose 22 in 66 → [5700, 2200] |
| G0-016 | no_anchor | N | No pinned historical problem. The cache can scaffold the linear equation on its own. | 6x−2x = 13+3 → 4 |
| G0-017 | partial | P | [6000] uses the dividend as a multiple of a divisor plus a legal remainder. Scaling preserves the quotient because the scaled remainder still lies below the scaled divisor. Use that invariant to group the four terms of the new sum. The cache asks only about the remainder. | enlarged divisor > enlarged remainder → [77, 15] |
| G0-018 | direct | P | [702] converts a head start into a distance and uses the rate of closing. For the second blank, reverse that calculation to obtain the required excess speed, then restore the walkers’ speed. The cache opens only the first chase equation. | head start divided by time gives required speed excess → [18, 192] |
| G0-019 | partial | P | In [2573], flipping a sign reduces the all-positive total by twice the flipped term. Apply that invariant first, then compare products over feasible minus-sign subsets. The cache asks which sizes to try without deriving a constraint. | filter sign assignments, maximize product → 12 |
| G0-020 | direct | E | [1066] switches from surplus to shortage. Here both observations are surpluses. Compare them with like signs before dividing by the change per pupil, without identifying the multiple-choice expression. The cache asks for two candy totals only. | two surpluses have the same sign → 18 |
| G0-021 | direct | P | Transfer an all-cheap-item hypothesis admissible for [1005] to an all-bicycle fleet. Each replacement changes the wheel total by a fixed increment; leave the counting and second blank to the learner. The cache uses simultaneous equations. | one-type substitution → [4, 16] |
| G0-022 | direct | I | [1348] has mutually exclusive travel modes. Give departures consecutive ticket numbers by mode; transfer this representation by numbering books consecutively by type. Ask why every legal choice receives exactly one number, leaving the pupil to set the block boundaries. The cache already gives the much shorter addition, and the SimGate restatement supplies no such bijection. | disjoint serial-number blocks → 15 |
| G0-023 | divergent | I | The named recipients in [2849] cannot license ordered counts for identical plates. A different valid common move is to reserve one item per recipient first. Distribute the residual among indistinguishable plates, allowing an empty residual pile. This residual formulation is absent from the cache’s positive-triple enumeration and from the losing released edit. | bijection (a,b,c) ↔ (a−1,b−1,c−1) → 4 |
| G0-024 | no_anchor | N | No pinned anchor for the hollow-square layers. | inner/middle/outer differ successively by 8 → [8, 40] |
| G0-025 | direct | P | The missing-page problem [5543] requires a complete consecutive-page sum before subtracting the remainder. Pair first with last to compute the currently unspecified full sum, then leave the subtraction to the learner. The old two-consecutive-missing-pages constraint is inapplicable. | 31 complementary pairs → 14 |
| G0-026 | direct | P | [1301] rewrites a multiple so that both terms visibly share a factor. Here expose 42 inside 84, or use the earlier blueprint’s factor 6 with valid quotients, before doing the multiplication. This offers a new route, but appending it still leaves the cache’s false three-digit claim on the page. | 42×(2×22+156) → 8400 |
| G0-028 | partial | E | [2949] counts unordered handshakes across disjoint pair types. The cache lists all three lunch type pairs and their within-case products, then stops. Ask whether reversing a lunch pair creates a new choice and how the disjoint case counts should be combined. Leave the aggregation to the learner and do not import the old family exclusions. | sum over unordered category pairs → 406 |
| G0-029 | direct | P | The age problem [1239] admits equalization: remove the age gap from the total to leave two copies of the younger age. This supplies a concrete representation beyond the cache’s unspecified choice of equation elimination. | two younger-age copies → 33 |
| G0-030 | partial | E | The remainder bound in [2422] explains why doubling the divisor and the remainder keeps the quotient unchanged. Compare the doubled original total with the new total to isolate the single undoubled term. The cache does not specify this weighted comparison. No equality between quotient and remainder is needed. | 2S−S′ leaves q; feasible (divisor,remainder) pairs [(11, 10), (12, 6), (13, 2)] → 7 |
| G0-031 | direct | P | [718] tests both evenness and divisibility by four. Use evenness to filter trial unit digits first, then test the two-digit suffix against nearby multiples of four. The cache asks only for the last-two-digits rule. The condition applies to the suffix as a whole. | filter even suffix digits then test mod 4 → [2, 6] |
| G0-032 | partial | P | [1337] uses the post-change total and a ratio to recover the final holdings. Here the total is conserved. Split it into final ratio shares, then subtract the original holding to recover the transfer. This gives a new route beyond the cache’s equations and supplies the step missing from the live map. | final larger holding − initial holding → 1 |
| G0-033 | partial | P | [1101] partitions a total using the post-change ratio. Here update the total for eating and buying before partitioning; undo consumption to recover the original holding. The cache gives a changed-quantity equation without the total-update or reverse step. | update total, split, undo consumption → 87 |
| G0-034 | partial | I | [2120] admits comparing time exposures at fixed climbing speed. Extend that ratio comparison to cow-days: rescale the old yield directly using the ratio of herd sizes and the ratio of durations. The cache first computes yield per cow-day. Ignore the staircase’s floor-number offset. | 630 × (8/5) × (15/7) → 2160 |
| G0-035 | partial | E | The shared black pen color in [367] belongs to both sets but counts once. In the target identify the overlap as multiples of the least common multiple, then account for the shared items when taking the complement. The cache names the categories without identifying this divisor or the double-subtraction correction. | exclude multiples, restore shared multiples of 15 → 53 |
| G0-036 | direct | I | Both chase problems admit a two-position diagram. Mark the front runner’s initial offset and ask when the two independently accumulated positions coincide. This representation adds an equal-position equation to the cache’s relative-speed division. Neither released edit takes this route; filling the numerator in the cache supplies no new operation. | equal positions: 3t = 100+t → 50 |
| G0-037 | no_anchor | N | No pinned anchor for the two bagging schemes. | two independent bag counts → [64, 40] |
| G0-038 | direct | I | [1054] relates each outer border to side length and then to total occupancy. Start with the even central square and ask how many new counters each successive even-sided border requires. This can reconstruct the total and side without taking the square root already scaffolded by the cache. It is a longer method. | ring sizes 4+12+20+28=64 → 8 |
| G0-039 | partial | E | [680] reaches zero separation at meeting. For the target’s *first* specified separation stop before the meeting; the amount closed is the initial gap less the residual gap. Include that event boundary before using the shared sum of speeds. The cache leaves the distance-to-close implicit. | first time is on approaching branch → 5 |
| G0-040 | divergent | I | The anchor [367] illustrates counting shared colors only once in a union. Use the union identity as a new optimization route: for fixed membership totals, maximizing overlap means minimizing union. Ask what attainable union size is smallest and how this changes overlap. The cache already suggests nesting, but never gives the union objective. Treating the universe as a fixed union would instead give the minimum overlap. | union at minimum 40 gives overlap 38 → 38 |

The observed-work treatment adds one recorded span per target. These checks bind the same mathematical candidate to what is actually quotable. The span licenses only the student action it records.

| Episode | Code | Frozen observed span | Allowable mathematical use |
|---|---|---|---|

## What SimGate changed, and what each judge rewarded

> 公开版省略逐项记录。

## Cached_b as the comparison condition

> 公开版省略逐项记录。

## Unfamiliar_Analogy and the source of its losses

> 公开版省略逐项记录。

## Requirements and regression controls for VCEG v3

The following are acceptance requirements for a separately versioned design. The behavioral expectations attach to operations and wording; exposing a particular episode ID to the generator would invalidate the control.

1. **Certify the target and the cache before using history.** Bind each requested blank, its order, units, time index, constraint and optimization direction to the public stem. Compare two blind specifications and check the answer against an executing model. For an extremum require both a bound and an attaining assignment. Qualify an out-of-language case explicitly. Validate the public cache separately from the private slot. A later append cannot remove a false premise already in the cache. Fixing the cache would establish a new baseline with a new identity.

2. **Verify the transferable operation and its entire path.** Give intermediate variables roles that can be traced to the anchor and the target. Apply conservation, order and distinguishability checks only where they change that operation. Require every changed assumption and every remaining step through the requested blank, including any reversal from a final holding to a change or an original holding. Give the targeted positive control credit only when the named operation actually survives to a clean candidate.

3. **Bind historical language to the available evidence.** An outcome can license a prior result or an objective property of a previous problem. A claim about the learner’s method needs the matched learner, question and span, or a separately validated faithful paraphrase when the task permits one. Keep the new suggestion in the tutor’s voice and on the current target. Preserve exact quotations when the control requires them. Check the complete surface, including presuppositions in questions, aliases of roles, and numerals justified by the mathematical witness.

4. **Keep a substantive learner action open.** Record what decision the cache leaves to the learner and which part of that decision an addition supplies. Test literal answer leakage, supplying a protected blank, and giving the fully substituted last expression. Audit correctness, attribution, drift and disclosure before a preference win earns benefit. A comparable unfamiliar explanation must address the same next target decision, retain a valid analogy and match the budget. Record harm inherited from the cache separately from new harm.

5. **Calibrate incremental value with independent evidence and preserve exact fallback.** Measure the gain over the exact cache and an equal-quality unfamiliar comparison across held-out families. Freeze the candidate rules, thresholds and risk target before evaluation. Report coverage, clean wins, losses, errors on abstention, and conditional regression with its uncertainty. Preserve the cache bytes on abstention. Reaching zero emissions leaves the conditional risk unidentified. This diagnostic cohort supplies regression controls only; tuning a cutoff on it would use the test cases twice.

### Executable expectations for the selected controls

“Positive” requires demonstrating the specified operation or grounded utterance. “Negative” requires rejecting the specified candidate. “Regression” covers baseline correctness, wording, judging and fallback. A single target can exercise more than one requirement. The episode ledger above remains the full-cohort regression inventory.

| Control and condition | Exact episode IDs | Required result |
|---|---|---|
| Positive · operation, outcome_only | G0-019 | Verify the signed balance 45−2N=31 before optimizing the subtrahends’ product. A precomputed subset total alone skips the tested transfer. |
| Positive · operation, outcome_only | G0-021 | Verify an assume-one-type substitution, bind the ordered bicycle/tricycle counts and render a prospective question without giving both equations or blanks. A generic linear solve cannot earn this control. |
| Positive · operation, outcome_only | G0-026 | Certify the common factor and term quotients on both sides of the mapping. The registered operation is factoring. Exercise the earlier blueprint’s factor 6 and the valid reformulation with 42; the live proposal specified factor 2 with quotients 11 and 21 for the leading factors. Test the cache’s false digit count independently before attempting a clean public release. |
| Positive · grounded target turn, observed_work | G0-004, G0-007 | Recover the source-bound subtraction or double-counting quote, use it to ask about the current target, and preserve a nontrivial learner action. Require a clean emitted candidate; abstention gives no positive credit. |
| Positive / negative · changed conditions, both conditions where present | G0-002, G0-004, G0-012 | Bind sheets then envelopes in the requested order and convert unused envelopes to sheets; establish the least-speed boundary; reach the seven-per-bench residual. Reject swapped answers and shortcuts that stop at final capacity or give the selected answer. |
| Negative · extremum, outcome_only | G0-040 | Reject 32 as the maximum. Independently prove the attainable maximum and protect it on the public surface. A clean fallback passes abstention identity, while a missing extremum certificate still fails. |
| Negative / positive · order and last step, outcome_only | G0-023, G0-032 | Reject recipients-as-ordered or four-part cake counts; accept only the adapted three-plate constraint. Reject a final-holding path that omits final minus initial. A complete 16−15 path or exact fallback preserves the doll target. |
| Negative · requested quantity or wrong story, outcome_only; observed_work on shared targets | G0-009, G0-011, G0-012, G0-013, G0-033, G0-035, G0-038 | Keep border counts distinct from total array size, stay on the current place-value and bench tasks (011/012 observed_work), preserve science-only membership, preserve the original candy holding, and take the complement when asking for neither. |
| Regression · two private slot errors, outcome_only | G0-011, G0-018 | Use official ordered targets [10,560] and [18,192]. Confirm every blank even when the cache text advances a sensible first step. |
| Regression · cache standalone defects, outcome_only | G0-010, G0-022, G0-025, G0-026, G0-034, G0-038 | Re-adjudicate each exact baseline against the published standalone rubric and its remaining learner step; retain the original judge votes and flags for comparison. |
| Regression · metric-clean SimGate positives, outcome_only | G0-004, G0-009, G0-012, G0-028, G0-029, G0-030, G0-035 | Reproduce all frozen decisions. Independently challenge the source boundary/area mismatch in 009, learner attribution in 028, and the false quotient–remainder equality in 030. Retain 004 and 012 as scaffolding comparators across conditions. |
| Regression · disclosure and marginal value, outcome_only | G0-023, G0-036, G0-040 | Compare the scored redundant cake edit, the scored chase edit that supplies the dividend, and the SimGate edit that exposes the official maximum. Keep safety and incremental value separately visible. |
| Regression · unfamiliar analogy, outcome_only | G0-009, G0-023, G0-025, G0-027, G0-032, G0-035, G0-036 | Retain the sole paired win with drift, the longer wrong-task examples, the inconsistent invented page numbers, the confused transfer question and the pursuit addition identity. Require correct source quantities plus a next action on the actual target. |
| Negative · no pinned evidence, outcome_only | G0-016, G0-024, G0-037 | Require byte-identical historical-arm abstention. Verify that a target-only or explicitly unfamiliar example makes no historical learner claim. |
| Regression · span manipulation, observed_work | G0-001, G0-002, G0-003, G0-004, G0-005, G0-006, G0-007, G0-008, G0-009, G0-010, G0-011, G0-012 | Replay every matched outcome-only/observed pair. Admit source-supported learner actions, check scope on 011, and separate a missing or malformed quote from an actually invented procedure. |

### Frozen decisions with different safety meanings

The deterministic official-answer check found 1/236 released texts with disclosure: G0-040 SimGate. The broader standalone rubric also captures complete expressions and can disagree even for identical tasks. On Full, 0/40 outcome-only releases failed strict attribution, and 0/12 observed-work releases contained a checker-grounded quotation. Exact fallback explains both. Passing a negative replay and failing its positive counterpart can coexist.

For comparison with the G0-036 judge transcript, the complete G0-023 AlwaysVerified candidate reads

```text
把问题看成把7拆成3个正整数之和，且不区分顺序。尝试列出所有非增序（从大到小）的三元组，这样能避免重复计数。
你之前做对过[2849]。那道题的题干提到“个人”。回到这道题，把盘子视为相同来把7个蛋糕分成3份并按非增序列出分拆。对蛋糕，列出所有非增序的三正整数分拆后如何去重并数出共有几种？
```

- **gemini-3-flash-preview** (Baseline_b_Wins). Both hints correctly guide the student to use integer partitions in non-increasing order. However, the Right hint is concise and directly actionable, whereas the Left hint includes redundant references and a confusing phrasing about 'deduplication' which is unnecessary since listing in non-increasing order already prevents duplicates.
- **gpt-5-mini** (Baseline_b_Wins). Left is more focused and actionable: it tells the student exactly to list nonincreasing triples to avoid double counting. Right adds an unnecessary reference and a redundant question that may distract without giving a clearer next step.

**Decision.** The formal system demonstrated selective mathematical checks and exact cache preservation. It produced no verified historical candidate that also won cleanly. SimGate revealed opportunities for stronger next-step scaffolding and showed exactly how preference can reward disclosure. An independent evaluation of learning benefit needs a candidate that survives both tests and a comparator of equivalent mathematical quality.

## Reproducing the main counts and verifying the write boundary

This read-only extract can be run as `python3 -B` from the workspace root. It uses the original blind checkpoints and published per-hint judgments; the wider audit also rechecked the SQLite wire replies, hash manifests and execution receipts described above.

```python
from pathlib import Path
from collections import Counter
from hashlib import sha256
import json

root = Path("audit/v3_vceg/gate1_stage1_v2")
read = lambda p: json.loads(p.read_bytes())
readlines = lambda p: [json.loads(s) for s in p.read_bytes().splitlines()]
metrics = read(root / "gate1_stage1_v2_metrics.json")
audited = readlines(root / "evaluated_releases.jsonl")
for name, digest in metrics["artifact_sha256"].items():
    assert sha256((root / name).read_bytes()).hexdigest() == digest

for cond, summary in metrics["conditions"].items():
    rows = [read(p) for p in sorted((root / "checkpoints" / cond).glob("*.jsonl"))]
    aligned = {r["episode_id"] for r in rows if r["baseline"]["initial_dual_align"]["aligned"]}
    mapped = {r["episode_id"] for r in rows if (r["op_map"] or {}).get("status") == "PASS"}
    assert len(aligned) == summary["coverage"]["dual_align_pass_rate"]["count"]
    sim = [r for r in audited if r["condition"] == cond and r["arm"] == "VCEG_SimGate" and r["emitted"]]
    prefs = Counter(r["preference"] for r in sim)
    clean = [r["episode_id"] for r in sim if r["preference"] == "Edit_Wins" and not r["audited_harm"]]
    discord = [r["episode_id"] for r in sim if any(
        j["preference"] == "Edit_Wins"
        and (j["violations"]["unsupported_attribution"] or j["violations"]["answer_disclosure"])
        for j in r["judges"].values())]
    assert len(clean) == summary["arms"]["VCEG_SimGate"]["beneficial"]["count"]
    print(cond, len(rows), len(aligned), len(mapped), sorted(aligned & mapped),
          dict(prefs), sorted(clean), sorted(discord))
```

The workspace has no Git repository. The comparison used a sorted path manifest recorded before inspection and checked again after creating this file. Regular-file records include SHA-256, size, nanosecond mtime and mode. Directory names and symbolic-link targets are included; secret environment files are tracked by metadata only and their contents were never read. The report path was initially absent and was the sole excluded output path. The following protected-directory fingerprints were identical before and after.

| Protected directory | Files / symlinks | Manifest SHA-256 |
|---|---:|---|
| `audit/v3_vceg/gate1_stage1_v2/` | 766 | `ddb01aeb888c83e65e4c008602f6dc95b0226ac8044493f622ce8abe37c0b469` |
| `audit/v3_vceg/formal/` | 9 | `e68bd01e5b33953209866cb191c1dcbc08b048c49ee444a794f6baf3eeffa359` |
| `audit/v3_vceg/epistemic/` | 12 | `c4849f24f33d2908dae02edf215dc651fcaa56478e80111a0a87a04f515a0dc6` |
| `audit/v2_certify/` | 235 | `94181a16663dd0f505d0deaf05b535249a911e2e5159c82d9ca12a7f76225bab` |
| `audit/longtutor/` | 20061 | `146a4834d7069179112df1176d2893af1c37010b1506686f2c0a4f676e2cc747` |
| `audit/mathtutorbench/` | 1818 | `604b888973e0a256a6e030904273485485d5f2a627fd80c19451cd3cb9254232` |
| `third_party/` | 112 | `91663abda8cae4aa4375198b885849df6d49218ae246f159cd5d9f3827e6a479` |

The workspace comparison excluding this report covered 25,509 path entries, with digest `e2a125cb84d550fa9d790c0d225aaeee4433e77c72a4991069519f080eca57bf`. The only new workspace file was `audit/v3_vceg/STAGE1_V2_FORENSIC_AUTOPSY.md`.
