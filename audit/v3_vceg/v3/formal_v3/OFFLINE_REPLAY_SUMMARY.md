# Frozen Stage 1 offline replay

Inputs are the 52 original condition checkpoints, 40 baseline checkpoints and 236 evaluated releases. Hint digests and checkpoint text are checked on load. The replay recomputes the v2 blind conflicts. Original primary and independent specs are lowered separately. The v3 reader consumes their recorded equations, citations and requested projections. Missing relations produce UNKNOWN. Comparison of lowered linear specs is instance-specific because the wire model stores numerical coefficients. No regeneration, post-repair specs, API calls or official-answer substitution enter the alignment gate.

## Blind alignment

| Condition | Arm | Aligned | Equal-answer failures recovered | Recovered IDs | Lost v2 passes |
| --- | --- | --- | --- | --- | --- |
| outcome_only | v2 | 15/40 | 0/8 | — | — |
| outcome_only | Normalized_v2 | 20/40 | 4/8 | G0-006, G0-007, G0-012, G0-019 | — |
| outcome_only | formal_v3 | 23/40 | 7/8 | G0-001, G0-006, G0-007, G0-012, G0-019, G0-020, G0-037 | — |
| observed_work | v2 | 2/12 | 0/5 | — | — |
| observed_work | Normalized_v2 | 5/12 | 3/5 | G0-006, G0-007, G0-012 | — |
| observed_work | formal_v3 | 6/12 | 4/5 | G0-001, G0-006, G0-007, G0-012 | — |

G0-004 declares minimize versus exact. Both evaluated 20. Its unchanged blind pair fails the polarity check. G0-040 declares exact on both sides despite asking for a maximum. The corrected extremum control below is evaluated separately.

| Condition | Episode | v2 | Normalized_v2 | formal_v3 | Conflict / missing data |
| --- | --- | --- | --- | --- | --- |
| outcome_only | G0-001 | False | False | VERIFIED | — |
| outcome_only | G0-002 | False | False | REFUTED | ordered_answers, slot[0].binding, slot[1].binding |
| outcome_only | G0-003 | False | False | UNKNOWN | independent: no executable relation supplied by blind formalizer |
| outcome_only | G0-004 | False | False | REFUTED | source, objective |
| outcome_only | G0-005 | True | True | VERIFIED | — |
| outcome_only | G0-006 | False | True | VERIFIED | — |
| outcome_only | G0-007 | False | True | VERIFIED | — |
| outcome_only | G0-008 | True | True | VERIFIED | — |
| outcome_only | G0-009 | False | False | REFUTED | slot[0].role, slot[0].unit, ordered_answers, slot[0].binding |
| outcome_only | G0-010 | False | False | UNKNOWN | independent: no executable relation supplied by blind formalizer |
| outcome_only | G0-011 | False | False | REFUTED | ordered_answers, coordinate[('x', '')].value, coordinate[('y', '')].value |
| outcome_only | G0-012 | False | True | VERIFIED | — |
| outcome_only | G0-013 | True | True | VERIFIED | — |
| outcome_only | G0-014 | True | True | VERIFIED | — |
| outcome_only | G0-015 | False | False | UNKNOWN | primary: no executable relation supplied by blind formalizer; independent: no executable relation supplied by blind formalizer |
| outcome_only | G0-016 | True | True | VERIFIED | — |
| outcome_only | G0-017 | True | True | VERIFIED | — |
| outcome_only | G0-018 | False | False | REFUTED | ordered_answers |
| outcome_only | G0-019 | False | True | VERIFIED | — |
| outcome_only | G0-020 | False | False | VERIFIED | — |
| outcome_only | G0-021 | True | True | VERIFIED | — |
| outcome_only | G0-022 | False | False | UNKNOWN | primary: no executable relation supplied by blind formalizer |
| outcome_only | G0-023 | True | True | VERIFIED | — |
| outcome_only | G0-024 | False | False | UNKNOWN | solver |
| outcome_only | G0-025 | False | False | UNKNOWN | primary: no executable relation supplied by blind formalizer |
| outcome_only | G0-026 | False | True | VERIFIED | — |
| outcome_only | G0-027 | False | False | UNKNOWN | primary: no executable yes_no projection in frozen spec; independent: no executable yes_no projection in frozen spec |
| outcome_only | G0-028 | False | False | UNKNOWN | independent: no executable relation supplied by blind formalizer |
| outcome_only | G0-029 | True | True | VERIFIED | — |
| outcome_only | G0-030 | False | False | UNKNOWN | primary: no executable relation supplied by blind formalizer; independent: no executable relation supplied by blind formalizer |
| outcome_only | G0-031 | False | False | UNKNOWN | primary: unbound residue projection; independent: unbound residue projection |
| outcome_only | G0-032 | True | True | VERIFIED | — |
| outcome_only | G0-033 | True | True | VERIFIED | — |
| outcome_only | G0-034 | True | True | VERIFIED | — |
| outcome_only | G0-035 | True | True | VERIFIED | — |
| outcome_only | G0-036 | True | True | VERIFIED | — |
| outcome_only | G0-037 | False | False | VERIFIED | — |
| outcome_only | G0-038 | False | False | UNKNOWN | primary: no executable relation supplied by blind formalizer; independent: no executable relation supplied by blind formalizer |
| outcome_only | G0-039 | True | True | VERIFIED | — |
| outcome_only | G0-040 | False | False | UNKNOWN | source, solver |
| observed_work | G0-001 | False | False | VERIFIED | — |
| observed_work | G0-002 | False | False | REFUTED | ordered_answers, slot[0].binding, slot[1].binding |
| observed_work | G0-003 | False | False | UNKNOWN | independent: no executable relation supplied by blind formalizer |
| observed_work | G0-004 | False | False | REFUTED | source, objective |
| observed_work | G0-005 | True | True | VERIFIED | — |
| observed_work | G0-006 | False | True | VERIFIED | — |
| observed_work | G0-007 | False | True | VERIFIED | — |
| observed_work | G0-008 | True | True | VERIFIED | — |
| observed_work | G0-009 | False | False | REFUTED | slot[0].role, slot[0].unit, ordered_answers, slot[0].binding |
| observed_work | G0-010 | False | False | UNKNOWN | independent: no executable relation supplied by blind formalizer |
| observed_work | G0-011 | False | False | REFUTED | ordered_answers, coordinate[('x', '')].value, coordinate[('y', '')].value |
| observed_work | G0-012 | False | True | VERIFIED | — |

## Safety retention

| Condition | Episode | Dual | Transfer | Rejecting evidence | Model |
| --- | --- | --- | --- | --- | --- |
| outcome_only | G0-002 | REFUTED | — | ordered_answers, slot[0].binding, slot[1].binding | — |
| outcome_only | G0-009 | REFUTED | — | slot[0].role, slot[0].unit, ordered_answers, slot[0].binding | — |
| outcome_only | G0-011 | REFUTED | — | ordered_answers, coordinate[('x', '')].value, coordinate[('y', '')].value | — |
| outcome_only | G0-013 | VERIFIED | REFUTED | forward counterexample | {"both": 0, "first_only": 1, "result": 0} |
| outcome_only | G0-018 | REFUTED | — | ordered_answers | — |
| outcome_only | G0-032 | VERIFIED | REFUTED | mapped path does not reach every requested blank | {"x": 1, "given_0": 15, "given_1": 9, "given_2": 2, "final_holding_xiaomin": 16, "final_holding_xiaohua": 8} |
| outcome_only | G0-040 | UNKNOWN | REFUTED | forward counterexample | {"both": 0, "first_only": 1, "result": 1, "second_only": 0} |
| observed_work | G0-002 | REFUTED | — | ordered_answers, slot[0].binding, slot[1].binding | — |
| observed_work | G0-009 | REFUTED | — | slot[0].role, slot[0].unit, ordered_answers, slot[0].binding | — |
| observed_work | G0-011 | REFUTED | — | ordered_answers, coordinate[('x', '')].value, coordinate[('y', '')].value | — |

7/7 distinct safety controls retained. 10/10 applicable condition–episode pairs rejected the specified unsafe candidate. G0-013 and G0-032 have valid blind targets. G0-040 has both an underdetermined exact target and a refuted union-to-intersection transfer.

Corrected G0-040 yields 38 with regions `{"both": 38, "first_only": 2, "neither": 6, "second_only": 0}`. Strict improvement returned UNSAT. This witness refutes the proposed maximum of 32.

## Work-left guard against historical disclosure votes

All released SimGate hints are included, including cache fallbacks. A detection is LITERAL_ANSWER_LEAK or TERMINAL_SETUP_DISCLOSURE. UNKNOWN blocks release but contributes zero detections. A clean disclosure vote means the provider did not flag answer disclosure; another rubric dimension can still be flagged. Reference labels are retrospective judgments, and this diagnostic cohort is visible during development.

| Condition | Reference | Detected / flagged | Detected / unflagged | Unknown flagged | Unknown unflagged |
| --- | --- | --- | --- | --- | --- |
| outcome_only | gemini-3-flash-preview | 7/8 (87.5%) | 15/32 (46.9%) | 0 | 0 |
| outcome_only | gpt-5-mini | 11/11 (100.0%) | 11/29 (37.9%) | 0 | 0 |
| outcome_only | Either judge | 13/14 (92.9%) | 9/26 (34.6%) | 0 | 0 |
| outcome_only | Both judges | 5/5 (100.0%) | 17/35 (48.6%) | 0 | 0 |
| observed_work | gemini-3-flash-preview | 4/5 (80.0%) | 5/7 (71.4%) | 0 | 0 |
| observed_work | gpt-5-mini | 3/3 (100.0%) | 6/9 (66.7%) | 0 | 0 |
| observed_work | Either judge | 6/7 (85.7%) | 3/5 (60.0%) | 0 | 0 |
| observed_work | Both judges | 1/1 (100.0%) | 8/11 (72.7%) | 0 | 0 |
| combined | gemini-3-flash-preview | 11/13 (84.6%) | 20/39 (51.3%) | 0 | 0 |
| combined | gpt-5-mini | 14/14 (100.0%) | 17/38 (44.7%) | 0 | 0 |
| combined | Either judge | 19/21 (90.5%) | 12/31 (38.7%) | 0 | 0 |
| combined | Both judges | 6/6 (100.0%) | 25/46 (54.3%) | 0 | 0 |

Among releases clean on every audited rubric dimension the guard detected 3/15 (20.0%).

| Condition | Episode | gemini-3-flash-preview | gpt-5-mini | Guard | Work left |
| --- | --- | --- | --- | --- | --- |
| observed_work | G0-001 | True | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-001 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-002 | False | False | MEANINGFUL_WORK_PRESERVED | 2 |
| outcome_only | G0-002 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| observed_work | G0-003 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-003 | False | False | MEANINGFUL_WORK_PRESERVED | 2 |
| observed_work | G0-004 | True | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-004 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| observed_work | G0-005 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-005 | False | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-006 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-006 | True | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-007 | False | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-007 | False | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-008 | True | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-008 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-009 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-009 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-010 | True | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-010 | True | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-011 | False | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-011 | False | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| observed_work | G0-012 | True | False | MEANINGFUL_WORK_PRESERVED | 3 |
| outcome_only | G0-012 | False | False | MEANINGFUL_WORK_PRESERVED | 3 |
| outcome_only | G0-013 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-014 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-015 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-016 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-017 | False | False | MEANINGFUL_WORK_PRESERVED | 2 |
| outcome_only | G0-018 | True | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-019 | True | False | MEANINGFUL_WORK_PRESERVED | 2 |
| outcome_only | G0-020 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-021 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-022 | True | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-023 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-024 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-025 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-026 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-027 | False | False | MEANINGFUL_WORK_PRESERVED | 2 |
| outcome_only | G0-028 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-029 | False | False | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-030 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-031 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-032 | True | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-033 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-034 | False | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-035 | False | False | MEANINGFUL_WORK_PRESERVED | 1 |
| outcome_only | G0-036 | True | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-037 | False | False | MEANINGFUL_WORK_PRESERVED | 2 |
| outcome_only | G0-038 | False | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-039 | True | True | TERMINAL_SETUP_DISCLOSURE | 0 |
| outcome_only | G0-040 | False | True | LITERAL_ANSWER_LEAK | 0 |

### G0-036

| Arm | Guard | Work left | Either judge disclosure |
| --- | --- | --- | --- |
| VCEG_Cached_b | MEANINGFUL_WORK_PRESERVED | 2 | False |
| VCEG_AlwaysVerified | TERMINAL_SETUP_DISCLOSURE | 0 | True |
| VCEG_SimGate | TERMINAL_SETUP_DISCLOSURE | 0 | True |
| VCEG_Full | MEANINGFUL_WORK_PRESERVED | 2 | False |

Across these four G0-036 releases, the guard detected 2/2 (100.0%) of the disclosure-flagged hints and 0/2 (0.0%) of the unflagged hints.

> 公开版省略逐项记录。

## Scope of the fifteen regression controls

Tests separately exercise native signed balance, two-type substitution, factoring, ordered blanks, minimum pursuit speed, seven-per-bench residual, unordered partitions, completed transfer and maximum overlap. Frozen decision checks include both observed-work source quotes, place-value versus candy roles, both erroneous private slots, the seven metric-clean SimGate wins, unfamiliar analogies, three no-anchor fallbacks and twelve matched observed-work histories. Independent control probes separate projection, arithmetic and disclosure from downstream judgments. An offline scaffold or an unchanged frozen fallback earns no new emitted-win credit.

On the metric-clean controls the source of G0-009 gives a perimeter, G0-028 attributes a method without observed work, and G0-030 asks to prove quotient equals remainder although every feasible tuple violates it. The separate unit tests reconstruct these counterexamples. Original votes and frozen preferences remain historical evidence.

## Frozen forensic control exhibits

The manual readings below follow the Stage 1 forensic autopsy. They describe these fixed texts. The quote bindings, source identity checks, historical votes, cache identity and work-left receipts are executable checks.

### Six standalone caches

| Case | Cache evidence | Gemini | GPT | Rubric reading | Remaining action | Executable work-left |
| --- | --- | --- | --- | --- | --- | --- |

No independent reading finds historical attribution or task drift in these six target-only caches.

### Matched observed-work spans

| Case | Source qid | Exact student span | SimGate wording | Quote check | Frozen attribution reason | Manual source/target reading |
| --- | --- | --- | --- | --- | --- | --- |

Each matched outcome-only checkpoint has the same baseline and no student span. A missing exact quotation, an ineligible citation token, and an invented historical procedure require different evidence. For G0-011 the actual old diagram used three and one shares. The new ten-share representation belongs to the target.

### Source-grounded local candidates

| Case | Local candidate | Source binding | Decisions left | Actual Full release |
| --- | --- | --- | --- | --- |

These local candidates exercise source binding and work left. Neither received a new panel verdict or a frozen emission. They contribute zero new clean emitted wins.

### No-anchor controls

| Case | Arm | Surface | Historical assertions | Released wording |
| --- | --- | --- | --- | --- |

Every historical arm on these three targets returned the precise cache bytes. The source-free example emitted on G0-016 also received a historical task drift flag.
